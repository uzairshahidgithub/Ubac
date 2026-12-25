import React from "react";
import { motion } from "framer-motion";
import { getMotionTransition, MACOS_SPRING_GENTLE } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface IFluidSparkBarProps {
  fraction: number;
  active?: boolean;
  className?: string;
}

export const FluidSparkBar: React.FC<IFluidSparkBarProps> = ({
  fraction,
  active = true,
  className,
}) => {
  const reducedMotion = useUbacReducedMotion();
  const clamped = Math.max(0, Math.min(1, Number.isFinite(fraction) ? fraction : 0));

  return (
    <div
      role="progressbar"
      aria-valuenow={Math.round(clamped * 100)}
      aria-valuemin={0}
      aria-valuemax={100}
      className={cn(
        "relative h-[6px] w-full overflow-hidden rounded-full bg-[var(--macos-inset-bg)] border border-macos-separator",
        className,
      )}
    >
      <motion.div
        initial={false}
        animate={{ width: `${clamped * 100}%` }}
        transition={getMotionTransition(MACOS_SPRING_GENTLE, reducedMotion)}
        className="relative h-full overflow-hidden rounded-full bg-macos-accent"
      >
        {active && clamped > 0 && clamped < 1 && !reducedMotion && (
          <span
            aria-hidden="true"
            className="ubac-spark-shimmer pointer-events-none absolute inset-y-0 left-0 w-1/2 bg-gradient-to-r from-transparent via-white/45 to-transparent"
          />
        )}
      </motion.div>
    </div>
  );
};
