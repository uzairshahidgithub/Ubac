import React from "react";
import { motion } from "framer-motion";
import { Check, Loader2 } from "lucide-react";
import { getMotionTransition, MACOS_SPRING_POP } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface IBlueTickItemProps {
  label: string;
  checked: boolean;
  active?: boolean;
  detail?: string;
  className?: string;
}

export const BlueTickItem: React.FC<IBlueTickItemProps> = ({
  label,
  checked,
  active = false,
  detail,
  className,
}) => {
  const reducedMotion = useUbacReducedMotion();

  return (
    <div
      className={cn(
        "flex items-center gap-2.5 py-1.5 text-[13px]",
        checked
          ? "text-macos-label"
          : active
            ? "text-macos-label font-medium"
            : "text-macos-secondary-label",
        className,
      )}
    >
      <div className="relative flex h-[20px] w-[20px] shrink-0 items-center justify-center">
        {checked ? (
          <motion.span
            initial={reducedMotion ? false : { scale: 0.6, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={getMotionTransition(MACOS_SPRING_POP, reducedMotion)}
            className="flex h-[20px] w-[20px] items-center justify-center rounded-full bg-macos-accent text-macos-accent-fg shadow-[0_1px_4px_rgba(0,0,0,0.18)]"
          >
            <Check className="h-[12px] w-[12px]" strokeWidth={2.5} />
          </motion.span>
        ) : active ? (
          <span className="flex h-[20px] w-[20px] items-center justify-center rounded-full bg-macos-accent-soft text-macos-accent">
            <Loader2 className="h-[12px] w-[12px] animate-spin" strokeWidth={2.2} />
          </span>
        ) : (
          <span className="flex h-[20px] w-[20px] items-center justify-center rounded-full border border-macos-separator bg-transparent" />
        )}
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <span className="truncate leading-tight">{label}</span>
        {detail && (
          <span className="truncate text-[11.5px] leading-snug text-macos-secondary-label">
            {detail}
          </span>
        )}
      </div>
    </div>
  );
};
