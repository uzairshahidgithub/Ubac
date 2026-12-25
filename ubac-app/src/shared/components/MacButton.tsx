import React from "react";
import { Loader2 } from "lucide-react";
import { cn } from "@/shared/utils/cn";

export interface IMacButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "destructive" | "glass";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
  icon?: React.ReactNode;
}

export const MacButton = React.forwardRef<HTMLButtonElement, IMacButtonProps>(
  (
    {
      variant = "secondary",
      size = "md",
      loading = false,
      icon,
      disabled,
      className,
      children,
      type = "button",
      ...props
    },
    ref,
  ) => {
    const isDisabled = disabled || loading;

    const variantStyles: Record<NonNullable<IMacButtonProps["variant"]>, string> = {
      primary:
        "bg-macos-accent text-macos-accent-fg border border-transparent shadow-macos-control hover:brightness-105 active:brightness-95",
      secondary:
        "bg-macos-control text-macos-label border border-[var(--macos-control-border)] shadow-macos-control hover:bg-macos-hover active:bg-macos-pressed",
      ghost:
        "bg-transparent text-macos-label border border-transparent hover:bg-macos-hover active:bg-macos-pressed",
      destructive:
        "bg-[rgba(255,59,48,0.12)] text-macos-red border border-[rgba(255,59,48,0.28)] hover:bg-[rgba(255,59,48,0.18)] active:bg-[rgba(255,59,48,0.24)]",
      glass:
        "bg-[rgba(255,255,255,0.16)] dark:bg-[rgba(255,255,255,0.10)] text-macos-label border border-[rgba(255,255,255,0.22)] dark:border-[rgba(255,255,255,0.14)] backdrop-blur-md hover:bg-[rgba(255,255,255,0.24)] dark:hover:bg-[rgba(255,255,255,0.15)] active:bg-[rgba(255,255,255,0.12)]",
    };

    const sizeStyles: Record<NonNullable<IMacButtonProps["size"]>, string> = {
      sm: "h-[26px] px-2.5 text-[12px] rounded-[6px] gap-1.5",
      md: "h-[30px] px-3 text-[13px] rounded-[7px] gap-1.5",
      lg: "h-[36px] px-4 text-[13.5px] rounded-[8px] gap-2",
    };

    return (
      <button
        ref={ref}
        type={type}
        disabled={isDisabled}
        aria-busy={loading || undefined}
        className={cn(
          "inline-flex items-center justify-center font-medium leading-none whitespace-nowrap select-none",
          "transition-[transform,background-color,border-color,filter,opacity] duration-100 ease-macos",
          "active:scale-[0.98] disabled:opacity-45 disabled:pointer-events-none disabled:active:scale-100",
          "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent",
          variantStyles[variant],
          sizeStyles[size],
          className,
        )}
        {...props}
      >
        {loading ? (
          <Loader2 className="h-[14px] w-[14px] animate-spin shrink-0" strokeWidth={1.75} />
        ) : icon ? (
          <span className="inline-flex items-center justify-center shrink-0">{icon}</span>
        ) : null}
        {children}
      </button>
    );
  },
);

MacButton.displayName = "MacButton";
