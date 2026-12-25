import type { Transition } from "framer-motion";
import rawTokens from "./macos-tokens.json";

export const macosTokens = rawTokens;

export type AccentSlug = keyof typeof rawTokens.colors.accents;

export interface IAccentDefinition {
  slug: AccentSlug;
  label: string;
  light: string;
  dark: string;
}

export const ACCENT_LIST: IAccentDefinition[] = (
  Object.entries(rawTokens.colors.accents) as Array<[AccentSlug, { light: string; dark: string; label: string }]>
).map(([slug, val]) => ({
  slug,
  label: val.label,
  light: val.light,
  dark: val.dark,
}));

export const MACOS_EASE: [number, number, number, number] = [0.32, 0.72, 0, 1];

export const MACOS_SPRING_SNAPPY: Transition = {
  type: "spring",
  stiffness: 380,
  damping: 30,
  mass: 0.8,
};

export const MACOS_SPRING_GENTLE: Transition = {
  type: "spring",
  stiffness: 180,
  damping: 22,
  mass: 1.0,
};

export const MACOS_SPRING_POP: Transition = {
  type: "spring",
  stiffness: 420,
  damping: 24,
  mass: 0.7,
};

export const INSTANT_TRANSITION: Transition = {
  duration: 0.01,
};

export function getMotionTransition(spring: Transition, reducedMotion: boolean): Transition {
  return reducedMotion ? INSTANT_TRANSITION : spring;
}

export const MACOS_DURATION_S = {
  press: rawTokens.motion.durationMs.press / 1000,
  fast: rawTokens.motion.durationMs.fast / 1000,
  base: rawTokens.motion.durationMs.base / 1000,
  medium: rawTokens.motion.durationMs.medium / 1000,
  slow: rawTokens.motion.durationMs.slow / 1000,
};

export const MACOS_TYPOGRAPHY_SCALE = rawTokens.typography.scale;
