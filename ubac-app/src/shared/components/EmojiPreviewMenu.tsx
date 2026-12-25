import React, { useEffect, useMemo, useState } from "react";
import * as PopoverPrimitive from "@radix-ui/react-popover";
import { Check, ChevronDown, Download } from "lucide-react";
import {
  ensureFontFaceLoaded,
  getPreviewFontCssFamily,
  type IEmojiPack,
  type IInstalledFontFamily,
} from "@/shared/api-client";
import { cn } from "@/shared/utils/cn";

export interface IEmojiPreviewMenuProps {
  value: string;
  onSelect: (family: string) => void;
  packs: IEmojiPack[];
  installedEmojiFonts?: IInstalledFontFamily[];
  className?: string;
  ariaLabel?: string;
}

/**
 * Distinct miniature vector style indicator chip for uninstalled emoji packs
 * so every pack visually conveys its design language prior to download/apply.
 */
const PackStyleChip: React.FC<{ id: string; family: string }> = ({ id, family }) => {
  const key = `${id} ${family}`.toLowerCase();

  if (key.includes("apple")) {
    return (
      <span
        aria-hidden="true"
        className="flex h-[24px] w-[24px] shrink-0 items-center justify-center rounded-[6px] bg-[linear-gradient(145deg,#fff3c4,#ffd166)] border border-black/10 shadow-[inset_0_1px_0_rgba(255,255,255,0.8)]"
      >
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <circle cx="8" cy="8" r="6" fill="#FFCE31" stroke="#B77900" strokeWidth="1" />
          <circle cx="6" cy="6.8" r="1" fill="#4A2E00" />
          <circle cx="10" cy="6.8" r="1" fill="#4A2E00" />
          <path d="M5.4 10C6.1 11.2 9.9 11.2 10.6 10" stroke="#4A2E00" strokeWidth="1.2" strokeLinecap="round" />
        </svg>
      </span>
    );
  }

  if (key.includes("twemoji") || key.includes("twitter")) {
    return (
      <span
        aria-hidden="true"
        className="flex h-[24px] w-[24px] shrink-0 items-center justify-center rounded-[6px] bg-[#E8F4FD] border border-[#1D9BF0]/25"
      >
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <rect x="2" y="2" width="12" height="12" rx="6" fill="#55ACEE" />
          <path d="M5.2 9.2L7.1 11L11 6.2" stroke="#FFFFFF" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
    );
  }

  if (key.includes("fluent")) {
    return (
      <span
        aria-hidden="true"
        className="flex h-[24px] w-[24px] shrink-0 items-center justify-center rounded-[6px] bg-[linear-gradient(145deg,#dbeafe,#93c5fd)] border border-[#2563EB]/25"
      >
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <path d="M8 2L13 5V11L8 14L3 11V5L8 2Z" fill="#2563EB" fillOpacity="0.88" />
          <path d="M8 2L13 5L8 8L3 5L8 2Z" fill="#60A5FA" />
        </svg>
      </span>
    );
  }

  if (key.includes("openmoji")) {
    return (
      <span
        aria-hidden="true"
        className="flex h-[24px] w-[24px] shrink-0 items-center justify-center rounded-[6px] bg-[#F5F5F7] border border-black/15"
      >
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <circle cx="8" cy="8" r="5.5" stroke="#1D1D1F" strokeWidth="1.4" fill="#FCEA2B" />
          <circle cx="6.1" cy="7" r="0.9" fill="#1D1D1F" />
          <circle cx="9.9" cy="7" r="0.9" fill="#1D1D1F" />
          <path d="M5.6 10.2H10.4" stroke="#1D1D1F" strokeWidth="1.3" strokeLinecap="round" />
        </svg>
      </span>
    );
  }

  if (key.includes("blob") || key.includes("noto")) {
    return (
      <span
        aria-hidden="true"
        className="flex h-[24px] w-[24px] shrink-0 items-center justify-center rounded-[6px] bg-[#ECFDF3] border border-[#16A34A]/25"
      >
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
          <path d="M8 2.2C11.4 2.2 13.6 4.7 13.6 8.3C13.6 11.4 11.2 13.4 8 13.4C4.8 13.4 2.4 11.4 2.4 8.3C2.4 4.7 4.6 2.2 8 2.2Z" fill="#FCC21B" stroke="#C58B00" strokeWidth="1" />
          <circle cx="6" cy="7.6" r="1" fill="#2F2F2F" />
          <circle cx="10" cy="7.6" r="1" fill="#2F2F2F" />
        </svg>
      </span>
    );
  }

  return (
    <span
      aria-hidden="true"
      className="flex h-[24px] w-[24px] shrink-0 items-center justify-center rounded-[6px] bg-[var(--macos-inset-bg)] border border-macos-separator"
    >
      <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
        <rect x="2.5" y="2.5" width="11" height="11" rx="3" stroke="currentColor" strokeWidth="1.3" />
        <circle cx="8" cy="8" r="2.2" fill="currentColor" />
      </svg>
    </span>
  );
};

interface IEmojiPackRowProps {
  pack: IEmojiPack;
  fontUrl?: string;
  selected: boolean;
  onSelect: (family: string) => void;
}

const EmojiPackRow: React.FC<IEmojiPackRowProps> = ({
  pack,
  fontUrl,
  selected,
  onSelect,
}) => {
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoaded(false);
    if (!fontUrl) {
      setLoaded(false);
      return;
    }
    void ensureFontFaceLoaded(pack.family, fontUrl).then(() => {
      if (!cancelled) setLoaded(true);
    });
    return () => {
      cancelled = true;
    };
  }, [pack.family, fontUrl]);

  const previewFamily = getPreviewFontCssFamily(pack.family, fontUrl);

  return (
    <button
      type="button"
      role="option"
      aria-selected={selected}
      data-emoji-family={pack.family}
      data-preview-loaded={loaded ? "true" : "false"}
      onClick={() => onSelect(pack.family)}
      className={cn(
        "flex w-full items-center justify-between gap-3 rounded-[7px] px-2.5 py-2 text-left transition-colors",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-1px] focus-visible:outline-macos-accent",
        selected
          ? "bg-macos-accent-soft text-macos-label"
          : "hover:bg-macos-hover text-macos-label",
      )}
    >
      <div className="flex min-w-0 flex-1 items-center gap-2.5">
        {!pack.installed && <PackStyleChip id={pack.id} family={pack.family} />}
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <span className="truncate text-[13px] font-medium leading-tight text-macos-label">
              {pack.family}
            </span>
            {!pack.installed && (
              <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[var(--macos-inset-bg)] px-1.5 py-0.5 text-[10px] font-medium text-macos-secondary-label">
                <Download className="h-[10px] w-[10px]" strokeWidth={1.75} />
                Pack
              </span>
            )}
          </div>
          {pack.installed ? (
            <div
              className="mt-1 whitespace-nowrap text-[16px] leading-snug tracking-[0.05em]"
              style={{ fontFamily: loaded ? previewFamily : undefined }}
            >
              {pack.sampleEmojis.trim().split(/\s+/).slice(0, 6).join(" ")}
            </div>
          ) : (
            <div className="mt-0.5 truncate text-[11px] text-macos-secondary-label">
              {pack.description || "Install pack to preview its artwork"}
            </div>
          )}
        </div>
      </div>

      <span className="flex h-[18px] w-[18px] shrink-0 items-center justify-center">
        {selected && (
          <Check className="h-[14px] w-[14px] text-macos-accent" strokeWidth={2.2} />
        )}
      </span>
    </button>
  );
};

export const EmojiPreviewMenu: React.FC<IEmojiPreviewMenuProps> = ({
  value,
  onSelect,
  packs,
  installedEmojiFonts = [],
  className,
  ariaLabel = "Select emoji font pack",
}) => {
  const [open, setOpen] = useState(false);

  const fontUrlByFamily = useMemo(() => {
    const map = new Map<string, string>();
    for (const f of installedEmojiFonts) {
      if (f.fontUrl) map.set(f.family.toLowerCase(), f.fontUrl);
    }
    for (const p of packs) {
      if (p.fontUrl) map.set(p.family.toLowerCase(), p.fontUrl);
    }
    return map;
  }, [packs, installedEmojiFonts]);

  const selectedPack = useMemo(
    () => packs.find((p) => p.family === value) ?? null,
    [packs, value],
  );

  const selectedFontUrl = value ? fontUrlByFamily.get(value.toLowerCase()) : undefined;

  useEffect(() => {
    if (value && selectedFontUrl) {
      void ensureFontFaceLoaded(value, selectedFontUrl);
    }
  }, [value, selectedFontUrl]);

  const triggerFamily = value
    ? getPreviewFontCssFamily(value, selectedFontUrl)
    : undefined;

  return (
    <PopoverPrimitive.Root open={open} onOpenChange={setOpen}>
      <PopoverPrimitive.Trigger asChild>
        <button
          type="button"
          aria-label={ariaLabel}
          aria-haspopup="listbox"
          aria-expanded={open}
          data-emoji-family={value || ""}
          className={cn(
            "inline-flex h-[32px] min-w-[210px] max-w-full items-center justify-between gap-2.5 rounded-[7px] px-3",
            "bg-macos-control border border-[var(--macos-control-border)] shadow-macos-control",
            "text-left text-[13px] text-macos-label transition-colors hover:bg-macos-hover active:bg-macos-pressed",
            "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent",
            className,
          )}
        >
          <span className="flex min-w-0 items-center gap-2">
            {selectedPack?.sampleEmojis && (
              <span
                className="shrink-0 text-[15px] leading-none"
                style={{ fontFamily: triggerFamily }}
              >
                {selectedPack.sampleEmojis.trim().split(/\s+/).slice(0, 2).join(" ")}
              </span>
            )}
            <span className="truncate">{value || "Choose emoji style"}</span>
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
          role="listbox"
          aria-label={ariaLabel}
          className={cn(
            "z-50 flex w-[320px] max-w-[calc(100vw-24px)] max-h-[340px] flex-col gap-0.5 overflow-y-auto rounded-[10px] p-1.5",
            "border border-macos-separator vibrancy-popover shadow-macos-popover text-macos-label",
            "focus:outline-none",
          )}
        >
          {packs.length === 0 ? (
            <div className="px-3 py-6 text-center text-[12.5px] text-macos-secondary-label">
              No emoji packs available.
            </div>
          ) : (
            packs.map((pack) => (
              <EmojiPackRow
                key={pack.id || pack.family}
                pack={pack}
                fontUrl={pack.fontUrl || fontUrlByFamily.get(pack.family.toLowerCase())}
                selected={value === pack.family}
                onSelect={(fam) => {
                  onSelect(fam);
                  setOpen(false);
                }}
              />
            ))
          )}
        </PopoverPrimitive.Content>
      </PopoverPrimitive.Portal>
    </PopoverPrimitive.Root>
  );
};
