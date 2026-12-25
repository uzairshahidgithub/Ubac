import Shell from "gi://Shell";
import { SignalManager } from "./signalManager.js";
export class Intellihide {
    _signals;
    _status = false;
    _onStatusChanged = null;
    _dockRect = null;
    /** The dock has its edge to itself (Auto-hide off): maximized windows stop short of it, so only a full-screen one covers it.
     * Their size is not asked: it follows the reserved room a moment later, with no signal to look again. */
    ownRoom = false;
    constructor() {
        this._signals = new SignalManager();
    }
    start(callback) {
        this._onStatusChanged = callback;
        this._signals.connect(global.display, "restacked", () => this._checkOverlap());
        this._signals.connect(global.display, "window-created", () => this._checkOverlap());
        // Maximizing, full screen, minimizing and the like change what covers the dock without restacking anything.
        const wm = global.window_manager;
        for (const signal of [
            "size-changed",
            "minimize",
            "unminimize",
            "map",
            "destroy",
            "switch-workspace",
        ])
            this._signals.connect(wm, signal, () => this._checkOverlap());
        this._signals.connect(global.display, "in-fullscreen-changed", () => this._checkOverlap());
        const tracker = Shell.WindowTracker.get_default();
        this._signals.connect(tracker, "notify::focus-app", () => this._checkOverlap());
        this._checkOverlap();
    }
    /** Whether a maximized or full-screen window covers the dock now. */
    isOverlapping() {
        return this._status;
    }
    setDockRect(x, y, width, height) {
        this._dockRect = { x, y, width, height };
        this._checkOverlap();
    }
    stop() {
        this._signals.disconnectAll();
        this._onStatusChanged = null;
    }
    _checkOverlap() {
        if (!this._dockRect || !this._onStatusChanged)
            return;
        const dockX1 = this._dockRect.x;
        const dockY1 = this._dockRect.y;
        const dockX2 = this._dockRect.x + this._dockRect.width;
        const dockY2 = this._dockRect.y + this._dockRect.height;
        let overlaps = false;
        const windowActors = global.get_window_actors();
        for (const wa of windowActors) {
            const metaWin = wa.get_meta_window();
            if (!metaWin)
                continue;
            if (!metaWin.showing_on_its_workspace())
                continue;
            const workspace = metaWin.get_workspace();
            if (!workspace)
                continue;
            if (workspace !== global.workspace_manager.get_active_workspace())
                continue;
            if (!metaWin.fullscreen && (this.ownRoom || !metaWin.maximized_vertically))
                continue;
            const rect = metaWin.get_frame_rect();
            const winX1 = rect.x;
            const winY1 = rect.y;
            const winX2 = rect.x + rect.width;
            const winY2 = rect.y + rect.height;
            if (winX1 < dockX2 && winX2 > dockX1 && winY1 < dockY2 && winY2 > dockY1) {
                overlaps = true;
                break;
            }
        }
        if (this._status !== overlaps) {
            this._status = overlaps;
            this._onStatusChanged(this._status);
        }
    }
}
