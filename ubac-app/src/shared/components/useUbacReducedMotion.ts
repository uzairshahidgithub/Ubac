import { useReducedMotion } from "framer-motion";
import { useAppStore } from "@/shared/store/appStore";

export function useUbacReducedMotion(): boolean {
  const osReduced = useReducedMotion();
  const storeReduced = useAppStore((s) => s.reducedMotion);
  return Boolean(osReduced || storeReduced);
}
