# Ubac 1.0 - Design Language

## Aesthetic Direction
**Cupertino Native Desktop (macOS System Settings + Liquid Glass Highlights).**
Every window, sidebar, sheet, popover, toggle, segmented control, and menu follows Apple's spatial and material grammar: translucent vibrancy on navigation surfaces, crisp 1px inner specular borders, layered multi-stop shadows, generous 4pt spacing rhythm, rounded concentric geometry, and spring-physics motion with zero linear snapping.

## Color & Material Strategy
- **Light Mode**: Soft cool-neutral window canvas (`#F5F5F7`), translucent frosted sidebar (`rgba(246, 246, 248, 0.72)` with `backdrop-filter: blur(28px) saturate(180%)`), elevated white grouped lists (`#FFFFFF`), hairline separators (`rgba(0, 0, 0, 0.08)`), deep ink label (`#1D1D1F`).
- **Dark Mode**: Deep charcoal window canvas (`#1E1E1E`), translucent dark sidebar (`rgba(38, 38, 40, 0.72)` with `backdrop-filter: blur(28px) saturate(180%)`), elevated grouped lists (`rgba(255, 255, 255, 0.055)`), hairline separators (`rgba(255, 255, 255, 0.10)`), crisp light ink (`rgba(255, 255, 255, 0.92)`).
- **Dynamic System Accent**: Synchronized live with GNOME `org.gnome.desktop.interface accent-color` (Blue, Purple, Pink, Red, Orange, Yellow, Green, Teal, Slate/Graphite, Brown). Selection highlights, switches, primary buttons, and focus rings derive cleanly from the active accent token.

## Typography
- Primary UI stack: `"Ubac Sans", "SF Pro Display", "SF Pro Text", -apple-system, BlinkMacSystemFont, "Inter", "Ubuntu Sans", sans-serif`.
- Monospace stack (code, paths, technical data): `"Ubac Mono", "SF Mono", "JetBrainsMono Nerd Font", monospace`.
- Reading/Serif stack: `"Ubac Serif", "New York", "Source Serif 4", serif`.
- Tight optical tracking on display/section headings (`-0.028em` to `-0.015em`).
- `font-variant-numeric: tabular-nums` on percentages, font sizes, counts, timestamps, and progress meters.
- Dynamic per-item `@font-face` previews strictly inside Font & Emoji menus and the Typography Live Preview Stage.

## Spatial Rhythm & Geometry
- 4pt base grid (`4 / 8 / 12 / 16 / 20 / 24 / 32px`).
- Frameless window radius: `12px` with 1px inner specular highlight and stacked ambient + key drop shadows.
- Popovers & titlebar-anchored sheets: `10px` radius with subtle border + depth blur.
- Standard controls (buttons, inputs, segmented control tracks): `7px` radius; nested active pills: `5px` concentric radius.
- Small chips, color rings, and window chrome: `4px` micro-radius or pill (`9999px`).

## Craft Guardrails
- No uppercase kicker/eyebrow labels above headings; headings carry their own hierarchy.
- No gradient text, no hard zero-blur offset shadows, no colored side-stripe borders above `1px`.
- No emoji characters used as UI navigation or button icons (use `lucide-react` 1.75px stroke icons everywhere; render emojis strictly inside real Emoji pack previews and specimens).
- Browser defaults are themed: thin translucent overlay scrollbars, accent `::selection`, `2px` accent `:focus-visible` outlines, and explicit disabled/loading/error/empty states.
- Full `prefers-reduced-motion` and GNOME `enable-animations` parity.
