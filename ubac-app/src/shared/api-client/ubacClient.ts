import type { ILaunchConfig, IProgressEvent } from "./types";

declare global {
  interface Window {
    __TAURI_INTERNALS__?: unknown;
    __UBAC_RPC_URL__?: string;
    __UBAC_LOGOUT_HOOK__?: (delayMs: number) => void;
  }
}

export class UbacRpcError extends Error {
  code: string;
  details?: string;

  constructor(code: string, message: string, details?: string) {
    super(message);
    this.code = code;
    this.details = details;
  }
}

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && Boolean(window.__TAURI_INTERNALS__);
}

function getHttpRpcEndpoint(): string {
  if (typeof window !== "undefined" && window.__UBAC_RPC_URL__) {
    return window.__UBAC_RPC_URL__;
  }
  const envUrl = import.meta.env.VITE_UBAC_RPC_URL as string | undefined;
  if (envUrl) return envUrl;
  const qp = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("rpc") : null;
  if (qp) return qp;
  return "http://127.0.0.1:47821/rpc";
}

let reqCounter = 0;

export async function ubacCall<TResult = unknown>(
  method: string,
  params: Record<string, unknown> = {},
  onProgress?: (ev: IProgressEvent) => void,
): Promise<TResult> {
  const id = `ubac-${++reqCounter}-${Date.now()}`;

  if (isTauriRuntime()) {
    const { invoke } = await import("@tauri-apps/api/core");
    const { listen } = await import("@tauri-apps/api/event");
    let unlisten: (() => void) | null = null;
    if (onProgress) {
      unlisten = await listen<IProgressEvent>("ubac://progress", (event) => {
        if (event.payload && event.payload.id === id) {
          onProgress(event.payload);
        }
      });
    }
    try {
      const res = await invoke<TResult>("ubac_rpc", { id, method, params });
      return res;
    } catch (err: unknown) {
      if (err && typeof err === "object" && "code" in err && "message" in err) {
        const e = err as { code: string; message: string; details?: string };
        throw new UbacRpcError(e.code, e.message, e.details);
      }
      throw new UbacRpcError("UBAC-IPC", err instanceof Error ? err.message : String(err));
    } finally {
      if (unlisten) unlisten();
    }
  }

  const endpoint = getHttpRpcEndpoint();
  const response = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, method, params }),
  });
  const payload = await response.json();
  if (onProgress && Array.isArray(payload.progress)) {
    for (const ev of payload.progress) {
      onProgress({ id, fraction: Number(ev.fraction ?? 0), message: String(ev.message ?? "") });
    }
  }
  if (!payload.ok) {
    const err = payload.error || { code: "UBAC-RPC", message: "Unknown error" };
    throw new UbacRpcError(err.code, err.message, err.details);
  }
  return payload.result as TResult;
}

export async function getLaunchConfig(): Promise<ILaunchConfig> {
  if (typeof window !== "undefined") {
    const viewParam = new URLSearchParams(window.location.search).get("view");
    if (
      viewParam === "wizard" ||
      viewParam === "get_started" ||
      viewParam === "dashboard" ||
      viewParam === "storybook"
    ) {
      return { view: viewParam, args: [] };
    }
  }
  if (isTauriRuntime()) {
    try {
      const { invoke } = await import("@tauri-apps/api/core");
      return await invoke<ILaunchConfig>("get_launch_config");
    } catch {
      return { view: "auto", args: [] };
    }
  }
  return { view: "auto", args: [] };
}

export async function setWindowMode(mode: "popup" | "dashboard"): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("set_window_mode", { mode });
  } catch {
    // Graceful noop if running headless
  }
}

export async function notifyDesktop(title: string, body: string): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("send_notification", { title, body });
  } catch {
    // Non-fatal
  }
}

export async function pickFontFilesNative(): Promise<string[] | null> {
  if (!isTauriRuntime()) return null;
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<string[] | null>("pick_font_files");
}

export async function pickFolderNative(title = "Choose Folder"): Promise<string | null> {
  if (!isTauriRuntime()) return null;
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<string | null>("pick_folder", { title });
}

export async function pickBackupArchiveNative(): Promise<string | null> {
  if (!isTauriRuntime()) return null;
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<string | null>("pick_backup_archive");
}

export async function saveBackupArchiveNative(defaultName: string): Promise<string | null> {
  if (!isTauriRuntime()) return null;
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<string | null>("save_backup_archive", { defaultName });
}

export async function requestAppLogout(delayMs = 350): Promise<{ triggered: boolean; method: string }> {
  if (typeof window !== "undefined" && typeof window.__UBAC_LOGOUT_HOOK__ === "function") {
    window.__UBAC_LOGOUT_HOOK__(delayMs);
    return { triggered: true, method: "window-hook" };
  }
  return ubacCall<{ triggered: boolean; method: string }>("session.logout", { delayMs });
}

export async function windowAction(action: "close" | "minimize" | "toggleMaximize" | "toggleFullscreen"): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    const { getCurrentWindow } = await import("@tauri-apps/api/window");
    const win = getCurrentWindow();
    if (action === "close") await win.close();
    else if (action === "minimize") await win.minimize();
    else if (action === "toggleMaximize") await win.toggleMaximize();
    else if (action === "toggleFullscreen") {
      const full = await win.isFullscreen();
      await win.setFullscreen(!full);
    }
  } catch {
    // Graceful noop outside Tauri
  }
}

export async function startWindowDrag(): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    const { getCurrentWindow } = await import("@tauri-apps/api/window");
    await getCurrentWindow().startDragging();
  } catch {
    // Graceful noop
  }
}

export async function openExternalUrl(url: string): Promise<boolean> {
  const trimmed = url.trim();
  if (!trimmed.startsWith("https://") && !trimmed.startsWith("http://") && !trimmed.startsWith("mailto:")) {
    return false;
  }
  if (isTauriRuntime()) {
    try {
      const { invoke } = await import("@tauri-apps/api/core");
      await invoke("open_external_url", { url: trimmed });
      return true;
    } catch {
      return false;
    }
  }
  try {
    await ubacCall("system.openUrl", { url: trimmed });
  } catch {
    // Fallback to browser open in standalone/Playwright dev mode
  }
  window.open(trimmed, "_blank", "noopener,noreferrer");
  return true;
}
