import React from "react";
import * as PopoverPrimitive from "@radix-ui/react-popover";
import { cn } from "@/shared/utils/cn";

export interface IMacPopoverProps {
  trigger: React.ReactNode;
  children: React.ReactNode;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  align?: "start" | "center" | "end";
  sideOffset?: number;
  className?: string;
}

export const MacPopover: React.FC<IMacPopoverProps> = ({
  trigger,
  children,
  open,
  onOpenChange,
  align = "start",
  sideOffset = 6,
  className,
}) => {
  return (
    <PopoverPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <PopoverPrimitive.Trigger asChild>{trigger}</PopoverPrimitive.Trigger>
      <PopoverPrimitive.Portal>
        <PopoverPrimitive.Content
          align={align}
          sideOffset={sideOffset}
          collisionPadding={12}
          className={cn(
            "z-50 rounded-[10px] border border-macos-separator p-1.5",
            "vibrancy-popover shadow-macos-popover text-macos-label",
            "focus:outline-none will-change-[transform,opacity]",
            "transition-opacity duration-150 ease-macos",
            className,
          )}
        >
          {children}
        </PopoverPrimitive.Content>
      </PopoverPrimitive.Portal>
    </PopoverPrimitive.Root>
  );
};
