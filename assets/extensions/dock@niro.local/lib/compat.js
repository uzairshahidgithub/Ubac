// Where GNOME Shell 46 to 51 differ for the dock. St.BoxLayout takes `vertical` up to GNOME 50 and only `orientation`
// from 51 (48 added it), so every box is made through `box()` and turned through `setVertical()`.
import Clutter from "gi://Clutter";
import Cogl from "gi://Cogl";
import GObject from "gi://GObject";
import Meta from "gi://Meta";
import Shell from "gi://Shell";
import St from "gi://St";
import { PACKAGE_VERSION } from "resource:///org/gnome/shell/misc/config.js";
export const SHELL_MAJOR = Number.parseInt(PACKAGE_VERSION, 10);
/** St.BoxLayout construction params for a vertical or horizontal box. */
export function box(vertical) {
    return SHELL_MAJOR >= 48
        ? { orientation: vertical ? Clutter.Orientation.VERTICAL : Clutter.Orientation.HORIZONTAL }
        : { vertical };
}
/** Turns an existing box vertical or horizontal. */
export function setVertical(target, vertical) {
    const layout = target;
    if (SHELL_MAJOR >= 48)
        layout.orientation = vertical ? Clutter.Orientation.VERTICAL : Clutter.Orientation.HORIZONTAL;
    else
        layout.vertical = vertical;
}
/**
 * A shader effect with Shell.GLSLEffect's interface; subclasses define `buildPipeline()` (only Shell.GLSLEffect has a vfunc for it). GNOME 51 removed Shell.GLSLEffect: its snippet is then given to
 * Clutter.ShaderEffect, whose uniforms are set by name (`get_uniform_location` returns the name).
 */
export function glslEffectBase() {
    const shell = Shell;
    if (shell.GLSLEffect) {
        class Native extends shell.GLSLEffect {
            vfunc_build_pipeline() {
                this.buildPipeline();
            }
            buildPipeline() { }
        }
        return GObject.registerClass(Native);
    }
    class Fallback extends Clutter.ShaderEffect {
        get_uniform_location(name) {
            return name;
        }
        add_glsl_snippet(hook, declarations, code, replace) {
            const snippet = Cogl.Snippet.new(hook, declarations, null);
            if (replace)
                snippet.set_replace(code);
            else
                snippet.set_post(code);
            this._snippet = snippet;
        }
        vfunc_get_static_snippet() {
            this._snippet = null;
            this.buildPipeline();
            return this._snippet;
        }
        buildPipeline() { }
    }
    return GObject.registerClass(Fallback);
}
/** The snippet hook for a fragment shader, whichever name the shell version gives it. */
export function fragmentHook() {
    return (Shell.SnippetHook?.FRAGMENT ??
        Cogl.SnippetHook.FRAGMENT);
}
/** Whether the shell runs on Wayland (GNOME 50 dropped X11 and the check). */
export function isWayland() {
    return (Meta.is_wayland_compositor?.() ?? true);
}
/**
 * Keeps a window that covers a whole display from going straight to the screen (X11's unredirection), past what is drawn over
 * it, as the dock and the island are over a full-screen app. Counted: keep the calls paired. GNOME 48 moved it.
 */
export function inhibitScanout(inhibit) {
    if (SHELL_MAJOR >= 48) {
        const compositor = global.compositor;
        if (inhibit)
            compositor.disable_unredirect();
        else
            compositor.enable_unredirect();
        return;
    }
    const meta = Meta;
    if (inhibit)
        meta.disable_unredirect_for_display(global.display);
    else
        meta.enable_unredirect_for_display(global.display);
}
/**
 * `n` CSS pixels in stage pixels, for a size or place set from code: St scales only what CSS sizes, and GNOME 46 to 49 lay out a
 * 200% screen in its own pixels.
 */
export function px(n) {
    return n * St.ThemeContext.get_for_stage(global.stage).scale_factor;
}
