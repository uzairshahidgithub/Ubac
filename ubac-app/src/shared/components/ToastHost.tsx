import React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { useAppStore, type IToastItem } from "@/shared/store/appStore";
import { getMotionTransition, MACOS_SPRING_SNAPPY } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

const TONE_ICON: Record<IToastItem["tone"], React.ReactNode> = {
  info: <Info className="h-[15px] w-[15px] text-macos-accent" strokeWidth={1.75} />,
  success: <CheckCircle2 className="h-[15px] w-[15px] text-macos-green" strokeWidth={1.75} />,
  warning: <AlertTriangle className="h-[15px] w-[15px] text-macos-orange" strokeWidth={1.75} />,
  error: <AlertCircle className="h-[15px] w-[15px] text-macos-red" strokeWidth={1.75} />,
};

export const ToastHost: React.FC = () => {
  const toasts = useAppStore((s) => s.toasts);
  const dismissToast = useAppStore((s) => s.dismissToast);
  const reducedMotion = useUbacReducedMotion();

  return (
    <div
      aria-live="polite"
      aria-atomic="false"
      className="pointer-events-none fixed top-[60px] right-5 z-[60] flex max-w-[360px] flex-col items-end gap-2"
    >
      <AnimatePresence initial={false}>
        {toasts.map((toast) => (
          <motion.div
            key={toast.id}
            layout
            initial={reducedMotion ? false : { opacity: 0, y: -10, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={reducedMotion ? { opacity: 0 } : { opacity: 0, y: -6, scale: 0.96 }}
            transition={getMotionTransition(MACOS_SPRING_SNAPPY, reducedMotion)}
            role="status"
            className={cn(
              "pointer-events-auto flex items-center gap-2.5 rounded-full border border-macos-separator",
              "vibrancy-popover px-3.5 py-2 shadow-macos-popover text-[12.5px] font-medium text-macos-label",
            )}
          >
            <span className="shrink-0">{TONE_ICON[toast.tone]}</span>
            <span className="truncate">{toast.title}</span>
            <button
              type="button"
              onClick={() => dismissToast(toast.id)}
              aria-label="Dismiss notification"
              className="ml-1 inline-flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-full text-macos-secondary-label hover:bg-macos-hover hover:text-macos-label transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-macos-accent"
            >
              <X className="h-[11px] w-[11px]" strokeWidth={2} />
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
};
