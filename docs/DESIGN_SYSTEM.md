# Ubac 1.0 Design System Specification

Authoritative token source: [`ubac-app/src/shared/tokens/macos-tokens.json`](../ubac-app/src/shared/tokens/macos-tokens.json)
Interactive live reference: Launch Ubac with `--storybook`, open `?view=storybook`, or press `Ctrl+Shift+D` inside the app.

## 1. Semantic Color Tokens (Light / Dark / Vibrant)

| Token | Light | Dark | Purpose |
| :--- | :--- | :--- | :--- |
| `label` | `#1D1D1F` | `rgba(255, 255, 255, 0.92)` | Primary ink, titles, active controls |
| `secondaryLabel` | `rgba(29, 29, 31, 0.68)` | `rgba(235, 235, 245, 0.66)` | Descriptions, subtitles, helper text |
| `tertiaryLabel` | `rgba(29, 29, 31, 0.44)` | `rgba(235, 235, 245, 0.40)` | Placeholders, disabled text, captions |
| `separator` | `rgba(0, 0, 0, 0.08)` | `rgba(255, 255, 255, 0.10)` | Hairlines, row dividers, panel seams |
| `windowBackground` | `#F5F5F7` | `#1E1E1E` | Primary content area background |
| `sidebarBackground` | `rgba(246, 246, 248, 0.76)` | `rgba(38, 38, 40, 0.76)` | Vibrant frosted navigation rail |
| `controlBackground` | `rgba(255, 255, 255, 0.88)` | `rgba(255, 255, 255, 0.09)` | Buttons, inputs, segmented tracks |
| `elevatedCardBackground` | `#FFFFFF` | `rgba(255, 255, 255, 0.055)` | Grouped settings sections, popovers |
| `systemBlue` | `#007AFF` | `#0A84FF` | Default accent, active toggles, links |
| `systemRed` | `#FF3B30` | `#FF453A` | Destructive actions, close traffic light |
| `systemGreen` | `#34C759` | `#30D158` | Success states, zoom traffic light |
| `systemOrange` | `#FF9500` | `#FF9F0A` | Pending draft/warning states |
| `systemYellow` | `#FFCC00` | `#FFD60A` | Caution, minimize traffic light |
| `systemPurple` | `#AF52DE` | `#BF5AF2` | Purple accent palette |
| `systemPink` | `#FF2D55` | `#FF375F` | Pink accent palette |
| `systemTeal` | `#30B0C7` | `#40CBE0` | Teal accent palette |
| `systemIndigo` | `#5856D6` | `#5E5CE6` | Indigo accent palette |
| `systemGray` | `#8E8E93` | `#8E8E93` | Neutral system chrome |

Note: `secondaryLabel` opacity is tuned to pass WCAG 2.2 AA (`>= 4.5:1`) on both `#FFFFFF` and `#1E1E1E`.

## 2. Motion Physics Tokens

All interactive surfaces use spring physics or macOS deceleration curves; linear motion is reserved strictly for continuous ambient progress/spark sweeps.

| Token | Definition | Usage |
| :--- | :--- | :--- |
| `spring.snappy` | `{ stiffness: 380, damping: 30, mass: 0.8 }` | Segmented pill slides, toggle knobs, traffic-light hover |
| `spring.gentle` | `{ stiffness: 180, damping: 22, mass: 1 }` | Titlebar sheets, sidebar collapse, card expansion |
| `spring.pop` | `{ stiffness: 420, damping: 24, mass: 0.7 }` | `1.0` badge entrance, blue check tick completion |
| `ease.macOS` | `[0.32, 0.72, 0, 1]` | View cross-fades, popovers, disclosure height |
| `duration.press` | `100ms` | Button active press (`scale: 0.98`) |
| `duration.fast` | `120ms` | Hover tints, tooltip reveal |
| `duration.base` | `180ms` | Segmented indicator, focus ring transitions |
| `duration.medium` | `240ms` | Popover spring-in, tab content switch |
| `duration.slow` | `320ms` | Sheet drop, hero state morph, dashboard entrance |

## 3. Elevation, Radius & Vibrancy

- **Window Shadow (Dark)**: `0 24px 64px rgba(0,0,0,0.52), 0 8px 20px rgba(0,0,0,0.34), inset 0 1px 0 rgba(255,255,255,0.12)`
- **Window Shadow (Light)**: `0 20px 56px rgba(0,0,0,0.18), 0 4px 14px rgba(0,0,0,0.10), inset 0 1px 0 rgba(255,255,255,0.85)`
- **Popover Shadow**: `0 12px 36px rgba(0,0,0,0.22), 0 2px 8px rgba(0,0,0,0.12)`
- **Vibrancy Filter**: `backdrop-filter: blur(28px) saturate(180%)`
- **Radii**: Window `12px`, Sheet/Popover `10px`, Control `7px`, Inner Segment `5px`, Micro `4px`, Pill `9999px`

## 4. Component Inventory

| Component | Path | Notes |
| :--- | :--- | :--- |
| `TrafficLights` | `shared/components/TrafficLights.tsx` | 12px circles, group-hover SVG glyphs, macOS order |
| `MacWindowShell` | `shared/components/MacWindowShell.tsx` | Frameless drag region, collapsible sidebar, shortcuts |
| `MacButton` | `shared/components/MacButton.tsx` | `primary`, `secondary`, `ghost`, `destructive`, `glass` |
| `SegmentedControl` | `shared/components/SegmentedControl.tsx` | Framer `layoutId` spring sliding pill |
| `MacSwitch` | `shared/components/MacSwitch.tsx` | Radix Switch with spring overshoot knob |
| `MacSlider` | `shared/components/MacSlider.tsx` | Radix Slider with macOS thumb & fill track |
| `SearchField` | `shared/components/SearchField.tsx` | Inset rounded search box with clear button |
| `MacPopover` | `shared/components/MacPopover.tsx` | Radix Popover, origin-aware spring blur panel |
| `MacSheet` | `shared/components/MacSheet.tsx` | Titlebar-anchored sheet with `Esc` close |
| `DisclosureGroup` | `shared/components/DisclosureGroup.tsx` | Animated chevron + smooth height reveal |
| `BlueTickItem` | `shared/components/BlueTickItem.tsx` | Spring circle checkmark for Setup & Hero cards |
| `FluidSparkBar` | `shared/components/FluidSparkBar.tsx` | Continuous glowing sweep footer progress bar |
| `HeatwaveCanvas` | `shared/components/HeatwaveCanvas.tsx` | WebGL2 interactive shader with static reduced-motion fallback |
| `StarBorderButton` | `shared/components/StarBorderButton.tsx` | Animated perimeter star-glow button (`Continue`) |
| `FontPreviewMenu` | `shared/components/FontPreviewMenu.tsx` | Virtualized Radix Popover rendering each row in its live `@font-face` |
| `EmojiPreviewMenu` | `shared/components/EmojiPreviewMenu.tsx` | Virtualized Radix Popover rendering authentic emoji strips per pack |
| `GroupedList` / `SettingsRow` | `shared/components/GroupedList.tsx` | Apple System Settings hairline card list |
| `ToastHost` | `shared/components/ToastHost.tsx` | Non-blocking frosted notification pills |
