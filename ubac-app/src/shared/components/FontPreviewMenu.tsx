import React, { useEffect, useMemo, useRef, useState } from "react";
import * as PopoverPrimitive from "@radix-ui/react-popover";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Check, ChevronDown } from "lucide-react";
import {
  ensureFontFaceLoaded,
  getPreviewFontCssFamily,
  type IInstalledFontFamily,
} from "@/shared/api-client";
import { cn } from "@/shared/utils/cn";
import { SearchField } from "./SearchField";

export interface IFontPreviewMenuProps {
  value: string;
  onSelect: (family: string) => void;
  fonts: IInstalledFontFamily[];
  sampleText?: string;
  allowDefault?: boolean;
  defaultLabel?: string;
  preferredLang?: string;
  placeholder?: string;
  className?: string;
  ariaLabel?: string;
}

interface IFontRowItemProps {
  font: IInstalledFontFamily;
  selected: boolean;
  sampleText: string;
  onSelect: (family: string) => void;
}

const FontRowItem: React.FC<IFontRowItemProps> = ({
  font,
  selected,
  sampleText,
  onSelect,
}) => {
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoaded(false);
    if (!font.fontUrl) {
      setLoaded(true);
      return;
    }
    void ensureFontFaceLoaded(font.family, font.fontUrl).then(() => {
      if (!cancelled) setLoaded(true);
    });
    return () => {
      cancelled = true;
    };
  }, [font.family, font.fontUrl]);

  const previewFamily = getPreviewFontCssFamily(font.family, font.fontUrl);

  return (
    <button
      type="button"
      role="option"
      aria-selected={selected}
      data-font-family={font.family}
      data-preview-loaded={loaded ? "true" : "false"}
      onClick={() => onSelect(font.family)}
      style={{ fontFamily: previewFamily }}
      className={cn(
        "flex h-full w-full items-center justify-between gap-2 rounded-[7px] px-2.5 py-1.5 text-left transition-colors",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-1px] focus-visible:outline-macos-accent",
        selected
          ? "bg-macos-accent-soft text-macos-label"
          : "hover:bg-macos-hover text-macos-label",
      )}
    >
      <div className="min-w-0 flex-1">
        <div
          className="truncate text-[13.5px] leading-tight text-macos-label"
          style={{ fontFamily: previewFamily }}
        >
          {font.family}
        </div>
        <div
          className="mt-0.5 truncate text-[12px] leading-snug text-macos-secondary-label"
          style={{ fontFamily: previewFamily }}
        >
          {sampleText}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-1.5 font-sans">
        {font.source === "ubac-custom" && (
          <span className="rounded-full bg-[var(--macos-inset-bg)] px-1.5 py-0.5 text-[10px] font-medium text-macos-secondary-label">
            Ubac
          </span>
        )}
        <span className="flex h-[16px] w-[16px] items-center justify-center">
          {selected && (
            <Check className="h-[14px] w-[14px] text-macos-accent" strokeWidth={2.2} />
          )}
        </span>
      </div>
    </button>
  );
};

export const FontPreviewMenu: React.FC<IFontPreviewMenuProps> = ({
  value,
  onSelect,
  fonts,
  sampleText = "The quick brown fox jumps 0123",
  allowDefault = false,
  defaultLabel = "Use system default",
  preferredLang,
  placeholder = "Choose a typeface",
  className,
  ariaLabel = "Select font family",
}) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [triggerLoaded, setTriggerLoaded] = useState(false);
  const scrollParentRef = useRef<HTMLDivElement>(null);

  const selectedFont = useMemo(
    () => fonts.find((f) => f.family === value) ?? null,
    [fonts, value],
  );

  useEffect(() => {
    let cancelled = false;
    if (!selectedFont?.fontUrl) {
      setTriggerLoaded(Boolean(value));
      return;
    }
    void ensureFontFaceLoaded(selectedFont.family, selectedFont.fontUrl).then(() => {
      if (!cancelled) setTriggerLoaded(true);
    });
    return () => {
      cancelled = true;
    };
  }, [selectedFont?.family, selectedFont?.fontUrl, value]);

  const filteredFonts = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? fonts.filter(
          (f) =>
            f.family.toLowerCase().includes(q) ||
            f.category.toLowerCase().includes(q) ||
            f.langs.some((l) => l.toLowerCase().includes(q)),
        )
      : fonts;

    if (!preferredLang) return list;
    const langLower = preferredLang.toLowerCase();
    return [...list].sort((a, b) => {
      const aMatch = a.langs.some((l) => l.toLowerCase().startsWith(langLower)) ? 1 : 0;
      const bMatch = b.langs.some((l) => l.toLowerCase().startsWith(langLower)) ? 1 : 0;
      if (aMatch !== bMatch) return bMatch - aMatch;
      return a.family.localeCompare(b.family);
    });
  }, [fonts, query, preferredLang]);

  const virtualizer = useVirtualizer({
    count: filteredFonts.length,
    getScrollElement: () => scrollParentRef.current,
    estimateSize: () => 52,
    overscan: 6,
  });

  useEffect(() => {
    if (open) {
      const id = window.requestAnimationFrame(() => virtualizer.measure());
      return () => window.cancelAnimationFrame(id);
    } else {
      setQuery("");
    }
  }, [open, virtualizer]);

  const triggerCssFamily = selectedFont
    ? getPreviewFontCssFamily(selectedFont.family, selectedFont.fontUrl)
    : value
      ? getPreviewFontCssFamily(value)
      : undefined;

  const handleChoose = (family: string) => {
    onSelect(family);
    setOpen(false);
  };

  return (
    <PopoverPrimitive.Root open={open} onOpenChange={setOpen}>
      <PopoverPrimitive.Trigger asChild>
        <button
          type="button"
          aria-label={ariaLabel}
          aria-haspopup="listbox"
          aria-expanded={open}
          data-font-family={value || ""}
          data-preview-loaded={triggerLoaded ? "true" : "false"}
          className={cn(
            "inline-flex h-[32px] min-w-[200px] max-w-full items-center justify-between gap-2.5 rounded-[7px] px-3",
            "bg-macos-control border border-[var(--macos-control-border)] shadow-macos-control",
            "text-left text-[13px] text-macos-label transition-colors hover:bg-macos-hover active:bg-macos-pressed",
            "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent",
            className,
          )}
        >
          <span
            className={cn("truncate", !value && "text-macos-secondary-label")}
            style={value ? { fontFamily: triggerCssFamily } : undefined}
          >
            {value || (allowDefault ? defaultLabel : placeholder)}
          </span>
          <ChevronDown
            className="h-[14px] w-[14px] shrink-0 text-macos-secondary-label"
            strokeWidth={1.75}
          />
        </button>
      </PopoverPrimitive.Trigger>

      <PopoverPrimitive.Portal>
        <PopoverPrimitive.Content
          align="end"
          sideOffset={6}
          collisionPadding={12}
          className={cn(
            "z-50 flex w-[328px] max-w-[calc(100vw-24px)] flex-col overflow-hidden rounded-[10px]",
            "border border-macos-separator vibrancy-popover shadow-macos-popover text-macos-label",
            "focus:outline-none",
          )}
        >
          <div className="border-b border-macos-separator p-2">
            <SearchField
              value={query}
              onChange={setQuery}
              placeholder="Search fonts…"
              ariaLabel="Search installed fonts"
            />
          </div>

          {allowDefault && !query.trim() && (
            <div className="border-b border-macos-separator p-1.5">
              <button
                type="button"
                role="option"
                aria-selected={value === ""}
                data-font-family=""
                data-preview-loaded="true"
                onClick={() => handleChoose("")}
                className={cn(
                  "flex w-full items-center justify-between gap-2 rounded-[7px] px-2.5 py-2 text-left text-[12.5px] transition-colors",
                  value === ""
                    ? "bg-macos-accent-soft text-macos-label font-medium"
                    : "hover:bg-macos-hover text-macos-secondary-label hover:text-macos-label",
                )}
              >
                <span className="truncate">{defaultLabel}</span>
                {value === "" && (
                  <Check className="h-[14px] w-[14px] shrink-0 text-macos-accent" strokeWidth={2.2} />
                )}
              </button>
            </div>
          )}

          <div
            ref={scrollParentRef}
            role="listbox"
            aria-label={ariaLabel}
            className="max-h-[300px] overflow-y-auto p-1.5"
          >
            {filteredFonts.length === 0 ? (
              <div className="px-3 py-8 text-center text-[12.5px] text-macos-secondary-label">
                No matching fonts found.
              </div>
            ) : (
              <div
                style={{
                  height: `${virtualizer.getTotalSize()}px`,
                  width: "100%",
                  position: "relative",
                }}
              >
                {virtualizer.getVirtualItems().map((vRow) => {
                  const font = filteredFonts[vRow.index];
                  return (
                    <div
                      key={`${font.family}-${font.slug}-${vRow.index}`}
                      style={{
                        position: "absolute",
                        top: 0,
                        left: 0,
                        width: "100%",
                        height: `${vRow.size}px`,
                        transform: `translateY(${vRow.start}px)`,
                      }}
                    >
                      <FontRowItem
                        font={font}
                        selected={value === font.family}
                        sampleText={sampleText}
                        onSelect={handleChoose}
                      />
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </PopoverPrimitive.Content>
      </PopoverPrimitive.Portal>
    </PopoverPrimitive.Root>
  );
};
