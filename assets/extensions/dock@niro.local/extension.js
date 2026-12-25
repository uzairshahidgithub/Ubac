import { Extension } from "resource:///org/gnome/shell/extensions/extension.js";
import { DockManager } from "./lib/dockManager.js";
export default class DockExtension extends Extension {
    _dockManager = null;
    enable() {
        this._dockManager = new DockManager();
        this._dockManager.enable(this.getSettings());
    }
    /** Called by the island: how far down it reaches, in pixels. */
    leaveRoom(tall) {
        this._dockManager?.leaveRoom(tall);
    }
    disable() {
        if (this._dockManager) {
            this._dockManager.disable();
            this._dockManager = null;
        }
    }
}
