import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  AlertTriangle,
  ArchiveRestore,
  ChevronDown,
  Clock3,
  Download,
  Loader2,
  Pin,
  PinOff,
  Plus,
  Trash2,
  Upload,
} from "lucide-react";
import {
  pickBackupArchiveNative,
  saveBackupArchiveNative,
  ubacCall,
  UbacRpcError,
  type IBackupsState,
  type IRestorePoint,
} from "@/shared/api-client";
import { MacButton, MacSheet } from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";

function formatTriggerLabel(trigger: string): string {
  switch (trigger.toLowerCase()) {
    case "manual":
      return "Manual";
    case "wizard":
      return "First Setup";
    case "fonts":
      return "Fonts";
    case "import":
      return "Imported";
    case "auto":
      return "Automatic";
    default:
      return trigger.charAt(0).toUpperCase() + trigger.slice(1);
  }
}

function formatSnapshotTimestamp(iso: string): string {
  if (!iso) return "Unknown time";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function isMissingDirectoryError(err: unknown): { missing: boolean; detail: string } {
  if (err instanceof UbacRpcError) {
    if (err.code === "UBAC-E403" || /no longer exist|missing director/i.test(err.message)) {
      return { missing: true, detail: err.details || err.message };
    }
  }
  if (err instanceof Error && /UBAC-E403|no longer exist|missing director/i.test(err.message)) {
    return { missing: true, detail: err.message };
  }
  return { missing: false, detail: "" };
}

export function BackupsPage() {
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const reducedMotion = useAppStore((s) => s.reducedMotion);
  const setAppearance = useAppStore((s) => s.setAppearance);
  const pushToast = useAppStore((s) => s.pushToast);

  const [state, setState] = useState<IBackupsState | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [createSheetOpen, setCreateSheetOpen] = useState(false);
  const [newDescription, setNewDescription] = useState("");
  const [creating, setCreating] = useState(false);
  const [importing, setImporting] = useState(false);

  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [pinningId, setPinningId] = useState<string | null>(null);
  const [exportingId, setExportingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const [restoreTarget, setRestoreTarget] = useState<IRestorePoint | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [missingDirWarning, setMissingDirWarning] = useState<string | null>(null);

  const loadBackups = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await ubacCall<IBackupsState>("backups.list");
      setState(res);
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Could not load backups.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBackups();
  }, [loadBackups]);

  const handleCreateBackup = useCallback(async () => {
    setCreating(true);
    try {
      const description = newDescription.trim() || "Manual snapshot";
      const res = await ubacCall<{ point: IRestorePoint; backups: IBackupsState }>(
        "backups.create",
        { description },
      );
      setState(res.backups);
      setNewDescription("");
      setCreateSheetOpen(false);
      pushToast(`Created backup: ${res.point.description}`, "success");
    } catch (err) {
      pushToast(
        err instanceof Error ? err.message : "Could not create backup.",
        "error",
      );
    } finally {
      setCreating(false);
    }
  }, [newDescription, pushToast]);

  const handleImport = useCallback(async () => {
    setImporting(true);
    try {
      const archivePath = await pickBackupArchiveNative();
      if (!archivePath) return;
      const res = await ubacCall<{ point: IRestorePoint; backups: IBackupsState }>(
        "backups.importArchive",
        { archivePath },
      );
      setState(res.backups);
      pushToast(`Imported backup "${res.point.description}"`, "success");
    } catch (err) {
      pushToast(
        err instanceof Error ? err.message : "Could not import backup archive.",
        "error",
      );
    } finally {
      setImporting(false);
    }
  }, [pushToast]);

  const handleExport = useCallback(
    async (point: IRestorePoint) => {
      setExportingId(point.id);
      try {
        const safeName = `ubac-backup-${point.id.slice(0, 12)}.tar.zst`;
        const outputPath = await saveBackupArchiveNative(safeName);
        if (!outputPath) return;
        const res = await ubacCall<{ path: string }>("backups.exportArchive", {
          id: point.id,
          outputPath,
        });
        pushToast(`Exported archive to ${res.path}`, "success");
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : "Could not export backup archive.",
          "error",
        );
      } finally {
        setExportingId(null);
      }
    },
    [pushToast],
  );

  const handleTogglePin = useCallback(
    async (point: IRestorePoint) => {
      setPinningId(point.id);
      try {
        const nextPinned = !point.pinned;
        const res = await ubacCall<{ backups: IBackupsState }>("backups.setPinned", {
          id: point.id,
          pinned: nextPinned,
        });
        setState(res.backups);
        pushToast(
          nextPinned ? "Snapshot pinned and protected from cleanup" : "Snapshot unpinned",
          "info",
        );
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : "Could not update pin state.",
          "error",
        );
      } finally {
        setPinningId(null);
      }
    },
    [pushToast],
  );

  const handleDelete = useCallback(
    async (point: IRestorePoint) => {
      setDeletingId(point.id);
      try {
        const res = await ubacCall<{ backups: IBackupsState }>("backups.delete", {
          id: point.id,
        });
        setState(res.backups);
        pushToast("Backup deleted", "info");
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : "Could not delete backup.",
          "error",
        );
      } finally {
        setDeletingId(null);
      }
    },
    [pushToast],
  );

  const handleConfirmRestore = useCallback(
    async (keysOnly: boolean) => {
      if (!restoreTarget) return;
      setRestoring(true);
      try {
        const res = await ubacCall<{
          restoredId: string;
          backups: IBackupsState;
          appearance?: Parameters<typeof setAppearance>[0];
        }>("backups.restore", {
          id: restoreTarget.id,
          keysOnly,
        });
        setState(res.backups);
        if (res.appearance) setAppearance(res.appearance);
        setRestoreTarget(null);
        setMissingDirWarning(null);
        pushToast(
          keysOnly ? "Restored desktop settings cleanly" : "Backup restored cleanly",
          "success",
        );
      } catch (err) {
        const check = isMissingDirectoryError(err);
        if (check.missing && !keysOnly) {
          setMissingDirWarning(check.detail);
          return;
        }
        pushToast(
          err instanceof Error ? err.message : "Could not restore backup.",
          "error",
        );
      } finally {
        setRestoring(false);
      }
    },
    [restoreTarget, pushToast, setAppearance],
  );

  const primaryText = resolvedDark ? "text-white/[0.92]" : "text-[#1D1D1F]";
  const mutedText = resolvedDark ? "text-[#EBEBF5]/64" : "text-[#1D1D1F]/64";
  const cardSurface = resolvedDark
    ? "bg-white/[0.05] border-white/10"
    : "bg-white border-black/[0.08] shadow-[0_1px_4px_rgba(0,0,0,0.04)]";
  const dividerClass = resolvedDark ? "border-white/[0.08]" : "border-black/[0.07]";

  if (loading) {
    return (
      <div className="py-20 flex flex-col items-center justify-center gap-3">
        <Loader2 className={cn("w-5 h-5 animate-spin", mutedText)} strokeWidth={2} />
        <p className={cn("text-[13px]", mutedText)}>Loading restore points…</p>
      </div>
    );
  }

  if (loadError || !state) {
    return (
      <div
        className={cn(
          "rounded-[12px] border p-6 space-y-3",
          resolvedDark
            ? "bg-[#FF453A]/10 border-[#FF453A]/25 text-[#FF9B95]"
            : "bg-[#FF3B30]/8 border-[#FF3B30]/20 text-[#9B1C14]",
        )}
      >
        <div className="flex items-center gap-2 font-semibold text-[14px]">
          <AlertCircle className="w-4 h-4" strokeWidth={2} />
          <span>Unable to load Backups</span>
        </div>
        <p className="text-[12px]">{loadError}</p>
        <MacButton size="sm" variant="secondary" onClick={() => void loadBackups()}>
          Try Again
        </MacButton>
      </div>
    );
  }

  return (
    <div className="space-y-5 pb-10">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className={cn("text-[22px] font-bold tracking-[-0.02em] leading-tight", primaryText)}>
            Backups
          </h1>
          <p className={cn("text-[13px] max-w-[60ch] tabular-nums", mutedText)}>
            {state.keepOnlyLatest
              ? "Keeping only the latest unpinned snapshot plus any pinned backups."
              : `Automatically keeping up to ${state.maxRetention} unpinned snapshots. Pinned backups never expire.`}
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <MacButton
            size="sm"
            variant="secondary"
            disabled={importing}
            onClick={() => void handleImport()}
          >
            <span className="inline-flex items-center gap-1.5">
              {importing ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
              ) : (
                <Upload className="w-3.5 h-3.5" strokeWidth={1.75} />
              )}
              Import…
            </span>
          </MacButton>
          <MacButton
            size="sm"
            variant="primary"
            onClick={() => setCreateSheetOpen(true)}
          >
            <span className="inline-flex items-center gap-1.5">
              <Plus className="w-3.5 h-3.5" strokeWidth={2} />
              Create Backup
            </span>
          </MacButton>
        </div>
      </header>

      {/* Time-Machine-Style Snapshot Timeline */}
      {state.points.length === 0 ? (
        <div className={cn("rounded-[12px] border p-12 text-center space-y-3", cardSurface)}>
          <div
            className={cn(
              "w-11 h-11 rounded-full mx-auto flex items-center justify-center border",
              resolvedDark
                ? "bg-white/[0.06] border-white/10 text-[#EBEBF5]/70"
                : "bg-[#F5F5F7] border-black/[0.08] text-[#1D1D1F]/65",
            )}
          >
            <Clock3 className="w-5 h-5" strokeWidth={1.75} />
          </div>
          <div className="space-y-1">
            <p className={cn("text-[14px] font-semibold", primaryText)}>
              No backups yet
            </p>
            <p className={cn("text-[12px] max-w-[44ch] mx-auto", mutedText)}>
              Create a snapshot before experimenting with fonts, icons, or desktop features so you can roll back anytime.
            </p>
          </div>
          <MacButton size="sm" variant="primary" onClick={() => setCreateSheetOpen(true)}>
            Create First Backup
          </MacButton>
        </div>
      ) : (
        <div className="relative pl-5 space-y-3">
          {/* Vertical timeline rail */}
          <div
            aria-hidden="true"
            className={cn(
              "absolute left-[7px] top-4 bottom-4 w-px",
              resolvedDark ? "bg-white/[0.12]" : "bg-black/[0.10]",
            )}
          />

          {state.points.map((point, idx) => {
            const isExpanded = expandedId === point.id;
            const changeCount = point.changed_keys_summary.length;

            return (
              <div key={point.id} className="relative">
                {/* Timeline node dot */}
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute -left-5 top-5 w-[15px] h-[15px] rounded-full border-2 flex items-center justify-center",
                    point.pinned
                      ? "bg-[#FF9F0A] border-[#FF9F0A]/35"
                      : idx === 0
                        ? "bg-[var(--ubac-accent,#007AFF)] border-[var(--ubac-accent,#007AFF)]/30"
                        : resolvedDark
                          ? "bg-[#2C2C2E] border-white/25"
                          : "bg-white border-black/25",
                  )}
                />

                <div className={cn("rounded-[10px] border overflow-hidden transition-colors", cardSurface)}>
                  <div className="p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={cn(
                            "text-[10px] font-medium px-2 py-0.5 rounded-full border",
                            resolvedDark
                              ? "bg-white/[0.06] border-white/12 text-[#EBEBF5]/80"
                              : "bg-black/[0.04] border-black/[0.08] text-[#1D1D1F]/75",
                          )}
                        >
                          {formatTriggerLabel(point.trigger)}
                        </span>
                        {point.pinned && (
                          <span
                            className={cn(
                              "inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full border",
                              resolvedDark
                                ? "bg-[#FF9F0A]/15 border-[#FF9F0A]/30 text-[#FFC057]"
                                : "bg-[#FF9500]/12 border-[#FF9500]/28 text-[#9E5900]",
                            )}
                          >
                            <Pin className="w-2.5 h-2.5" strokeWidth={2} />
                            Pinned
                          </span>
                        )}
                        <span className={cn("text-[12px] tabular-nums", mutedText)}>
                          {formatSnapshotTimestamp(point.created_at)}
                        </span>
                      </div>

                      <h3 className={cn("text-[14px] font-semibold truncate", primaryText)}>
                        {point.description || "Desktop snapshot"}
                      </h3>

                      <div className={cn("flex flex-wrap items-center gap-2 text-[12px] tabular-nums", mutedText)}>
                        <span>
                          {changeCount === 0
                            ? "Full settings snapshot"
                            : `${changeCount} recorded change${changeCount === 1 ? "" : "s"}`}
                        </span>
                        {point.directories.length > 0 && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span>
                              {point.directories.length} saved asset folder{point.directories.length === 1 ? "" : "s"}
                            </span>
                          </>
                        )}
                        {changeCount > 0 && (
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedId((prev) => (prev === point.id ? null : point.id))
                            }
                            className={cn(
                              "inline-flex items-center gap-0.5 font-medium hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-macos-accent rounded-[4px]",
                              resolvedDark ? "text-[#64B5FF]" : "text-[#0055B8]",
                            )}
                          >
                            <span>{isExpanded ? "Hide details" : "Details"}</span>
                            <ChevronDown
                              className={cn(
                                "w-3 h-3 transition-transform",
                                isExpanded && "rotate-180",
                              )}
                              strokeWidth={2}
                            />
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 flex-wrap shrink-0 justify-end">
                      <MacButton
                        size="sm"
                        variant="ghost"
                        disabled={pinningId === point.id}
                        title={point.pinned ? "Unpin snapshot" : "Pin snapshot so it is never deleted automatically"}
                        onClick={() => void handleTogglePin(point)}
                      >
                        <span className="inline-flex items-center gap-1">
                          {point.pinned ? (
                            <PinOff className="w-3.5 h-3.5" strokeWidth={1.75} />
                          ) : (
                            <Pin className="w-3.5 h-3.5" strokeWidth={1.75} />
                          )}
                          {point.pinned ? "Unpin" : "Pin"}
                        </span>
                      </MacButton>

                      <MacButton
                        size="sm"
                        variant="ghost"
                        disabled={exportingId === point.id}
                        onClick={() => void handleExport(point)}
                      >
                        <span className="inline-flex items-center gap-1">
                          {exportingId === point.id ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                          ) : (
                            <Download className="w-3.5 h-3.5" strokeWidth={1.75} />
                          )}
                          Export…
                        </span>
                      </MacButton>

                      {!point.pinned && (
                        <MacButton
                          size="sm"
                          variant="ghost"
                          disabled={deletingId === point.id}
                          onClick={() => void handleDelete(point)}
                        >
                          <span className={cn("inline-flex items-center gap-1", resolvedDark ? "text-[#FF7B73]" : "text-[#C9231A]")}>
                            {deletingId === point.id ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                            ) : (
                              <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                            )}
                            Delete
                          </span>
                        </MacButton>
                      )}

                      <MacButton
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setMissingDirWarning(null);
                          setRestoreTarget(point);
                        }}
                      >
                        <span className="inline-flex items-center gap-1.5">
                          <ArchiveRestore className="w-3.5 h-3.5" strokeWidth={1.75} />
                          Restore
                        </span>
                      </MacButton>
                    </div>
                  </div>

                  <AnimatePresence initial={false}>
                    {isExpanded && changeCount > 0 && (
                      <motion.div
                        initial={reducedMotion ? false : { height: 0, opacity: 0 }}
                        animate={{ height: "auto", opacity: 1 }}
                        exit={reducedMotion ? undefined : { height: 0, opacity: 0 }}
                        transition={{ duration: 0.2, ease: MACOS_EASE }}
                        className={cn(
                          "overflow-hidden border-t px-4 py-3",
                          dividerClass,
                          resolvedDark ? "bg-black/20" : "bg-[#F5F5F7]/70",
                        )}
                      >
                        <ul className={cn("space-y-1 text-[12px]", mutedText)}>
                          {point.changed_keys_summary.map((item, i) => (
                            <li key={`${point.id}-${i}`} className="truncate">
                              {item}
                            </li>
                          ))}
                        </ul>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Create Backup Sheet */}
      <MacSheet
        open={createSheetOpen}
        onOpenChange={setCreateSheetOpen}
        title="Create Backup"
      >
        <div className="space-y-4">
          <p className={cn("text-[13px] leading-[1.45]", mutedText)}>
            Save a snapshot of your current theme, icons, wallpaper, fonts, and desktop feature settings.
          </p>
          <div className="space-y-1.5">
            <label
              htmlFor="backup-label-input"
              className={cn("block text-[12px] font-medium", primaryText)}
            >
              Description (optional)
            </label>
            <input
              id="backup-label-input"
              type="text"
              value={newDescription}
              onChange={(e) => setNewDescription(e.target.value)}
              placeholder="Before trying a new font pack"
              onKeyDown={(e) => {
                if (e.key === "Enter" && !creating) {
                  void handleCreateBackup();
                }
              }}
              className={cn(
                "w-full h-9 rounded-[7px] border px-3 text-[13px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                resolvedDark
                  ? "bg-[#323234] border-white/[0.14] text-white/[0.92] placeholder:text-white/35"
                  : "bg-white border-black/[0.12] text-[#1D1D1F] placeholder:text-black/35",
              )}
            />
          </div>
          <div className="flex items-center justify-end gap-2 pt-1">
            <MacButton
              size="sm"
              variant="secondary"
              disabled={creating}
              onClick={() => setCreateSheetOpen(false)}
            >
              Cancel
            </MacButton>
            <MacButton
              size="sm"
              variant="primary"
              disabled={creating}
              onClick={() => void handleCreateBackup()}
            >
              {creating ? (
                <span className="inline-flex items-center gap-1.5">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                  Saving…
                </span>
              ) : (
                "Create Backup"
              )}
            </MacButton>
          </div>
        </div>
      </MacSheet>

      {/* Restore Confirmation Sheet (with missing-directory fallback) */}
      <MacSheet
        open={Boolean(restoreTarget)}
        onOpenChange={(open) => {
          if (!open && !restoring) {
            setRestoreTarget(null);
            setMissingDirWarning(null);
          }
        }}
        title={missingDirWarning ? "Some Backup Folders Are Missing" : "Restore Backup?"}
      >
        {restoreTarget && (
          <div className="space-y-4">
            {missingDirWarning ? (
              <div
                className={cn(
                  "rounded-[9px] border p-3.5 space-y-1.5",
                  resolvedDark
                    ? "bg-[#FF9F0A]/12 border-[#FF9F0A]/30 text-[#FFD07A]"
                    : "bg-[#FF9500]/10 border-[#FF9500]/28 text-[#8A4F00]",
                )}
              >
                <div className="flex items-center gap-2 text-[13px] font-semibold">
                  <AlertTriangle className="w-4 h-4 shrink-0" strokeWidth={2} />
                  <span>Recorded asset directories no longer exist on disk</span>
                </div>
                <p className="text-[12px] leading-[1.45] break-words">
                  {missingDirWarning}
                </p>
                <p className="text-[12px] opacity-90">
                  You can still safely restore all desktop settings without touching missing folders.
                </p>
              </div>
            ) : (
              <p className={cn("text-[13px] leading-[1.5]", mutedText)}>
                Restore{" "}
                <strong className={primaryText}>
                  {restoreTarget.description || "this snapshot"}
                </strong>{" "}
                from{" "}
                <span className="tabular-nums">
                  {formatSnapshotTimestamp(restoreTarget.created_at)}
                </span>
                ? Your current theme, wallpaper, icon pack, and extension settings will be reverted to match this snapshot.
              </p>
            )}

            <div className="flex items-center justify-end gap-2 flex-wrap pt-1">
              <MacButton
                size="sm"
                variant="secondary"
                disabled={restoring}
                onClick={() => {
                  setRestoreTarget(null);
                  setMissingDirWarning(null);
                }}
              >
                Cancel
              </MacButton>

              {missingDirWarning ? (
                <MacButton
                  size="sm"
                  variant="primary"
                  disabled={restoring}
                  onClick={() => void handleConfirmRestore(true)}
                >
                  {restoring ? (
                    <span className="inline-flex items-center gap-1.5">
                      <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                      Restoring…
                    </span>
                  ) : (
                    "Restore Settings Only"
                  )}
                </MacButton>
              ) : (
                <MacButton
                  size="sm"
                  variant="primary"
                  disabled={restoring}
                  onClick={() => void handleConfirmRestore(false)}
                >
                  {restoring ? (
                    <span className="inline-flex items-center gap-1.5">
                      <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                      Restoring…
                    </span>
                  ) : (
                    "Restore Backup"
                  )}
                </MacButton>
              )}
            </div>
          </div>
        )}
      </MacSheet>
    </div>
  );
}
