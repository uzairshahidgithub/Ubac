import React from "react";
import * as SwitchPrimitive from "@radix-ui/react-switch";
import { motion } from "framer-motion";
import { getMotionTransition, MACOS_SPRING_POP } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface IMacSwitchProps {
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  disabled?: boolean;
  ariaLabel?: string;
  className?: string;
}

export const MacSwitch: React.FC<IMacSwitchProps> = ({
  checked,
  onCheckedChange,
  disabled = false,
  ariaLabel,
  className,
}) => {
  const reducedMotion = useUbacReducedMotion();

  return (
    <SwitchPrimitive.Root
      checked={checked}
      onCheckedChange={onCheckedChange}
      disabled={disabled}
      aria-label={ariaLabel}
      className={cn(
        "relative inline-flex h-[22px] w-[38px] shrink-0 cursor-pointer items-center rounded-full border p-[2px]",
        "transition-colors duration-150 ease-macos",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent",
        "disabled:cursor-not-allowed disabled:opacity-45",
        checked
          ? "bg-macos-accent border-transparent"
          : "bg-[rgba(120,120,128,0.28)] border-[var(--macos-control-border)] dark:bg-[rgba(120,120,128,0.36)]",
        className,
      )}
    >
      <SwitchPrimitive.Thumb asChild>
        <motion.span
          initial={false}
          animate={{ x: checked ? 16 : 0 }}
          transition={getMotionTransition(MACOS_SPRING_POP, reducedMotion)}
          className="block h-[16px] w-[16px] rounded-full bg-white shadow-[0_1px_3px_rgba(0,0,0,0.26),0_0_0_0.5px_rgba(0,0,0,0.06)]"
        />
      </SwitchPrimitive.Thumb>
    </SwitchPrimitive.Root>
  );
};
