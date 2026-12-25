import React from "react";
import { ChevronRight } from "lucide-react";
import { cn } from "@/shared/utils/cn";

export interface IGroupedListProps {
  title?: string;
  description?: string;
  headerAction?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}

export const GroupedList: React.FC<IGroupedListProps> = ({
  title,
  description,
  headerAction,
  children,
  className,
}) => {
  return (
    <section className={cn("flex flex-col gap-2", className)}>
      {(title || description || headerAction) && (
        <div className="flex items-end justify-between gap-3 px-1">
          <div className="min-w-0">
            {title && (
              <h3 className="text-[13px] font-semibold tracking-[-0.01em] text-macos-label leading-snug">
                {title}
              </h3>
            )}
            {description && (
              <p className="mt-0.5 text-[12px] text-macos-secondary-label leading-snug max-w-[65ch]">
                {description}
              </p>
            )}
          </div>
          {headerAction && <div className="shrink-0">{headerAction}</div>}
        </div>
      )}

      <div className="overflow-hidden rounded-[10px] border border-macos-separator bg-macos-card divide-y divide-macos-separator">
        {children}
      </div>
    </section>
  );
};

export interface ISettingsRowProps {
  title: string;
  description?: string;
  icon?: React.ReactNode;
  control?: React.ReactNode;
  onClick?: () => void;
  className?: string;
}

export const SettingsRow: React.FC<ISettingsRowProps> = ({
  title,
  description,
  icon,
  control,
  onClick,
  className,
}) => {
  const interactive = Boolean(onClick);
  const content = (
    <>
      <div className="flex min-w-0 flex-1 items-center gap-3">
        {icon && (
          <span className="flex h-[28px] w-[28px] shrink-0 items-center justify-center rounded-[7px] bg-[var(--macos-inset-bg)] text-macos-accent border border-macos-separator">
            {icon}
          </span>
        )}
        <div className="min-w-0 flex-1">
          <div className="text-[13px] font-medium text-macos-label leading-snug">{title}</div>
          {description && (
            <div className="mt-0.5 text-[12px] text-macos-secondary-label leading-snug max-w-[65ch]">
              {description}
            </div>
          )}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {control}
        {interactive && !control && (
          <ChevronRight
            className="h-[15px] w-[15px] text-macos-secondary-label"
            strokeWidth={1.75}
          />
        )}
      </div>
    </>
  );

  if (interactive) {
    return (
      <button
        type="button"
        onClick={onClick}
        className={cn(
          "flex w-full items-center justify-between gap-4 px-4 py-3 text-left",
          "transition-colors duration-100 hover:bg-macos-hover active:bg-macos-pressed",
          "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-macos-accent",
          className,
        )}
      >
        {content}
      </button>
    );
  }

  return (
    <div
      className={cn(
        "flex items-center justify-between gap-4 px-4 py-3",
        className,
      )}
    >
      {content}
    </div>
  );
};
