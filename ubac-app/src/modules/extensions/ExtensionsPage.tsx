import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  ChevronDown,
  Download,
  ExternalLink,
  Loader2,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import {
  ubacCall,
  type IExtensionSchemaKey,
  type IUbacExtension,
} from "@/shared/api-client";
import {
  MacButton,
  MacSlider,
  MacSwitch,
  SearchField,
} from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";

const CATEGORIES = [
  "All",
  "Dock & Launcher",
  "Menu Bar & Glass",
  "Motion & Effects",
  "Clipboard & Emoji",
  "Appearance",
] as const;

type FilterCategory = (typeof CATEGORIES)[number];

function matchesCategory(ext: IUbacExtension, filter: FilterCategory): boolean {
  if (filter === "All") return true;
  if (ext.category === filter) return true;
  if (filter === "Menu Bar & Glass" && ext.category === "Blur & Glass") return true;
  return false;
}

function parseRangeBounds(rng: unknown): [number, number] | null {
  if (!Array.isArray(rng) || rng.length !== 2) return null;
  const min = Number(rng[0]);
  const max = Number(rng[1]);
  if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return null;
  return [min, max];
}

function parseEnumValues(rng: unknown): string[] | null {
  if (!Array.isArray(rng) || rng.length === 0) return null;
  if (rng.every((x) => typeof x === "string")) return rng as string[];
  return null;
}

function isRippleEffectKey(ext: IUbacExtension, key: IExtensionSchemaKey): boolean {
  return (
    ext.availableRippleEffects.length > 0 &&
    key.value_type === "s" &&
    (key.name.toLowerCase().includes("effect") ||
      key.name.toLowerCase().includes("preset") ||
      key.name.toLowerCase().includes("ripple"))
  );
}

interface SchemaKeyRowProps {
  ext: IUbacExtension;
  schemaKey: IExtensionSchemaKey;
  busy: boolean;
  onSetValue: (value: unknown) => Promise<void>;
}

function SchemaKeyRow({ ext, schemaKey, busy, onSetValue }: SchemaKeyRowProps) {
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const [localText, setLocalText] = useState<string>(() =>
    Array.isArray(schemaKey.current_value)
      ? schemaKey.current_value.join(", ")
      : String(schemaKey.current_value ?? ""),
  );
  const [localNum, setLocalNum] = useState<number>(() =>
    typeof schemaKey.current_value === "number" ? schemaKey.current_value : 0,
  );
  const latestNumRef = useRef<number>(localNum);

  useEffect(() => {
    setLocalText(
      Array.isArray(schemaKey.current_value)
        ? schemaKey.current_value.join(", ")
        : String(schemaKey.current_value ?? ""),
    );
    if (typeof schemaKey.current_value === "number") {
      setLocalNum(schemaKey.current_value);
      latestNumRef.current = schemaKey.current_value;
    }
  }, [schemaKey.current_value]);

  const primaryText = resolvedDark ? "text-white/[0.9]" : "text-[#1D1D1F]";
  const mutedText = resolvedDark ? "text-[#EBEBF5]/60" : "text-[#1D1D1F]/60";
  const inputClass = cn(
    "h-7 rounded-[6px] border px-2 text-[12px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
    resolvedDark
      ? "bg-[#323234] border-white/[0.14] text-white/[0.92]"
      : "bg-white border-black/[0.12] text-[#1D1D1F]",
  );

  const enumOptions =
    schemaKey.range_kind === "enum" ? parseEnumValues(schemaKey.range_values) : null;
  const rippleOptions = isRippleEffectKey(ext, schemaKey)
    ? ext.availableRippleEffects
    : null;
  const bounds =
    schemaKey.range_kind === "range" ? parseRangeBounds(schemaKey.range_values) : null;

  const isInt = schemaKey.value_type === "i";
  const isDouble = schemaKey.value_type === "d";
  const isBool = schemaKey.value_type === "b";
  const isStrArray = schemaKey.value_type === "as";

  const step = isDouble ? 0.05 : 1;

  return (
    <div
      className={cn(
        "py-2.5 px-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5",
        busy && "opacity-70",
      )}
    >
      <div className="min-w-0 flex-1 space-y-0.5">
        <p className={cn("text-[12px] font-medium leading-snug", primaryText)}>
          {schemaKey.summary}
        </p>
        {schemaKey.description && schemaKey.description !== schemaKey.summary && (
          <p className={cn("text-[11px] leading-snug line-clamp-2", mutedText)}>
            {schemaKey.description}
          </p>
        )}
      </div>

      <div className="flex items-center gap-2 shrink-0">
        {isBool && (
          <MacSwitch
            checked={Boolean(schemaKey.current_value)}
            disabled={busy}
            onCheckedChange={(checked) => void onSetValue(checked)}
            ariaLabel={schemaKey.summary}
          />
        )}

        {(isInt || isDouble) && (
          <div className="flex items-center gap-2">
            {bounds && (
              <div
                className="w-[120px]"
                onPointerUp={() => {
                  const next = isInt
                    ? Math.round(latestNumRef.current)
                    : Number(latestNumRef.current.toFixed(2));
                  if (next !== schemaKey.current_value) void onSetValue(next);
                }}
                onKeyUp={() => {
                  const next = isInt
                    ? Math.round(latestNumRef.current)
                    : Number(latestNumRef.current.toFixed(2));
                  if (next !== schemaKey.current_value) void onSetValue(next);
                }}
              >
                <MacSlider
                  min={bounds[0]}
                  max={bounds[1]}
                  step={step}
                  value={localNum}
                  disabled={busy}
                  onChange={(val) => {
                    const next = isInt ? Math.round(val) : Number(val.toFixed(2));
                    latestNumRef.current = next;
                    setLocalNum(next);
                  }}
                  ariaLabel={schemaKey.summary}
                />
              </div>
            )}
            <input
              type="number"
              value={localNum}
              min={bounds?.[0]}
              max={bounds?.[1]}
              step={step}
              disabled={busy}
              aria-label={schemaKey.summary}
              onChange={(e) => {
                const parsed = Number(e.target.value);
                if (Number.isFinite(parsed)) {
                  latestNumRef.current = parsed;
                  setLocalNum(parsed);
                }
              }}
              onBlur={() => {
                const next = isInt ? Math.round(localNum) : Number(localNum.toFixed(2));
                if (next !== schemaKey.current_value) {
                  void onSetValue(next);
                }
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  const next = isInt ? Math.round(localNum) : Number(localNum.toFixed(2));
                  void onSetValue(next);
                }
              }}
              className={cn(inputClass, "w-[74px] text-right tabular-nums")}
            />
          </div>
        )}

        {schemaKey.value_type === "s" && (enumOptions || rippleOptions) && (
          <select
            value={String(schemaKey.current_value ?? "")}
            disabled={busy}
            aria-label={schemaKey.summary}
            onChange={(e) => void onSetValue(e.target.value)}
            className={cn(inputClass, "max-w-[200px]")}
          >
            {Array.from(
              new Set([
                String(schemaKey.current_value ?? ""),
                ...(enumOptions ?? []),
                ...(rippleOptions ?? []),
              ]),
            )
              .filter(Boolean)
              .map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
          </select>
        )}

        {schemaKey.value_type === "s" && !enumOptions && !rippleOptions && (
          <div className="flex items-center gap-1.5">
            <input
              type="text"
              value={localText}
              disabled={busy}
              aria-label={schemaKey.summary}
              onChange={(e) => setLocalText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  void onSetValue(localText);
                }
              }}
              className={cn(inputClass, "w-[170px]")}
            />
            {localText !== String(schemaKey.current_value ?? "") && (
              <MacButton
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() => void onSetValue(localText)}
              >
                Save
              </MacButton>
            )}
          </div>
        )}

        {isStrArray && (
          <div className="flex items-center gap-1.5">
            <input
              type="text"
              value={localText}
              disabled={busy}
              placeholder="comma-separated"
              aria-label={schemaKey.summary}
              onChange={(e) => setLocalText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  const arr = localText
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean);
                  void onSetValue(arr);
                }
              }}
              className={cn(inputClass, "w-[180px]")}
            />
            {localText !==
              (Array.isArray(schemaKey.current_value)
                ? schemaKey.current_value.join(", ")
                : "") && (
              <MacButton
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() => {
                  const arr = localText
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean);
                  void onSetValue(arr);
                }}
              >
                Save
              </MacButton>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function ExtensionsPage() {
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const reducedMotion = useAppStore((s) => s.reducedMotion);
  const pushToast = useAppStore((s) => s.pushToast);

  const [extensions, setExtensions] = useState<IUbacExtension[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [category, setCategory] = useState<FilterCategory>("All");
  const [search, setSearch] = useState("");
  const [expandedUuid, setExpandedUuid] = useState<string | null>(null);
  const [busyUuid, setBusyUuid] = useState<string | null>(null);
  const [busyKeyId, setBusyKeyId] = useState<string | null>(null);
  const [enablingAll, setEnablingAll] = useState(false);

  const loadExtensions = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await ubacCall<{ extensions: IUbacExtension[] }>("extensions.list");
      setExtensions(res.extensions);
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Could not load desktop features.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadExtensions();
  }, [loadExtensions]);

  const missingOrDisabledCount = useMemo(
    () =>
      extensions.filter(
        (ext) =>
          ext.uuid !== "ubuntu-dock@ubuntu.com" &&
          (!ext.installed || !ext.enabled),
      ).length,
    [extensions],
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return extensions.filter((ext) => {
      if (!matchesCategory(ext, category)) return false;
      if (!q) return true;
      return (
        ext.displayName.toLowerCase().includes(q) ||
        ext.role.toLowerCase().includes(q) ||
        ext.category.toLowerCase().includes(q)
      );
    });
  }, [extensions, category, search]);

  const handleEnableAll = useCallback(async () => {
    setEnablingAll(true);
    try {
      const hasMissing = extensions.some(
        (ext) => ext.uuid !== "ubuntu-dock@ubuntu.com" && !ext.installed,
      );
      let latest = extensions;
      if (hasMissing) {
        const res = await ubacCall<{
          installedCount: number;
          messages: string[];
          extensions: IUbacExtension[];
        }>("extensions.installAll");
        latest = res.extensions;
        setExtensions(latest);
      }
      for (const ext of latest) {
        if (ext.uuid === "ubuntu-dock@ubuntu.com") continue;
        if (ext.installed && !ext.enabled) {
          const toggleRes = await ubacCall<{
            ok: boolean;
            extensions: IUbacExtension[];
          }>("extensions.setEnabled", { uuid: ext.uuid, enabled: true });
          latest = toggleRes.extensions;
          setExtensions(latest);
        }
      }
      pushToast("Enabled all macOS desktop features", "success");
    } catch (err) {
      pushToast(
        err instanceof Error ? err.message : "Could not enable all features.",
        "error",
      );
    } finally {
      setEnablingAll(false);
    }
  }, [extensions, pushToast]);

  const handleInstallOne = useCallback(
    async (ext: IUbacExtension) => {
      setBusyUuid(ext.uuid);
      try {
        const res = await ubacCall<{
          ok: boolean;
          message: string;
          extensions: IUbacExtension[];
        }>("extensions.installOne", { uuid: ext.uuid });
        setExtensions(res.extensions);
        pushToast(
          res.ok ? `Installed ${ext.displayName}` : res.message || "Install finished",
          res.ok ? "success" : "warning",
        );
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : `Could not install ${ext.displayName}.`,
          "error",
        );
      } finally {
        setBusyUuid(null);
      }
    },
    [pushToast],
  );

  const handleToggleEnabled = useCallback(
    async (ext: IUbacExtension, enabled: boolean) => {
      setBusyUuid(ext.uuid);
      try {
        const res = await ubacCall<{
          ok: boolean;
          extensions: IUbacExtension[];
        }>("extensions.setEnabled", { uuid: ext.uuid, enabled });
        setExtensions(res.extensions);
        pushToast(
          `${enabled ? "Enabled" : "Paused"} ${ext.displayName}`,
          "info",
        );
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : `Could not update ${ext.displayName}.`,
          "error",
        );
      } finally {
        setBusyUuid(null);
      }
    },
    [pushToast],
  );

  const handleOpenNativePrefs = useCallback(
    async (ext: IUbacExtension) => {
      try {
        const res = await ubacCall<{ ok: boolean; message: string }>(
          "extensions.openNativePrefs",
          { uuid: ext.uuid },
        );
        if (!res.ok) {
          pushToast(res.message || "No native preferences window available.", "warning");
        }
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : "Could not open preferences.",
          "error",
        );
      }
    },
    [pushToast],
  );

  const handleSetKey = useCallback(
    async (ext: IUbacExtension, schemaKey: IExtensionSchemaKey, value: unknown) => {
      const id = `${ext.uuid}:${schemaKey.name}`;
      setBusyKeyId(id);
      try {
        const res = await ubacCall<{
          matched: boolean;
          actual: unknown;
          warning: string;
          extensions: IUbacExtension[];
        }>("extensions.setKey", {
          uuid: ext.uuid,
          schemaId: schemaKey.schema_id,
          keyName: schemaKey.name,
          value,
        });
        setExtensions(res.extensions);
        if (res.warning) {
          pushToast(res.warning, "warning");
        }
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : `Could not save ${schemaKey.summary}.`,
          "error",
        );
      } finally {
        setBusyKeyId(null);
      }
    },
    [pushToast],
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
        <p className={cn("text-[13px]", mutedText)}>Checking desktop features…</p>
      </div>
    );
  }

  if (loadError) {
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
          <span>Unable to load Desktop Features</span>
        </div>
        <p className="text-[12px]">{loadError}</p>
        <MacButton size="sm" variant="secondary" onClick={() => void loadExtensions()}>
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
            Desktop Features
          </h1>
          <p className={cn("text-[13px] max-w-[60ch]", mutedText)}>
            Turn on the dock, frosted top bar, smooth animations, clipboard history, and quick emoji picker in one place.
          </p>
        </div>

        {missingOrDisabledCount > 0 && (
          <MacButton
            variant="primary"
            disabled={enablingAll}
            onClick={() => void handleEnableAll()}
          >
            {enablingAll ? (
              <span className="inline-flex items-center gap-1.5">
                <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                Enabling Features…
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5" strokeWidth={1.75} />
                Enable All macOS Features
              </span>
            )}
          </MacButton>
        )}
      </header>

      {/* Filters & Search */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-2.5">
        <div
          className="flex flex-wrap items-center gap-1"
          role="tablist"
          aria-label="Desktop feature categories"
        >
          {CATEGORIES.map((cat) => {
            const active = category === cat;
            return (
              <button
                key={cat}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setCategory(cat)}
                className={cn(
                  "px-2.5 py-1 rounded-full text-[11.5px] font-medium whitespace-nowrap border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-macos-accent",
                  active
                    ? "bg-macos-accent text-macos-accent-fg border-transparent"
                    : resolvedDark
                      ? "bg-white/[0.04] border-white/10 text-[#EBEBF5]/78 hover:bg-white/[0.08]"
                      : "bg-white border-black/[0.09] text-[#1D1D1F]/78 hover:bg-black/[0.04]",
                )}
              >
                {cat}
              </button>
            );
          })}
        </div>

        <div className="w-full lg:max-w-[220px] shrink-0">
          <SearchField
            value={search}
            onChange={setSearch}
            placeholder="Filter features…"
          />
        </div>
      </div>

      {/* Feature List */}
      {filtered.length === 0 ? (
        <div className={cn("rounded-[12px] border p-10 text-center space-y-2", cardSurface)}>
          <p className={cn("text-[14px] font-semibold", primaryText)}>
            No desktop features match your filter
          </p>
          <p className={cn("text-[12px]", mutedText)}>
            Clear your search or switch back to All categories to view every feature.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {filtered.map((ext) => {
            const isExpanded = expandedUuid === ext.uuid;
            const isBusy = busyUuid === ext.uuid;
            const hasKeys = ext.installed && ext.keys.length > 0;
            const displayCategory =
              ext.category === "Blur & Glass" ? "Menu Bar & Glass" : ext.category;

            return (
              <div
                key={ext.uuid}
                className={cn("rounded-[10px] border overflow-hidden transition-colors", cardSurface)}
              >
                <div className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className={cn("text-[14px] font-semibold", primaryText)}>
                        {ext.displayName}
                      </h3>
                      <span
                        className={cn(
                          "text-[10px] font-medium px-2 py-0.5 rounded-full border",
                          resolvedDark
                            ? "bg-white/[0.05] border-white/10 text-[#EBEBF5]/70"
                            : "bg-black/[0.035] border-black/[0.08] text-[#1D1D1F]/68",
                        )}
                      >
                        {displayCategory}
                      </span>
                      {!ext.installed && (
                        <span
                          className={cn(
                            "text-[10px] font-medium px-2 py-0.5 rounded-full border",
                            resolvedDark
                              ? "bg-[#FF9F0A]/15 border-[#FF9F0A]/30 text-[#FFC057]"
                              : "bg-[#FF9500]/12 border-[#FF9500]/28 text-[#9E5900]",
                          )}
                        >
                          Not Installed
                        </span>
                      )}
                    </div>
                    <p className={cn("text-[12px] leading-[1.45] max-w-[68ch]", mutedText)}>
                      {ext.role}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0 flex-wrap justify-end">
                    {ext.installed && ext.hasPrefs && (
                      <MacButton
                        size="sm"
                        variant="ghost"
                        title="Open native extension settings"
                        onClick={() => void handleOpenNativePrefs(ext)}
                      >
                        <span className="inline-flex items-center gap-1">
                          <ExternalLink className="w-3.5 h-3.5" strokeWidth={1.75} />
                          <span className="hidden sm:inline">Preferences</span>
                        </span>
                      </MacButton>
                    )}

                    {hasKeys && (
                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        onClick={() =>
                          setExpandedUuid((prev) => (prev === ext.uuid ? null : ext.uuid))
                        }
                        className={cn(
                          "h-8 px-2.5 rounded-[7px] border text-[12px] font-medium inline-flex items-center gap-1.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                          resolvedDark
                            ? "bg-white/[0.06] border-white/[0.12] text-white/88 hover:bg-white/[0.10]"
                            : "bg-[#F5F5F7] border-black/[0.09] text-[#1D1D1F] hover:bg-black/[0.06]",
                        )}
                      >
                        <SlidersHorizontal className="w-3.5 h-3.5" strokeWidth={1.75} />
                        <span className="tabular-nums">Options ({ext.keys.length})</span>
                        <ChevronDown
                          className={cn(
                            "w-3.5 h-3.5 transition-transform duration-200",
                            isExpanded && "rotate-180",
                          )}
                          strokeWidth={1.75}
                        />
                      </button>
                    )}

                    {ext.installed ? (
                      <MacSwitch
                        checked={ext.enabled}
                        disabled={isBusy}
                        onCheckedChange={(checked) => void handleToggleEnabled(ext, checked)}
                        ariaLabel={`Toggle ${ext.displayName}`}
                      />
                    ) : (
                      <MacButton
                        size="sm"
                        variant="primary"
                        disabled={isBusy}
                        onClick={() => void handleInstallOne(ext)}
                      >
                        {isBusy ? (
                          <span className="inline-flex items-center gap-1.5">
                            <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                            Installing…
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5">
                            <Download className="w-3.5 h-3.5" strokeWidth={1.75} />
                            Install
                          </span>
                        )}
                      </MacButton>
                    )}
                  </div>
                </div>

                <AnimatePresence initial={false}>
                  {isExpanded && hasKeys && (
                    <motion.div
                      initial={reducedMotion ? false : { height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={reducedMotion ? undefined : { height: 0, opacity: 0 }}
                      transition={{ duration: 0.22, ease: MACOS_EASE }}
                      className={cn("overflow-hidden border-t", dividerClass)}
                    >
                      <div
                        className={cn(
                          "divide-y",
                          resolvedDark
                            ? "bg-black/20 divide-white/[0.06]"
                            : "bg-[#F5F5F7]/65 divide-black/[0.06]",
                        )}
                      >
                        {ext.keys.map((key) => (
                          <SchemaKeyRow
                            key={key.name}
                            ext={ext}
                            schemaKey={key}
                            busy={busyKeyId === `${ext.uuid}:${key.name}`}
                            onSetValue={(val) => handleSetKey(ext, key, val)}
                          />
                        ))}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
