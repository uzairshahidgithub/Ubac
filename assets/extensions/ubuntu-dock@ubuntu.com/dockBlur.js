// -*- mode: js; js-indent-level: 4; indent-tabs-mode: nil -*-
/**
 * Self-contained Liquid Glass backdrop blur for Ubuntu Dock (macOS 26 Tahoe).
 *
 * Uses Clutter/Cogl dual-pass Kawase blur over live stage backdrop capture,
 * anchored directly inside DockDash to the exact allocation box, border width,
 * and per-corner border radii of `.dash-background` so blurred pixels never
 * escape past rounded corners or edges.
 */

import {
    Clutter,
    Cogl,
    GLib,
    GObject,
    Gio,
    Mtk,
    St,
} from './dependencies/gi.js';

import {Main} from './dependencies/shell/ui.js';

const PIXEL_EPSILON = 1 / 1024;
const TEXTURE_HEADROOM = 1.25;
const SHRINK_DELAY_US = 2000000;
const CLONE_TARGET_LIFETIME_US = 1000000;
const HIDDEN_RELEASE_DELAY_S = 5;

const CAPTURE_REGION = 'ubac_capture_region';
const SOURCE_REGION = 'ubac_source_region';
const ORIGINAL_REGION = 'ubac_original_region';
const REGION_COMPONENTS = ['scale_x', 'scale_y', 'max_x', 'max_y'];

const blitFramebuffer = Cogl.Framebuffer.prototype.blit
    ? (source, ...args) => source.blit(...args)
    : Cogl.blit_framebuffer;

const SHARED_BOX = new Clutter.ActorBox();
const SHARED_COLOR = new Cogl.Color();

// ---------------------------------------------------------------------------
// Global stage paint-view tracker (ref-counted across all active dock instances)
// ---------------------------------------------------------------------------
let _paintedView = null;
let _viewPaints = 0;
let _stageTrackerRefs = 0;
let _beforePaintId = 0;
let _afterPaintId = 0;
const _captures = new Set();
const _snippetCache = new Map();

function retainStageTracker() {
    if (_stageTrackerRefs++ === 0 && global.stage) {
        _beforePaintId = global.stage.connect('before-paint', (_stage, view) => {
            _paintedView = view;
            _viewPaints++;
        });
        _afterPaintId = global.stage.connect('after-paint', () => {
            _paintedView = null;
        });
    }
}

function releaseStageTracker() {
    if (_stageTrackerRefs <= 0)
        return;
    if (--_stageTrackerRefs === 0) {
        if (global.stage) {
            if (_beforePaintId)
                global.stage.disconnect(_beforePaintId);
            if (_afterPaintId)
                global.stage.disconnect(_afterPaintId);
        }
        _beforePaintId = 0;
        _afterPaintId = 0;
        _paintedView = null;
        _snippetCache.clear();
    }
}

function getCachedSnippet(key, factory) {
    let snippet = _snippetCache.get(key);
    if (!snippet) {
        snippet = factory();
        _snippetCache.set(key, snippet);
    }
    return snippet;
}

// ---------------------------------------------------------------------------
// Texture region & shader snippet helpers
// ---------------------------------------------------------------------------
const REGION_SAMPLE_FN = `
vec4 ubac_sample_region(sampler2D source, vec2 uv, vec4 region) {
    return texture2D(source, min(uv, region.zw));
}
`;

function regionDeclarations(name) {
    const uniforms = REGION_COMPONENTS
        .map(c => `uniform float ${name}_${c};`)
        .join('\n');
    const expr = REGION_COMPONENTS.map(c => `${name}_${c}`).join(', ');
    return `${uniforms}\n#define ${name} vec4(${expr})\n`;
}

class TextureRegion {
    constructor(pipeline, name) {
        this.pipeline = pipeline;
        this.locations = REGION_COMPONENTS.map(
            c => pipeline.get_uniform_location(`${name}_${c}`)
        );
    }

    update({usedWidth, usedHeight, width, height}) {
        const [scaleX, scaleY, maxX, maxY] = this.locations;
        this.pipeline.set_uniform_1f(scaleX, usedWidth / width);
        this.pipeline.set_uniform_1f(scaleY, usedHeight / height);
        this.pipeline.set_uniform_1f(maxX, (usedWidth - 0.5) / width);
        this.pipeline.set_uniform_1f(maxY, (usedHeight - 0.5) / height);
    }
}

function textureFits(owner, width, height, capWidth, capHeight) {
    if (width > capWidth || height > capHeight)
        return false;
    if (width * 2 > capWidth && height * 2 > capHeight) {
        owner.shrinkableSince = 0;
        return true;
    }
    const now = GLib.get_monotonic_time();
    owner.shrinkableSince ||= now;
    return now - owner.shrinkableSince < SHRINK_DELAY_US;
}

function largestViewSize() {
    let width = 1;
    let height = 1;
    for (const view of global.stage.peek_stage_views()) {
        const fb = view.get_framebuffer();
        width = Math.max(width, fb.get_width());
        height = Math.max(height, fb.get_height());
    }
    return {width, height};
}

function getTextureCapacity(size, capacity, limit) {
    if (size > capacity) {
        const grown = Math.ceil(size * TEXTURE_HEADROOM);
        return size <= limit ? Math.min(grown, limit) : grown;
    }
    if (size * 2 <= capacity)
        return size;
    return capacity;
}

function getCaptureSnippet() {
    return getCachedSnippet(CAPTURE_REGION, () => {
        const snippet = Cogl.Snippet.new(
            Cogl.SnippetHook.TEXTURE_LOOKUP,
            `${regionDeclarations(CAPTURE_REGION)}\n${REGION_SAMPLE_FN}`,
            null
        );
        snippet.set_replace(
            `cogl_texel = ubac_sample_region(cogl_sampler, cogl_tex_coord.st, ${CAPTURE_REGION});`
        );
        return snippet;
    });
}

// ---------------------------------------------------------------------------
// Geometry & offscreen helpers for live stage capture
// ---------------------------------------------------------------------------
function geometryFromCorners(corners, framebuffer) {
    if (!corners.flat().every(Number.isFinite))
        return null;
    const xs = corners.map(pt => pt[0]);
    const ys = corners.map(pt => pt[1]);
    const sourceX = Math.floor(Math.min(...xs) + PIXEL_EPSILON);
    const sourceY = Math.floor(Math.min(...ys) + PIXEL_EPSILON);
    const width = Math.max(1, Math.ceil(Math.max(...xs) - PIXEL_EPSILON) - sourceX);
    const height = Math.max(1, Math.ceil(Math.max(...ys) - PIXEL_EPSILON) - sourceY);

    const clippedX = Math.max(0, sourceX);
    const clippedY = Math.max(0, sourceY);
    const destX = clippedX - sourceX;
    const destY = clippedY - sourceY;
    const copyW = Math.max(0, Math.min(width - destX, framebuffer.get_width() - clippedX));
    const copyH = Math.max(0, Math.min(height - destY, framebuffer.get_height() - clippedY));
    return {
        sourceX: clippedX,
        sourceY: clippedY,
        destinationX: destX,
        destinationY: destY,
        copyWidth: copyW,
        copyHeight: copyH,
        width,
        height,
    };
}

function captureGeometry(actor, framebuffer) {
    const m = framebuffer.get_modelview_matrix()
        .multiply(framebuffer.get_projection_matrix())
        .to_float();
    const vx = framebuffer.get_viewport_x();
    const vy = framebuffer.get_viewport_y();
    const vw = framebuffer.get_viewport_width();
    const vh = framebuffer.get_viewport_height();
    const corners = [[0, 0], [actor.width, 0], [0, actor.height], [actor.width, actor.height]]
        .map(([x, y]) => {
            const w = x * m[3] + y * m[7] + m[15];
            return [
                vx + ((x * m[0] + y * m[4] + m[12]) / w + 1) * vw / 2,
                vy + (1 - (x * m[1] + y * m[5] + m[13]) / w) * vh / 2,
            ];
        });
    return geometryFromCorners(corners, framebuffer);
}

function viewCaptureGeometry(actor, view) {
    const layout = view.layout;
    const scale = view.get_scale();
    const corners = actor.get_abs_allocation_vertices()
        .map(v => [(v.x - layout.x) * scale, (v.y - layout.y) * scale]);
    return geometryFromCorners(corners, view.get_framebuffer());
}

function isRedirectedOffscreen(actor) {
    const redirect = actor.offscreen_redirect;
    if (redirect & (Clutter.OffscreenRedirect.ALWAYS | Clutter.OffscreenRedirect.ON_IDLE))
        return true;
    if (!(redirect & Clutter.OffscreenRedirect.AUTOMATIC_FOR_OPACITY))
        return false;
    const parent = actor.get_parent();
    const parentOpacity = parent ? parent.get_paint_opacity() : 255;
    return actor.opacity * parentOpacity < 255 * 255 && actor.has_overlaps();
}

function isPaintedOffscreen(actor) {
    return isRedirectedOffscreen(actor) || actor.get_effects()
        .some(e => e instanceof Clutter.OffscreenEffect && e.enabled);
}

function isBackdropOutsideOffscreen(actor) {
    let outermost = null;
    for (let anc = actor.get_parent(); anc; anc = anc.get_parent()) {
        if (isPaintedOffscreen(anc))
            outermost = anc;
    }
    return outermost !== null && !outermost.contains(global.window_group);
}

function captureRectangles(paintContext, view, geometry) {
    const {sourceX, sourceY, copyWidth, copyHeight} = geometry;
    const full = {x: sourceX, y: sourceY, width: copyWidth, height: copyHeight};
    const damage = paintContext.get_redraw_clip();
    if (!damage || !view)
        return [full];

    const layout = view.layout;
    const scale = view.get_scale();
    const inset = Number.isInteger(scale) ? 0 : 1;
    const start = (logical, limit) => Math.floor(logical * scale) <= limit
        ? limit : Math.ceil((logical + inset) * scale);
    const end = (logical, limit) => Math.ceil(logical * scale) >= limit
        ? limit : Math.floor((logical - inset) * scale);

    const rects = [];
    const it = new Mtk.RegionIterator();
    for (it.init(damage); !it.at_end(); it.next()) {
        const r = it.rectangle;
        const x = start(r.x - layout.x, sourceX);
        const y = start(r.y - layout.y, sourceY);
        const right = end(r.x + r.width - layout.x, sourceX + copyWidth);
        const bottom = end(r.y + r.height - layout.y, sourceY + copyHeight);
        if (right > x && bottom > y)
            rects.push({x, y, width: right - x, height: bottom - y});
    }
    return rects;
}

function coversCapture(rects, geometry) {
    if (rects.length === 1) {
        const r = rects[0];
        return r.x === geometry.sourceX && r.y === geometry.sourceY &&
               r.width === geometry.copyWidth && r.height === geometry.copyHeight;
    }
    const bounds = new Mtk.Rectangle({
        x: geometry.sourceX,
        y: geometry.sourceY,
        width: geometry.copyWidth,
        height: geometry.copyHeight,
    });
    const uncovered = Mtk.Region.create_rectangle(bounds);
    for (const r of rects)
        uncovered.subtract_rectangle(new Mtk.Rectangle(r));
    return uncovered.is_empty();
}

function queueBackdropRedraw(actor) {
    for (const cap of _captures) {
        const other = cap.get_actor();
        if (other && other !== actor && other.mapped)
            other.queue_redraw();
    }
}

// ---------------------------------------------------------------------------
// Backdrop output & capture Clutter effects
// ---------------------------------------------------------------------------
const UbacDockBackdropOutputEffect = GObject.registerClass({
    GTypeName: 'UbacDockBackdropOutputEffect',
}, class UbacDockBackdropOutputEffect extends Clutter.Effect {
    _init(capture) {
        super._init();
        this.capture = capture;
    }

    vfunc_paint_node(node, _paintContext, _flags) {
        const actor = this.get_actor();
        const opacity = actor.get_paint_opacity() / 255;
        const current = this.capture.target;
        if (!current)
            return;

        const targets = current.inClone || current === this.capture.targets.get(null)
            ? [current]
            : [...this.capture.targets.entries()].filter(([v]) => v).map(([, t]) => t);

        for (const t of targets) {
            const g = t.geometry;
            if (!g || g.copyWidth <= 0 || g.copyHeight <= 0)
                continue;
            const {destinationX: x, destinationY: y, copyWidth: w, copyHeight: h} = g;
            SHARED_COLOR.init_from_4f(opacity, opacity, opacity, opacity);
            t.pipeline.set_color(SHARED_COLOR);
            const texNode = new Clutter.PipelineNode(t.pipeline);
            SHARED_BOX.init(
                actor.width * x / t.usedWidth,
                actor.height * y / t.usedHeight,
                actor.width * (x + w) / t.usedWidth,
                actor.height * (y + h) / t.usedHeight
            );
            texNode.add_texture_rectangle(
                SHARED_BOX,
                x / t.width, y / t.height,
                (x + w) / t.width, (y + h) / t.height
            );
            node.add_child(texNode);
        }
    }
});

const UbacDockBackdropCaptureEffect = GObject.registerClass({
    GTypeName: 'UbacDockBackdropCaptureEffect',
}, class UbacDockBackdropCaptureEffect extends Clutter.Effect {
    _init(contentActor) {
        super._init();
        this.target = null;
        this.targets = new Map();
        this.cloneTargets = new Map();
        this.cloneViewPaint = -1;
        this.clonesPainted = 0;
        this.viewDestroyIds = new Map();
        this.actorGeometry = null;
        this.output = new St.Widget();
        this.output.add_constraint(new Clutter.BindConstraint({
            source: contentActor,
            coordinate: Clutter.BindCoordinate.SIZE,
        }));
        this.output.add_effect(new UbacDockBackdropOutputEffect(this));
        this.output.connect('destroy', () => (this.output = null));
        contentActor.add_child(this.output);
    }

    ensureFramebuffer(targets, key, width, height, sourceFb, view) {
        const ctx = sourceFb.get_context();
        const cached = targets.get(key) ?? null;
        const reusable = cached !== null && cached.context === ctx &&
            (!view || cached.sourceFramebuffer === sourceFb);
        if (reusable && textureFits(cached, width, height, cached.width, cached.height)) {
            if (cached.usedWidth !== width || cached.usedHeight !== height) {
                cached.usedWidth = width;
                cached.usedHeight = height;
                cached.framebuffer.clear4f(Cogl.BufferBit.COLOR, 0, 0, 0, 0);
                cached.region.update(cached);
            }
            this.target = cached;
            return;
        }

        let texW = width;
        let texH = height;
        if (reusable) {
            const limit = largestViewSize();
            texW = getTextureCapacity(width, cached.width, limit.width);
            texH = getTextureCapacity(height, cached.height, limit.height);
        }
        const texture = Cogl.Texture2D.new_with_size(ctx, texW, texH);
        texture.set_components(Cogl.TextureComponents.RGBA);
        texture.allocate();

        const framebuffer = Cogl.Offscreen.new_with_texture(texture);
        framebuffer.allocate();
        framebuffer.clear4f(Cogl.BufferBit.COLOR, 0, 0, 0, 0);

        const pipeline = Cogl.Pipeline.new(ctx);
        pipeline.set_layer_texture(0, texture);
        pipeline.set_layer_filters(0, Cogl.PipelineFilter.LINEAR, Cogl.PipelineFilter.LINEAR);
        pipeline.set_layer_wrap_mode(0, Cogl.PipelineWrapMode.CLAMP_TO_EDGE);
        pipeline.add_layer_snippet(0, getCaptureSnippet());

        this.target = {
            texture,
            framebuffer,
            pipeline,
            context: ctx,
            width: texW,
            height: texH,
            usedWidth: width,
            usedHeight: height,
            region: new TextureRegion(pipeline, CAPTURE_REGION),
            sourceFramebuffer: view ? sourceFb : null,
        };
        this.target.region.update(this.target);
        targets.set(key, this.target);
        if (view && !this.viewDestroyIds.has(view))
            this.viewDestroyIds.set(view, view.connect('destroy', () => this.releaseView(view)));
    }

    cloneTargetsFor(view) {
        let targets = this.cloneTargets.get(view);
        if (!targets) {
            targets = new Map();
            this.cloneTargets.set(view, targets);
        }
        const now = GLib.get_monotonic_time();
        for (const [key, t] of targets) {
            if (now - t.lastUsed > CLONE_TARGET_LIFETIME_US)
                targets.delete(key);
        }
        return targets;
    }

    releaseView(view) {
        if (this.target && [this.targets.get(view), ...(this.cloneTargets.get(view)?.values() ?? [])]
            .includes(this.target))
            this.target = null;
        this.targets.delete(view);
        this.cloneTargets.delete(view);
        const id = this.viewDestroyIds.get(view);
        if (id)
            view.disconnect(id);
        this.viewDestroyIds.delete(view);
    }

    vfunc_paint_node(node, paintContext) {
        const actor = this.get_actor();
        let sourceFb = _paintedView ? paintContext.get_framebuffer() : null;
        if (!sourceFb) {
            node.add_child(new Clutter.ActorNode(actor, -1));
            return;
        }

        const pview = _paintedView;
        let view = pview.get_framebuffer() === sourceFb ? pview : null;
        const inClone = actor.is_in_clone_paint();
        let geometry;
        if (!view && !inClone && isBackdropOutsideOffscreen(actor)) {
            view = pview;
            sourceFb = view.get_framebuffer();
            geometry = viewCaptureGeometry(actor, view);
        } else {
            geometry = captureGeometry(actor, sourceFb);
        }
        if (!geometry)
            return;

        if (inClone) {
            if (this.cloneViewPaint !== _viewPaints) {
                this.cloneViewPaint = _viewPaints;
                this.clonesPainted = 0;
            }
            this.ensureFramebuffer(
                this.cloneTargetsFor(view),
                this.clonesPainted++,
                geometry.width,
                geometry.height,
                sourceFb,
                view
            );
        } else {
            const verts = actor.get_abs_allocation_vertices()
                .flatMap(v => [v.x, v.y, v.z]);
            if (!this.actorGeometry?.every((v, i) => v === verts[i])) {
                for (const t of this.targets.values())
                    t.geometry = null;
                this.actorGeometry = verts;
            }
            this.ensureFramebuffer(this.targets, view, geometry.width, geometry.height, sourceFb, view);
        }

        this.target.geometry = geometry;
        this.target.inClone = inClone;
        this.target.lastUsed = GLib.get_monotonic_time();
        const rects = captureRectangles(paintContext, view, geometry);
        for (const r of rects) {
            if (r.width <= 0 || r.height <= 0)
                continue;
            blitFramebuffer(
                sourceFb,
                this.target.framebuffer,
                r.x,
                r.y,
                geometry.destinationX + r.x - geometry.sourceX,
                geometry.destinationY + r.y - geometry.sourceY,
                r.width,
                r.height
            );
        }

        node.add_child(new Clutter.ActorNode(actor, -1));
        if (rects.length > 0 && !coversCapture(rects, geometry))
            queueBackdropRedraw(actor);
    }

    vfunc_set_actor(actor) {
        if (!actor)
            this.release();
        super.vfunc_set_actor(actor);
        if (actor)
            _captures.add(this);
    }

    release() {
        _captures.delete(this);
        if (this.output)
            this.output.destroy();
        for (const view of [...this.viewDestroyIds.keys()])
            this.releaseView(view);
        this.targets.clear();
        this.cloneTargets.clear();
        this.target = null;
        this.actorGeometry = null;
    }
});

// ---------------------------------------------------------------------------
// Dual-Kawase Blur with exact per-corner SDF cutout locked to `.dash-background`
// ---------------------------------------------------------------------------
const DOWNSAMPLE_DECL = `
uniform float halfpixel_x;
uniform float halfpixel_y;
#define halfpixel vec2(halfpixel_x, halfpixel_y)
${regionDeclarations(SOURCE_REGION)}
${REGION_SAMPLE_FN}
#define source_sample(uv) ubac_sample_region(cogl_sampler0, uv, ${SOURCE_REGION})
`;

const DOWNSAMPLE_CODE = `
vec2 uv = cogl_tex_coord_in[0].xy * ${SOURCE_REGION}.xy;
vec4 sum = source_sample(uv) * 4.0;
sum += source_sample(uv - halfpixel * 2.0);
sum += source_sample(uv + halfpixel * 2.0);
sum += source_sample(uv + vec2(halfpixel.x, -halfpixel.y) * 2.0);
sum += source_sample(uv - vec2(halfpixel.x, -halfpixel.y) * 2.0);
cogl_color_out = sum / 8.0;
`;

const UPSAMPLE_DECL = `
uniform float halfpixel_x;
uniform float halfpixel_y;
#define halfpixel vec2(halfpixel_x, halfpixel_y)
uniform float level_blend;
${regionDeclarations(SOURCE_REGION)}
${REGION_SAMPLE_FN}
#define source_sample(uv) ubac_sample_region(cogl_sampler0, uv, ${SOURCE_REGION})
${regionDeclarations(ORIGINAL_REGION)}
#define original_sample() ubac_sample_region(cogl_sampler1, cogl_tex_coord1_in.xy * ${ORIGINAL_REGION}.xy, ${ORIGINAL_REGION})
`;

const UPSAMPLE_CODE = `
vec2 uv = cogl_tex_coord_in[0].xy * ${SOURCE_REGION}.xy;
vec4 sum = source_sample(uv - halfpixel);
sum += source_sample(uv + halfpixel);
sum += source_sample(uv + vec2(halfpixel.x, -halfpixel.y));
sum += source_sample(uv - vec2(halfpixel.x, -halfpixel.y));
vec4 color = sum / 4.0;
if (level_blend < 1.0)
    color = mix(original_sample(), color, level_blend);
cogl_color_out = color;
`;

const UPSAMPLE_OUTPUT_DECL = `${UPSAMPLE_DECL}
uniform float opacity_factor;
uniform float brightness;
uniform float output_width;
uniform float output_height;
uniform float mask_x;
uniform float mask_y;
uniform float mask_width;
uniform float mask_height;
uniform float corner_tl;
uniform float corner_tr;
uniform float corner_bl;
uniform float corner_br;
uniform float edge_inset;
uniform float ubac_resource_scale;

float ubac_dither(vec2 position) {
    return fract(52.9829189 * fract(dot(position, vec2(0.06711056, 0.00583715)))) - 0.5;
}

float ubac_corner_coverage(vec2 position) {
    vec2 fullSize = max(vec2(mask_width, mask_height), vec2(1.0));
    float inset = clamp(edge_inset, 0.0, min(fullSize.x, fullSize.y) * 0.25);
    vec2 size = max(fullSize - vec2(inset * 2.0), vec2(1.0));
    vec2 point = position - vec2(mask_x, mask_y) - fullSize * 0.5;
    float rawR = (point.x < 0.0)
        ? (point.y < 0.0 ? corner_tl : corner_bl)
        : (point.y < 0.0 ? corner_tr : corner_br);
    float r = clamp(rawR > 0.0 ? max(0.0, rawR - inset) : 0.0, 0.0, min(size.x, size.y) * 0.5);
    vec2 q = abs(point) - size * 0.5 + vec2(r);
    float distance = length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - r;
    float aa = clamp(1.0 / max(ubac_resource_scale, 1.0), 0.45, 1.0);
    return 1.0 - smoothstep(-aa * 0.5, aa * 0.5, distance);
}
`;

const UPSAMPLE_OUTPUT_CODE = `
vec4 sourceColor = original_sample();
vec4 filteredColor = sourceColor;
if (level_blend > 0.0) {
    vec4 color = source_sample(cogl_tex_coord_in[0].xy * ${SOURCE_REGION}.xy);
    filteredColor = mix(sourceColor, color, level_blend);
}
filteredColor.rgb *= brightness;
cogl_color_out = mix(sourceColor, filteredColor, opacity_factor) * cogl_color_in.a;
vec2 position = cogl_tex_coord_in[0].xy * vec2(output_width, output_height);
cogl_color_out.rgb += ubac_dither(position * ubac_resource_scale) * 2.0 / 255.0 * cogl_color_out.a;
cogl_color_out *= ubac_corner_coverage(position);
`;

function levelSize(size, level) {
    return Math.max(1, Math.ceil(size / 2 ** level));
}

function getKawaseConfiguration(radius) {
    const variance = (radius / 4) ** 2;
    const firstLevelVariance = 3 / 2;
    if (variance <= firstLevelVariance)
        return {passes: 1, blend: variance / firstLevelVariance};

    let accumulated = firstLevelVariance;
    let passes = 2;
    let levelVar = 10;
    while (accumulated + levelVar < variance) {
        accumulated += levelVar;
        levelVar *= 4;
        passes++;
    }
    return {passes, blend: (variance - accumulated) / levelVar};
}

function getKawaseInputBounds(bounds, width, height, scale, passes) {
    const alignment = 2 ** passes;
    const padding = 4 * alignment;
    const left = Math.min(
        width * scale,
        Math.max(0, Math.floor((bounds.x * scale - padding) / alignment) * alignment)
    );
    const top = Math.min(
        height * scale,
        Math.max(0, Math.floor((bounds.y * scale - padding) / alignment) * alignment)
    );
    const right = Math.max(
        left,
        Math.min(width * scale, Math.ceil(((bounds.x + bounds.width) * scale + padding) / alignment) * alignment)
    );
    const bottom = Math.max(
        top,
        Math.min(height * scale, Math.ceil(((bounds.y + bounds.height) * scale + padding) / alignment) * alignment)
    );
    return {
        x: left / scale,
        y: top / scale,
        width: (right - left) / scale,
        height: (bottom - top) / scale,
    };
}

function getEffectBounds(actor) {
    if (actor.has_clip) {
        const [x, y, width, height] = actor.get_clip();
        return {x, y, width, height};
    }
    return {x: 0, y: 0, width: actor.width, height: actor.height};
}

function setUniformFloat(pipeline, name, value) {
    const loc = pipeline.get_uniform_location(name);
    if (loc !== -1)
        pipeline.set_uniform_1f(loc, value);
}

function setUniformVec2(pipeline, name, x, y) {
    setUniformFloat(pipeline, `${name}_x`, x);
    setUniformFloat(pipeline, `${name}_y`, y);
}

const UbacDockKawaseBlurEffect = GObject.registerClass({
    GTypeName: 'UbacDockKawaseBlurEffect',
}, class UbacDockKawaseBlurEffect extends Clutter.Effect {
    _init(params = {}) {
        super._init();
        this.downTargets = [];
        this.upTargets = [];
        this.downPipelines = [];
        this.upPipelines = [];
        this.outputPipeline = null;
        this.regions = new Map();
        this.width = 0;
        this.height = 0;
        this.logicalWidth = 0;
        this.logicalHeight = 0;
        this.x = 0;
        this.y = 0;
        this.capacityWidth = 0;
        this.capacityHeight = 0;
        this.shrinkableSince = 0;
        this.context = null;
        this.appliedSampling = null;
        this.blurValid = false;
        this.appliedUniforms = null;
        this.releaseId = 0;

        this._unscaledRadius = params.unscaledRadius ?? 24;
        this._brightness = params.brightness ?? 0.88;
        this._opacityFactor = params.opacityFactor ?? 1.0;
        this._cornerTL = params.cornerTL ?? 23;
        this._cornerTR = params.cornerTR ?? 23;
        this._cornerBL = params.cornerBL ?? 23;
        this._cornerBR = params.cornerBR ?? 23;
        this._edgeInset = params.edgeInset ?? 0.5;
    }

    set unscaledRadius(value) {
        const v = Math.max(0, Math.min(200, Number(value) || 0));
        if (this._unscaledRadius === v)
            return;
        this._unscaledRadius = v;
        this.queue_repaint();
    }

    get unscaledRadius() {
        return this._unscaledRadius;
    }

    set brightness(value) {
        const v = Math.max(0, Math.min(1, Number(value) || 0));
        if (this._brightness === v)
            return;
        this._brightness = v;
        if (this.outputPipeline)
            setUniformFloat(this.outputPipeline, 'brightness', v);
        this.queue_repaint();
    }

    get brightness() {
        return this._brightness;
    }

    setCorners({tl, tr, bl, br, inset}) {
        if (
            this._cornerTL === tl &&
            this._cornerTR === tr &&
            this._cornerBL === bl &&
            this._cornerBR === br &&
            this._edgeInset === inset
        )
            return;
        this._cornerTL = tl;
        this._cornerTR = tr;
        this._cornerBL = bl;
        this._cornerBR = br;
        this._edgeInset = inset;
        this.queue_repaint();
    }

    _createRenderTarget(context, width, height) {
        const texture = Cogl.Texture2D.new_with_size(context, width, height);
        texture.set_components(Cogl.TextureComponents.RGBA);
        texture.allocate();

        const framebuffer = Cogl.Offscreen.new_with_texture(texture);
        framebuffer.allocate();

        const layerPipeline = Cogl.Pipeline.new(context);
        layerPipeline.set_layer_texture(0, texture);
        return {texture, framebuffer, layerPipeline, width, height, usedWidth: 0, usedHeight: 0};
    }

    _createPass(source, context, declarations, code, original = null, outputPass = false) {
        const pipeline = Cogl.Pipeline.new(context);
        pipeline.set_layer_texture(0, source.texture);
        pipeline.set_layer_filters(0, Cogl.PipelineFilter.LINEAR, Cogl.PipelineFilter.LINEAR);
        pipeline.set_layer_wrap_mode(0, Cogl.PipelineWrapMode.CLAMP_TO_EDGE);
        const snippet = getCachedSnippet(`${declarations}\n${code}`, () => {
            const s = Cogl.Snippet.new(Cogl.SnippetHook.FRAGMENT, declarations, null);
            s.set_replace(code);
            return s;
        });
        pipeline.add_snippet(snippet);

        this.regions.set(pipeline, {
            source: new TextureRegion(pipeline, SOURCE_REGION),
            original: original ? new TextureRegion(pipeline, ORIGINAL_REGION) : null,
        });
        setUniformVec2(pipeline, 'halfpixel', 0.5 / source.width, 0.5 / source.height);
        if (original) {
            pipeline.set_layer_texture(1, original.texture);
            pipeline.set_layer_filters(1, Cogl.PipelineFilter.LINEAR, Cogl.PipelineFilter.LINEAR);
            pipeline.set_layer_wrap_mode(1, Cogl.PipelineWrapMode.CLAMP_TO_EDGE);
            setUniformFloat(pipeline, 'level_blend', 1);
        }
        if (outputPass) {
            setUniformFloat(pipeline, 'brightness', this._brightness);
            setUniformFloat(pipeline, 'opacity_factor', this._opacityFactor);
        }
        return pipeline;
    }

    _ensureTargets(context, bounds, scale, passes) {
        const {x, y, width: logicalWidth, height: logicalHeight} = bounds;
        const width = Math.max(1, Math.ceil(logicalWidth * scale));
        const height = Math.max(1, Math.ceil(logicalHeight * scale));
        if (this.context !== context) {
            this.releaseTargets();
            this.capacityWidth = width;
            this.capacityHeight = height;
            this.context = context;
        } else if (!textureFits(this, width, height, this.capacityWidth, this.capacityHeight)) {
            const limit = largestViewSize();
            const capW = getTextureCapacity(width, this.capacityWidth, limit.width);
            const capH = getTextureCapacity(height, this.capacityHeight, limit.height);
            this.releaseTargets();
            this.capacityWidth = capW;
            this.capacityHeight = capH;
            this.context = context;
        }

        const prevCount = this.downTargets.length;
        for (let level = this.downTargets.length; level <= passes; level++) {
            this.downTargets.push(this._createRenderTarget(
                context,
                levelSize(this.capacityWidth, level),
                levelSize(this.capacityHeight, level)
            ));
        }
        for (let level = Math.max(1, this.downPipelines.length); level <= passes; level++) {
            this.downPipelines[level] = this._createPass(
                this.downTargets[level - 1],
                context,
                DOWNSAMPLE_DECL,
                DOWNSAMPLE_CODE
            );
        }
        for (let level = Math.max(1, this.upTargets.length); level < passes; level++) {
            this.upTargets[level] = this._createRenderTarget(
                context,
                levelSize(this.capacityWidth, level),
                levelSize(this.capacityHeight, level)
            );
            this.upPipelines[level] = this._createPass(
                this.downTargets[level + 1],
                context,
                UPSAMPLE_DECL,
                UPSAMPLE_CODE,
                this.downTargets[level]
            );
        }
        if (!this.outputPipeline) {
            this.outputPipeline = this._createPass(
                this.downTargets[1],
                context,
                UPSAMPLE_OUTPUT_DECL,
                UPSAMPLE_OUTPUT_CODE,
                this.downTargets[0],
                true
            );
        }

        const resized = prevCount !== this.downTargets.length ||
            this.width !== width || this.height !== height;
        if (!resized && this.logicalWidth === logicalWidth && this.logicalHeight === logicalHeight &&
            this.x === x && this.y === y)
            return;

        this.blurValid = false;
        if (resized) {
            this.downTargets.forEach((t, level) => {
                t.usedWidth = levelSize(width, level);
                t.usedHeight = levelSize(height, level);
                t.framebuffer.set_viewport(0, 0, t.usedWidth, t.usedHeight);
            });
            this.upTargets.forEach((t, level) => {
                t.usedWidth = levelSize(width, level);
                t.usedHeight = levelSize(height, level);
                t.framebuffer.set_viewport(0, 0, t.usedWidth, t.usedHeight);
            });
            this.downPipelines.forEach((p, level) =>
                this.regions.get(p).source.update(this.downTargets[level - 1]));
            this.upPipelines.forEach((p, level) => {
                const regs = this.regions.get(p);
                regs.source.update(this.downTargets[level + 1]);
                regs.original.update(this.downTargets[level]);
            });
            const outRegs = this.regions.get(this.outputPipeline);
            outRegs.source.update(this.downTargets[1]);
            outRegs.original.update(this.downTargets[0]);
        }

        this.downTargets.forEach(t =>
            t.framebuffer.orthographic(bounds.x, bounds.y, bounds.x + bounds.width, bounds.y + bounds.height, -1, 1));
        this.upTargets.forEach(t =>
            t.framebuffer.orthographic(bounds.x, bounds.y, bounds.x + bounds.width, bounds.y + bounds.height, -1, 1));

        this.width = width;
        this.height = height;
        this.logicalWidth = logicalWidth;
        this.logicalHeight = logicalHeight;
        this.x = x;
        this.y = y;
    }

    _updateSampling(passes, blend) {
        if (this.appliedSampling?.passes === passes && this.appliedSampling.blend === blend)
            return;
        for (let level = passes - 1; level >= 1; level--) {
            const p = this.upPipelines[level];
            const src = level === passes - 1 ? this.downTargets[level + 1] : this.upTargets[level + 1];
            p.set_layer_texture(0, src.texture);
            this.regions.get(p).source.update(src);
            setUniformFloat(p, 'level_blend', level === passes - 1 ? blend : 1);
        }
        const outSrc = passes === 1 ? this.downTargets[1] : this.upTargets[1];
        this.outputPipeline.set_layer_texture(0, outSrc.texture);
        this.regions.get(this.outputPipeline).source.update(outSrc);
        setUniformFloat(this.outputPipeline, 'level_blend', passes === 1 ? blend : 1);
        this.appliedSampling = {passes, blend};
        this.blurValid = false;
    }

    _updateOutputUniforms(actor, outputBounds) {
        const surface = getEffectBounds(actor);
        const resourceScale = actor.get_resource_scale();
        const uniforms = [
            this._cornerTL, this._cornerTR, this._cornerBL, this._cornerBR, this._edgeInset,
            outputBounds.width, outputBounds.height,
            surface.x - outputBounds.x, surface.y - outputBounds.y, surface.width, surface.height,
            resourceScale,
        ];
        if (this.appliedUniforms?.every((v, idx) => v === uniforms[idx]))
            return;

        const p = this.outputPipeline;
        setUniformFloat(p, 'corner_tl', this._cornerTL);
        setUniformFloat(p, 'corner_tr', this._cornerTR);
        setUniformFloat(p, 'corner_bl', this._cornerBL);
        setUniformFloat(p, 'corner_br', this._cornerBR);
        setUniformFloat(p, 'edge_inset', this._edgeInset);
        setUniformFloat(p, 'output_width', outputBounds.width);
        setUniformFloat(p, 'output_height', outputBounds.height);
        setUniformFloat(p, 'mask_x', surface.x - outputBounds.x);
        setUniformFloat(p, 'mask_y', surface.y - outputBounds.y);
        setUniformFloat(p, 'mask_width', surface.width);
        setUniformFloat(p, 'mask_height', surface.height);
        setUniformFloat(p, 'ubac_resource_scale', resourceScale);
        this.appliedUniforms = uniforms;
    }

    vfunc_paint_node(node, paintContext, flags) {
        const actor = this.get_actor();
        const bounds = getEffectBounds(actor);
        if (bounds.width <= 0 || bounds.height <= 0)
            return;

        const framebuffer = _paintedView ? paintContext.get_framebuffer() : null;
        const context = framebuffer ? framebuffer.get_context() : this.context;
        if (!context) {
            node.add_child(new Clutter.ActorNode(actor, -1));
            return;
        }

        const scale = actor.get_resource_scale();
        const themeScale = St.ThemeContext.get_for_stage(actor.get_stage()).scale_factor;
        const {passes, blend} = getKawaseConfiguration(this._unscaledRadius * themeScale * scale);
        const inputBounds = actor.has_clip
            ? getKawaseInputBounds(bounds, actor.width, actor.height, scale, passes)
            : bounds;
        if (inputBounds.width <= 0 || inputBounds.height <= 0)
            return;

        this._ensureTargets(context, inputBounds, scale, passes);
        this._updateSampling(passes, blend);

        const refreshesInput = framebuffer !== null &&
            (actor._ubacLiveInput || flags & Clutter.EffectPaintFlags.ACTOR_DIRTY);
        if (!this.blurValid || refreshesInput) {
            const actorLayer = Clutter.LayerNode.new_to_framebuffer(
                this.downTargets[0].framebuffer,
                this.downTargets[0].layerPipeline
            );
            actorLayer.set_name('UbacDockKawase source');
            actorLayer.add_child(new Clutter.ActorNode(actor, 255));
            node.add_child(actorLayer);

            for (let level = 1; level <= passes; level++) {
                if (passes === 1 && blend === 0)
                    break;
                const target = this.downTargets[level];
                const layer = Clutter.LayerNode.new_to_framebuffer(target.framebuffer, target.layerPipeline);
                layer.set_name(`UbacDockKawase downsample ${level}`);
                const passNode = new Clutter.PipelineNode(this.downPipelines[level]);
                SHARED_BOX.init(inputBounds.x, inputBounds.y, inputBounds.x + inputBounds.width, inputBounds.y + inputBounds.height);
                passNode.add_rectangle(SHARED_BOX);
                layer.add_child(passNode);
                node.add_child(layer);
            }
            for (let level = passes - 1; level >= 1; level--) {
                const target = this.upTargets[level];
                const layer = Clutter.LayerNode.new_to_framebuffer(target.framebuffer, target.layerPipeline);
                layer.set_name(`UbacDockKawase upsample ${level}`);
                const passNode = new Clutter.PipelineNode(this.upPipelines[level]);
                SHARED_BOX.init(inputBounds.x, inputBounds.y, inputBounds.x + inputBounds.width, inputBounds.y + inputBounds.height);
                passNode.add_rectangle(SHARED_BOX);
                layer.add_child(passNode);
                node.add_child(layer);
            }
            this.blurValid = true;
        }

        this._updateOutputUniforms(actor, inputBounds);
        const opacity = actor.get_paint_opacity() / 255;
        SHARED_COLOR.init_from_4f(opacity, opacity, opacity, opacity);
        this.outputPipeline.set_color(SHARED_COLOR);
        const outputNode = new Clutter.PipelineNode(this.outputPipeline);
        outputNode.set_name('UbacDockKawase output');
        SHARED_BOX.init(inputBounds.x, inputBounds.y, inputBounds.x + inputBounds.width, inputBounds.y + inputBounds.height);
        outputNode.add_rectangle(SHARED_BOX);
        node.add_child(outputNode);
    }

    releaseTargets() {
        this.downTargets = [];
        this.upTargets = [];
        this.downPipelines = [];
        this.upPipelines = [];
        this.outputPipeline = null;
        this.regions.clear();
        this.width = 0;
        this.height = 0;
        this.logicalWidth = 0;
        this.logicalHeight = 0;
        this.capacityWidth = 0;
        this.capacityHeight = 0;
        this.shrinkableSince = 0;
        this.context = null;
        this.appliedSampling = null;
        this.appliedUniforms = null;
        this.blurValid = false;
    }

    cancelRelease() {
        if (this.releaseId) {
            GLib.source_remove(this.releaseId);
            this.releaseId = 0;
        }
    }

    vfunc_set_actor(actor) {
        if (!actor) {
            this.cancelRelease();
            this.releaseTargets();
        }
        super.vfunc_set_actor(actor);
    }
});

// ---------------------------------------------------------------------------
// Unobtrusive zero-preferred-size host inside DockDash aligned to `.dash-background`
// ---------------------------------------------------------------------------
const UbacDockBlurLayer = GObject.registerClass({
    GTypeName: 'UbacDockBlurLayer',
}, class UbacDockBlurLayer extends Clutter.Actor {
    _init() {
        super._init({
            name: 'ubacDockBlurLayer',
            reactive: false,
            clip_to_allocation: false,
            x_align: Clutter.ActorAlign.START,
            y_align: Clutter.ActorAlign.START,
        });
        this._childActor = null;
        this._targetBox = null;
    }

    setContent(childActor) {
        this._childActor = childActor;
        if (childActor && !childActor.get_parent())
            this.add_child(childActor);
    }

    setTargetBox(box) {
        this._targetBox = box;
    }

    vfunc_get_preferred_width(_forHeight) {
        return [0, 0];
    }

    vfunc_get_preferred_height(_forWidth) {
        return [0, 0];
    }

    vfunc_allocate(box) {
        this.set_allocation(box);
        if (this._childActor && this._targetBox)
            this._childActor.allocate(this._targetBox);
    }
});

// ---------------------------------------------------------------------------
// Public DockBlurController attached to DockDash
// ---------------------------------------------------------------------------
export class DockBlurController {
    constructor(dash) {
        this._dash = dash;
        this._destroyed = false;
        this._enabled = false;
        this._isDark = true;
        this._stageTracked = false;

        this._layerActor = new UbacDockBlurLayer();
        this._blurHost = new St.Widget({
            name: 'ubac-dock-blur-host',
            reactive: false,
            clip_to_allocation: true,
            layout_manager: new Clutter.BinLayout(),
        });
        this._contentActor = new St.Widget({
            name: 'ubac-dock-blur-content',
            reactive: false,
            x_align: Clutter.ActorAlign.FILL,
            y_align: Clutter.ActorAlign.FILL,
            x_expand: true,
            y_expand: true,
        });
        this._contentActor._ubacLiveInput = true;
        this._blurHost.add_child(this._contentActor);

        this._captureEffect = new UbacDockBackdropCaptureEffect(this._contentActor);
        this._blurHost.add_effect(this._captureEffect);

        this._blurEffect = new UbacDockKawaseBlurEffect({
            unscaledRadius: 28,
            brightness: 0.84,
        });
        this._contentActor.add_effect(this._blurEffect);
        this._layerActor.setContent(this._blurHost);
        this._blurHost.hide();

        this._interfaceSettings = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._dockSettings = new Gio.Settings({schema_id: 'org.gnome.shell.extensions.dash-to-dock'});

        this._signalIds = [];
        this._connect(this._interfaceSettings, 'changed::color-scheme', () => this.syncStyle());
        this._connect(this._interfaceSettings, 'changed::gtk-theme', () => this.syncStyle());
        this._connect(St.Settings.get(), 'notify::color-scheme', () => this.syncStyle());
        this._connect(
            St.ThemeContext.get_for_stage(global.stage),
            'changed',
            () => this.syncStyle()
        );
        this._connect(
            St.ThemeContext.get_for_stage(global.stage),
            'notify::scale-factor',
            () => this._syncCornerStyle()
        );
        this._connect(this._dash._background, 'style-changed', () => this._syncCornerStyle());
        this._connect(this._dash, 'notify::mapped', () => this.syncStyle());
        for (const key of [
            'transparency-mode',
            'custom-background-color',
            'extend-height',
            'force-straight-corner',
            'dock-position',
        ])
            this._connect(this._dockSettings, `changed::${key}`, () => this.syncStyle());

        this.syncStyle();
    }

    get layerActor() {
        return this._layerActor;
    }

    _connect(obj, signal, cb) {
        const id = obj.connect(signal, cb);
        this._signalIds.push([obj, id]);
    }

    _detectDarkMode() {
        const scheme = this._interfaceSettings.get_string('color-scheme');
        if (scheme === 'prefer-light')
            return false;
        if (scheme === 'prefer-dark')
            return true;
        const shellStyle = Main.getStyleVariant?.();
        if (shellStyle === 'light')
            return false;
        if (shellStyle === 'dark')
            return true;
        return true;
    }

    _shouldEnableBlur() {
        const transMode = this._dockSettings.get_enum('transparency-mode');
        const customBg = this._dockSettings.get_boolean('custom-background-color');
        if (transMode !== 0 || customBg)
            return false;
        const gtkTheme = this._interfaceSettings.get_string('gtk-theme');
        const sheetUri = Main.getThemeStylesheet?.()?.get_uri?.()?.toLowerCase() ?? '';
        const hasUbacTheme = gtkTheme === 'Ubac' || sheetUri.includes('/ubac/');
        return hasUbacTheme;
    }

    syncStyle() {
        if (this._destroyed)
            return;

        this._isDark = this._detectDarkMode();
        const shouldEnable = this._shouldEnableBlur();

        if (shouldEnable !== this._enabled) {
            this._enabled = shouldEnable;
            if (shouldEnable) {
                if (!this._stageTracked) {
                    retainStageTracker();
                    this._stageTracked = true;
                }
                if (this._dash.offscreen_redirect === Clutter.OffscreenRedirect.ALWAYS)
                    this._dash.offscreen_redirect = Clutter.OffscreenRedirect.AUTOMATIC_FOR_OPACITY;
            } else {
                this._blurHost.hide();
                if (this._stageTracked) {
                    releaseStageTracker();
                    this._stageTracked = false;
                }
                this._dash.offscreen_redirect = Clutter.OffscreenRedirect.ALWAYS;
            }
        }

        const dockParent = this._dash.get_parent()?.get_parent()?.get_parent?.() ?? null;
        const targets = dockParent ? [this._dash, dockParent] : [this._dash];
        for (const actor of targets) {
            if (!actor?.add_style_class_name)
                continue;
            if (shouldEnable) {
                actor.add_style_class_name('ubac-dock-blur');
                if (this._isDark) {
                    actor.add_style_class_name('ubac-dock-dark');
                    actor.remove_style_class_name('ubac-dock-light');
                } else {
                    actor.add_style_class_name('ubac-dock-light');
                    actor.remove_style_class_name('ubac-dock-dark');
                }
            } else {
                actor.remove_style_class_name('ubac-dock-blur');
                actor.remove_style_class_name('ubac-dock-dark');
                actor.remove_style_class_name('ubac-dock-light');
            }
        }

        if (this._enabled) {
            this._blurEffect.unscaledRadius = 28;
            this._blurEffect.brightness = this._isDark ? 0.84 : 1.0;
            this._syncCornerStyle();
            this._dash.queue_relayout();
        }
    }

    _hasStraightCorners() {
        let actor = this._dash._background;
        while (actor) {
            if (
                actor.has_style_class_name?.('extended') ||
                actor.has_style_class_name?.('straight-corner')
            )
                return true;
            actor = actor.get_parent?.();
        }
        return this._dockSettings.get_boolean('extend-height') ||
            this._dockSettings.get_boolean('force-straight-corner');
    }

    _syncCornerStyle() {
        if (!this._enabled || this._destroyed || !this._dash._background.get_stage())
            return;

        const bg = this._dash._background;
        const node = bg.get_theme_node();
        const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor || 1;
        let tl = node.get_border_radius(St.Corner.TOPLEFT) / scale;
        let tr = node.get_border_radius(St.Corner.TOPRIGHT) / scale;
        let bl = node.get_border_radius(St.Corner.BOTTOMLEFT) / scale;
        let br = node.get_border_radius(St.Corner.BOTTOMRIGHT) / scale;

        const straight = this._hasStraightCorners();
        if (straight) {
            tl = 0;
            tr = 0;
            bl = 0;
            br = 0;
        } else if (tl <= 0 && tr <= 0 && bl <= 0 && br <= 0 && bg.height >= 24) {
            const fallback = Math.min(23, Math.floor(Math.min(bg.width, bg.height) / 2));
            tl = fallback;
            tr = fallback;
            bl = fallback;
            br = fallback;
        }

        const bw = Math.max(
            node.get_border_width(St.Side.TOP),
            node.get_border_width(St.Side.BOTTOM),
            node.get_border_width(St.Side.LEFT),
            node.get_border_width(St.Side.RIGHT)
        ) / scale;
        const inset = Math.max(0.5, bw > 0 ? bw * 0.5 : 0.5);

        this._blurEffect.setCorners({tl, tr, bl, br, inset});
    }

    syncAllocation(bgBox) {
        if (!this._enabled || this._destroyed || !bgBox)
            return;
        const w = Math.max(0, bgBox.x2 - bgBox.x1);
        const h = Math.max(0, bgBox.y2 - bgBox.y1);
        if (w < 4 || h < 4) {
            this._blurHost.hide();
            return;
        }
        const layerBox = this._layerActor.get_allocation_box();
        const x1 = bgBox.x1 - layerBox.x1;
        const y1 = bgBox.y1 - layerBox.y1;
        const childBox = new Clutter.ActorBox();
        childBox.init(x1, y1, x1 + w, y1 + h);
        this._layerActor.setTargetBox(childBox);
        this._blurHost.allocate(childBox);
        if (!this._blurHost.visible)
            this._blurHost.show();
        this._syncCornerStyle();
    }

    destroy() {
        if (this._destroyed)
            return;
        this._destroyed = true;

        for (const [obj, id] of this._signalIds) {
            try {
                obj.disconnect(id);
            } catch (_e) {
            }
        }
        this._signalIds = [];

        if (this._stageTracked) {
            releaseStageTracker();
            this._stageTracked = false;
        }

        if (this._captureEffect && this._blurHost) {
            this._blurHost.remove_effect(this._captureEffect);
            this._captureEffect = null;
        }
        if (this._blurEffect && this._contentActor) {
            this._contentActor.remove_effect(this._blurEffect);
            this._blurEffect = null;
        }

        this._layerActor?.destroy();
        this._layerActor = null;
        this._blurHost = null;
        this._contentActor = null;
        this._interfaceSettings = null;
        this._dockSettings = null;
    }
}
