import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  Check,
  FolderOpen,
  FolderPlus,
  Github,
  Image as ImageIcon,
  Info,
  Loader2,
  Play,
  Plus,
} from "lucide-react";
import type { IAppearanceState, IWallpaperGroup, IWallpaperItem } from "@/shared/api-client";
import { pickFolderNative, ubacCall } from "@/shared/api-client";
import { MacButton, MacPopover, MacSheet } from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE } from "@/shared/tokens";
import { extractFriendlyError } from "./appearanceUtils";

export interface WallpaperGallerySheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAppearanceUpdated: (state: IAppearanceState) => void;
}

export function WallpaperGallerySheet({
  open,
  onOpenChange,
  onAppearanceUpdated,
}: WallpaperGallerySheetProps) {
  const reducedMotion = useAppStore((s) => s.reducedMotion);
  const pushToast = useAppStore((s) => s.pushToast);

  const [groups, setGroups] = useState<IWallpaperGroup[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedFolderName, setSelectedFolderName] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Add folder (native picker with browser-mode inline fallback)
  const [showFolderInput, setShowFolderInput] = useState(false);
  const [folderPathInput, setFolderPathInput] = useState("");
  const [addingFolder, setAddingFolder] = useState(false);

  // Add from GitHub URL
  const [showGithubInput, setShowGithubInput] = useState(false);
  const [githubUrl, setGithubUrl] = useState("");
  const [fetchingGithub, setFetchingGithub] = useState(false);
  const [fetchStatus, setFetchStatus] = useState("");

  const [inlineError, setInlineError] = useState<string | null>(null);

  const loadGroups = useCallback(async () => {
    setLoading(true);
    setInlineError(null);
    try {
      const res = await ubacCall<{ groups: IWallpaperGroup[] }>("wallpapers.listGroups");
      setGroups(res.groups ?? []);
    } catch (err) {
      setInlineError(extractFriendlyError(err, "Could not load wallpaper folders."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      setSelectedFolderName(null);
      setShowFolderInput(false);
      setShowGithubInput(false);
      setInlineError(null);
      void loadGroups();
    }
  }, [loadGroups, open]);

  const selectedGroup =
    selectedFolderName !== null
      ? groups.find((g) => g.folderName === selectedFolderName) ?? null
      : null;

  const handleApplyWallpaper = useCallback(
    async (item: IWallpaperItem) => {
      setBusyId(item.id);
      setInlineError(null);
      try {
        const res = await ubacCall<{
          state: IAppearanceState;
          groups: IWallpaperGroup[];
        }>("wallpapers.applyWallpaper", { id: item.id });
        setGroups(res.groups);
        onAppearanceUpdated(res.state);
        pushToast(`Wallpaper set to ${item.title}`, "success");
      } catch (err) {
        setInlineError(extractFriendlyError(err, "Could not apply that wallpaper."));
      } finally {
        setBusyId(null);
      }
    },
    [onAppearanceUpdated, pushToast],
  );

  const handlePlaySlideshow = useCallback(
    async (group: IWallpaperGroup) => {
      setBusyId(`slideshow:${group.folderName}`);
      setInlineError(null);
      try {
        const res = await ubacCall<{
          state: IAppearanceState;
          groups: IWallpaperGroup[];
        }>("wallpapers.applySlideshow", {
          folderName: group.folderName,
          intervalSeconds: 300,
        });
        setGroups(res.groups);
        onAppearanceUpdated(res.state);
        pushToast(`Playing slideshow from ${group.folderName}`, "success");
      } catch (err) {
        setInlineError(extractFriendlyError(err, "Could not start the slideshow."));
      } finally {
        setBusyId(null);
      }
    },
    [onAppearanceUpdated, pushToast],
  );

  const submitLocalFolderPath = useCallback(
    async (pathStr: string) => {
      const trimmed = pathStr.trim();
      if (!trimmed) return;
      setAddingFolder(true);
      setInlineError(null);
      try {
        const res = await ubacCall<{
          folderName: string;
          groups: IWallpaperGroup[];
        }>("wallpapers.addLocalGroup", { path: trimmed });
        setGroups(res.groups);
        setFolderPathInput("");
        setShowFolderInput(false);
        pushToast(`Added folder "${res.folderName}"`, "success");
      } catch (err) {
        setInlineError(extractFriendlyError(err, "Could not add that wallpaper folder."));
      } finally {
        setAddingFolder(false);
      }
    },
    [pushToast],
  );

  const handleAddFolderClick = useCallback(async () => {
    setInlineError(null);
    try {
      const picked = await pickFolderNative("Choose Wallpaper Folder");
      if (picked) {
        await submitLocalFolderPath(picked);
        return;
      }
    } catch {
      // Fallback cleanly to inline path input when running outside Tauri
    }
    setShowGithubInput(false);
    setShowFolderInput((prev) => !prev);
  }, [submitLocalFolderPath]);

  const handleAddGithubSubmit = useCallback(
    async (ev: React.FormEvent) => {
      ev.preventDefault();
      const trimmed = githubUrl.trim();
      if (!trimmed) return;
      setFetchingGithub(true);
      setFetchStatus("Connecting to GitHub...");
      setInlineError(null);
      try {
        const res = await ubacCall<{
          addedFolders: string[];
          groups: IWallpaperGroup[];
        }>("wallpapers.fetchRepoGroups", { url: trimmed }, (prog) => {
          if (prog.message) setFetchStatus(prog.message);
        });
        setGroups(res.groups);
        setGithubUrl("");
        setShowGithubInput(false);
        setFetchStatus("");
        const count = res.addedFolders?.length ?? 0;
        pushToast(
          count > 0 ? `Added ${count} wallpaper folder${count === 1 ? "" : "s"}` : "Wallpapers updated",
          "success",
        );
      } catch (err) {
        setInlineError(extractFriendlyError(err, "Could not fetch wallpapers from that GitHub URL."));
        setFetchStatus("");
      } finally {
        setFetchingGithub(false);
      }
    },
    [githubUrl, pushToast],
  );

  const sheetTitle = selectedGroup ? selectedGroup.folderName : "Wallpapers";
  const sheetDescription = selectedGroup
    ? `${selectedGroup.itemCount} wallpaper${selectedGroup.itemCount === 1 ? "" : "s"} in this folder`
    : "Browse wallpaper folders or add your own collection.";

  return (
    <MacSheet
      open={open}
      onOpenChange={onOpenChange}
      title={sheetTitle}
      description={sheetDescription}
      widthClass="max-w-[780px]"
    >
      <div className="flex flex-col gap-4">
        {/* Toolbar row */}
        <div
          className="flex flex-wrap items-center justify-between gap-2.5 border-b pb-3"
          style={{ borderColor: "var(--macos-separator)" }}
        >
          {selectedGroup ? (
            <div className="flex items-center gap-2">
              <MacButton
                variant="secondary"
                size="sm"
                onClick={() => setSelectedFolderName(null)}
                className="gap-1.5"
              >
                <ArrowLeft size={14} strokeWidth={1.8} />
                <span>Folders</span>
              </MacButton>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <MacButton
                variant="secondary"
                size="sm"
                onClick={() => void handleAddFolderClick()}
                className="gap-1.5"
              >
                <FolderPlus size={14} strokeWidth={1.8} />
                <span>Add Folder…</span>
              </MacButton>
              <MacButton
                variant="secondary"
                size="sm"
                onClick={() => {
                  setShowFolderInput(false);
                  setShowGithubInput((prev) => !prev);
                }}
                className="gap-1.5"
              >
                <Github size={14} strokeWidth={1.8} />
                <span>Add from GitHub…</span>
              </MacButton>
            </div>
          )}

          {selectedGroup && (
            <div className="flex items-center gap-2">
              {selectedGroup.hasCredits && (
                <MacPopover
                  trigger={
                    <MacButton variant="secondary" size="sm" className="gap-1.5">
                      <Info size={14} strokeWidth={1.8} />
                      <span>Credits</span>
                    </MacButton>
                  }
                >
                  <div className="max-w-[320px] space-y-2 p-1 text-[12px]">
                    <p className="font-semibold" style={{ color: "var(--macos-label)" }}>
                      {selectedGroup.folderName} Credits
                    </p>
                    <p
                      className="whitespace-pre-wrap leading-[1.45]"
                      style={{ color: "var(--macos-secondary-label)" }}
                    >
                      {selectedGroup.creditsText}
                    </p>
                    {selectedGroup.sourceUrl && (
                      <p
                        className="break-all text-[11px]"
                        style={{ color: "var(--macos-tertiary-label)" }}
                      >
                        Source: {selectedGroup.sourceUrl}
                      </p>
                    )}
                  </div>
                </MacPopover>
              )}

              <MacButton
                variant={selectedGroup.isSlideshowActive ? "primary" : "secondary"}
                size="sm"
                disabled={busyId === `slideshow:${selectedGroup.folderName}` || selectedGroup.items.length === 0}
                onClick={() => void handlePlaySlideshow(selectedGroup)}
                className="gap-1.5"
              >
                {busyId === `slideshow:${selectedGroup.folderName}` ? (
                  <Loader2 size={13} strokeWidth={1.9} className="animate-spin" />
                ) : (
                  <Play size={13} strokeWidth={1.9} />
                )}
                <span>
                  {selectedGroup.isSlideshowActive ? "Slideshow Active" : "Play Slideshow"}
                </span>
              </MacButton>
            </div>
          )}
        </div>

        {/* Inline add-folder fallback input (for browser mode) */}
        <AnimatePresence initial={false}>
          {!selectedGroup && showFolderInput && (
            <motion.form
              key="folder-form"
              initial={reducedMotion ? false : { opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16, ease: MACOS_EASE }}
              onSubmit={(ev) => {
                ev.preventDefault();
                void submitLocalFolderPath(folderPathInput);
              }}
              className="flex flex-wrap items-center gap-2 rounded-[9px] p-2.5"
              style={{
                backgroundColor: "var(--macos-control-bg)",
                border: "1px solid var(--macos-separator)",
              }}
            >
              <FolderOpen size={15} strokeWidth={1.75} style={{ color: "var(--macos-secondary-label)" }} />
              <input
                type="text"
                value={folderPathInput}
                onChange={(ev) => setFolderPathInput(ev.target.value)}
                placeholder="/home/you/Pictures/Wallpapers"
                className="min-w-[240px] flex-1 bg-transparent text-[13px] outline-none placeholder:opacity-55"
                style={{ color: "var(--macos-label)" }}
                autoFocus
              />
              <MacButton
                type="submit"
                variant="primary"
                size="sm"
                disabled={addingFolder || !folderPathInput.trim()}
                className="gap-1.5"
              >
                {addingFolder ? <Loader2 size={13} className="animate-spin" /> : <Plus size={13} />}
                <span>Add</span>
              </MacButton>
            </motion.form>
          )}

          {!selectedGroup && showGithubInput && (
            <motion.form
              key="github-form"
              initial={reducedMotion ? false : { opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16, ease: MACOS_EASE }}
              onSubmit={(ev) => void handleAddGithubSubmit(ev)}
              className="flex flex-col gap-2 rounded-[9px] p-2.5"
              style={{
                backgroundColor: "var(--macos-control-bg)",
                border: "1px solid var(--macos-separator)",
              }}
            >
              <div className="flex flex-wrap items-center gap-2">
                <Github size={15} strokeWidth={1.75} style={{ color: "var(--macos-secondary-label)" }} />
                <input
                  type="url"
                  value={githubUrl}
                  onChange={(ev) => setGithubUrl(ev.target.value)}
                  placeholder="https://github.com/owner/wallpapers"
                  className="min-w-[240px] flex-1 bg-transparent text-[13px] outline-none placeholder:opacity-55"
                  style={{ color: "var(--macos-label)" }}
                  autoFocus
                />
                <MacButton
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={fetchingGithub || !githubUrl.trim()}
                  className="gap-1.5"
                >
                  {fetchingGithub ? <Loader2 size={13} className="animate-spin" /> : <Plus size={13} />}
                  <span>Fetch</span>
                </MacButton>
              </div>
              {fetchStatus && (
                <p className="pl-6 text-[11.5px]" style={{ color: "var(--macos-secondary-label)" }}>
                  {fetchStatus}
                </p>
              )}
            </motion.form>
          )}
        </AnimatePresence>

        {/* Inline error feedback */}
        {inlineError && (
          <div
            className="rounded-[8px] px-3 py-2 text-[12.5px]"
            style={{
              backgroundColor: "rgba(255, 59, 48, 0.10)",
              border: "1px solid rgba(255, 59, 48, 0.28)",
              color: "var(--macos-label)",
            }}
          >
            {inlineError}
          </div>
        )}

        {/* Scrollable two-level content */}
        <div className="min-h-[260px] flex-1 pr-1">
          {loading ? (
            <div className="flex h-[260px] flex-col items-center justify-center gap-2.5">
              <Loader2
                size={22}
                strokeWidth={1.8}
                className="animate-spin"
                style={{ color: "var(--macos-accent)" }}
              />
              <p className="text-[12.5px]" style={{ color: "var(--macos-secondary-label)" }}>
                Loading wallpaper folders…
              </p>
            </div>
          ) : !selectedGroup ? (
            groups.length === 0 ? (
              <div className="flex h-[260px] flex-col items-center justify-center gap-2 text-center">
                <ImageIcon size={28} strokeWidth={1.5} style={{ color: "var(--macos-tertiary-label)" }} />
                <p className="text-[13.5px] font-medium" style={{ color: "var(--macos-label)" }}>
                  No wallpaper folders yet
                </p>
                <p className="max-w-[340px] text-[12.5px]" style={{ color: "var(--macos-secondary-label)" }}>
                  Add a local folder or paste a GitHub repository link to build your gallery.
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-4 pb-2 sm:grid-cols-3">
                {groups.map((grp) => (
                  <button
                    key={grp.folderName}
                    type="button"
                    onClick={() => setSelectedFolderName(grp.folderName)}
                    className="group flex flex-col overflow-hidden rounded-[10px] text-left transition-transform hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2"
                    style={{
                      backgroundColor: "var(--macos-card-bg)",
                      border: grp.isSlideshowActive
                        ? "1.5px solid var(--macos-accent)"
                        : "1px solid var(--macos-separator)",
                      boxShadow: "0 4px 14px rgba(0, 0, 0, 0.06)",
                    }}
                  >
                    <div className="relative aspect-[16/10] w-full overflow-hidden bg-black/10">
                      {grp.coverUrl ? (
                        <img
                          src={grp.coverUrl}
                          alt={grp.folderName}
                          loading="lazy"
                          className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                        />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center">
                          <ImageIcon size={22} style={{ color: "var(--macos-tertiary-label)" }} />
                        </div>
                      )}
                      {grp.isSlideshowActive && (
                        <span
                          className="absolute right-2 top-2 rounded-full px-2 py-0.5 text-[10.5px] font-semibold text-white"
                          style={{
                            backgroundColor: "var(--macos-accent)",
                            boxShadow: "0 2px 6px rgba(0,0,0,0.28)",
                          }}
                        >
                          Slideshow
                        </span>
                      )}
                    </div>
                    <div className="flex items-center justify-between gap-2 px-3 py-2.5">
                      <span
                        className="truncate text-[13px] font-semibold"
                        style={{ color: "var(--macos-label)" }}
                      >
                        {grp.folderName}
                      </span>
                      <span
                        className="shrink-0 text-[11.5px] tabular-nums"
                        style={{ color: "var(--macos-secondary-label)" }}
                      >
                        {grp.itemCount}
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            )
          ) : (
            <div className="grid grid-cols-2 gap-4 pb-2 sm:grid-cols-3">
              {selectedGroup.items.map((item) => {
                const isBusy = busyId === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleApplyWallpaper(item)}
                    className="group flex flex-col overflow-hidden rounded-[10px] text-left transition-all focus-visible:outline-none focus-visible:ring-2 disabled:opacity-70"
                    style={{
                      backgroundColor: "var(--macos-card-bg)",
                      boxShadow: item.active
                        ? "0 0 0 2px var(--macos-card-bg), 0 0 0 4px var(--macos-accent), 0 8px 20px rgba(0,0,0,0.14)"
                        : "0 0 0 1px var(--macos-separator), 0 4px 12px rgba(0,0,0,0.06)",
                    }}
                  >
                    <div className="relative aspect-[16/10] w-full overflow-hidden bg-black/10">
                      {item.thumbUrl ? (
                        <img
                          src={item.thumbUrl}
                          alt={item.title}
                          loading="lazy"
                          className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                        />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center">
                          <ImageIcon size={22} style={{ color: "var(--macos-tertiary-label)" }} />
                        </div>
                      )}

                      {item.active && (
                        <span
                          className="absolute right-2 top-2 flex h-[22px] w-[22px] items-center justify-center rounded-full text-white"
                          style={{
                            backgroundColor: "var(--macos-accent)",
                            boxShadow: "0 2px 8px rgba(0,0,0,0.32)",
                          }}
                        >
                          <Check size={13} strokeWidth={2.7} />
                        </span>
                      )}

                      {isBusy && (
                        <span className="absolute inset-0 flex items-center justify-center bg-black/35">
                          <Loader2 size={18} className="animate-spin text-white" />
                        </span>
                      )}

                      {!item.active && !isBusy && (
                        <span
                          className="pointer-events-none absolute inset-x-0 bottom-0 flex items-center justify-center py-1.5 text-[11px] font-semibold text-white opacity-0 transition-opacity duration-150 group-hover:opacity-100"
                          style={{
                            background:
                              "linear-gradient(to top, rgba(0,0,0,0.62), rgba(0,0,0,0))",
                          }}
                        >
                          Use Wallpaper
                        </span>
                      )}
                    </div>
                    <div className="flex items-center justify-between gap-2 px-3 py-2">
                      <span
                        className="truncate text-[12.5px] font-medium"
                        style={{ color: "var(--macos-label)" }}
                      >
                        {item.title}
                      </span>
                      {item.isPaired && (
                        <span
                          className="shrink-0 text-[10.5px]"
                          style={{ color: "var(--macos-tertiary-label)" }}
                        >
                          Light/Dark
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Footer */}
        <div
          className="flex items-center justify-end border-t pt-3"
          style={{ borderColor: "var(--macos-separator)" }}
        >
          <MacButton variant="primary" size="sm" onClick={() => onOpenChange(false)}>
            Done
          </MacButton>
        </div>
      </div>
    </MacSheet>
  );
}
