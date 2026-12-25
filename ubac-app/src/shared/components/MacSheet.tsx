import React from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { AnimatePresence, motion } from "framer-motion";
import { X } from "lucide-react";
import { getMotionTransition, MACOS_SPRING_GENTLE } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface IMacSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  headerActions?: React.ReactNode;
  children: React.ReactNode;
  widthClass?: string;
}

export const MacSheet: React.FC<IMacSheetProps> = ({
  open,
  onOpenChange,
  title,
  description,
  headerActions,
  children,
  widthClass = "max-w-[540px]",
}) => {
  const reducedMotion = useUbacReducedMotion();

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <AnimatePresence>
        {open && (
          <DialogPrimitive.Portal forceMount>
            <DialogPrimitive.Overlay asChild forceMount>
              <motion.div
                initial={reducedMotion ? false : { opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: reducedMotion ? 0.01 : 0.18 }}
                className="fixed inset-0 z-50 bg-black/[0.28] backdrop-blur-[6px]"
              />
            </DialogPrimitive.Overlay>

            <div className="fixed inset-x-0 top-0 z-50 flex justify-center px-4 pt-[44px] pointer-events-none">
              <DialogPrimitive.Content asChild forceMount>
                <motion.div
                  initial={reducedMotion ? false : { opacity: 0, y: -22, scale: 0.985 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={reducedMotion ? { opacity: 0 } : { opacity: 0, y: -16, scale: 0.985 }}
                  transition={getMotionTransition(MACOS_SPRING_GENTLE, reducedMotion)}
                  className={cn(
                    "pointer-events-auto flex max-h-[calc(100vh-76px)] w-full flex-col overflow-hidden rounded-[12px]",
                    "vibrancy-sheet border border-[var(--macos-window-border)] shadow-macos-window",
                    "focus:outline-none",
                    widthClass,
                  )}
                >
                  <div className="flex items-start justify-between gap-4 border-b border-macos-separator px-5 py-4">
                    <div className="min-w-0">
                      <DialogPrimitive.Title className="text-[16px] font-semibold tracking-[-0.015em] text-macos-label leading-tight">
                        {title}
                      </DialogPrimitive.Title>
                      {description && (
                        <DialogPrimitive.Description className="mt-1 text-[12.5px] leading-snug text-macos-secondary-label">
                          {description}
                        </DialogPrimitive.Description>
                      )}
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {headerActions}
                      <DialogPrimitive.Close
                        aria-label="Close sheet"
                        className="inline-flex h-[26px] w-[26px] items-center justify-center rounded-full text-macos-secondary-label hover:bg-macos-hover hover:text-macos-label transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent"
                      >
                        <X className="h-[15px] w-[15px]" strokeWidth={1.75} />
                      </DialogPrimitive.Close>
                    </div>
                  </div>

                  <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
                </motion.div>
              </DialogPrimitive.Content>
            </div>
          </DialogPrimitive.Portal>
        )}
      </AnimatePresence>
    </DialogPrimitive.Root>
  );
};
