import React, { useRef } from "react";
import { Search, X } from "lucide-react";
import { cn } from "@/shared/utils/cn";

export interface ISearchFieldProps {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  className?: string;
  ariaLabel?: string;
}

export const SearchField: React.FC<ISearchFieldProps> = ({
  value,
  onChange,
  placeholder = "Search",
  className,
  ariaLabel = "Search",
}) => {
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <div
      className={cn(
        "relative flex h-[30px] items-center rounded-[7px] px-2.5",
        "bg-[var(--macos-inset-bg)] border border-macos-separator",
        "transition-[border-color,box-shadow] duration-150",
        "focus-within:border-macos-accent focus-within:ring-2 focus-within:ring-[var(--macos-accent-ring)]",
        className,
      )}
    >
      <Search
        className="mr-2 h-[14px] w-[14px] shrink-0 text-macos-secondary-label"
        strokeWidth={1.75}
      />
      <input
        ref={inputRef}
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label={ariaLabel}
        className="w-full min-w-0 bg-transparent text-[13px] text-macos-label placeholder:text-macos-secondary-label focus:outline-none"
      />
      {value.length > 0 && (
        <button
          type="button"
          onClick={() => {
            onChange("");
            inputRef.current?.focus();
          }}
          aria-label="Clear search"
          className="ml-1.5 inline-flex h-[16px] w-[16px] shrink-0 items-center justify-center rounded-full bg-[rgba(120,120,128,0.28)] text-macos-label hover:bg-[rgba(120,120,128,0.42)] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-macos-accent"
        >
          <X className="h-[10px] w-[10px]" strokeWidth={2.2} />
        </button>
      )}
    </div>
  );
};
