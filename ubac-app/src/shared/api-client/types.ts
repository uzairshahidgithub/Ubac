export type OnboardingStage = "wizard" | "get_started" | "dashboard";
export type ColorSchemeMode = "prefer-light" | "prefer-dark" | "default";
export type NavSection =
  | "appearance"
  | "typography"
  | "extensions"
  | "performance"
  | "backups"
  | "about"
  | "storybook";

export interface IProgressEvent {
  id: string;
  fraction: number;
  message: string;
}

export interface IAccentSwatch {
  slug: string;
  name: string;
  hex: string;
}

export interface ISuiteItemStatus {
  key: string;
  label: string;
  applied: boolean;
}

export interface ISuiteStatus {
  coreApplied: boolean;
  allApplied: boolean;
  items: ISuiteItemStatus[];
}

export interface IIconPack {
  internalName: string;
  folderName: string;
  label: string;
  active: boolean;
  previewUrls: Record<string, string>;
}

export interface ILiveAppearance {
  gtk_theme: string;
  icon_theme: string;
  shell_theme: string;
  color_scheme: ColorSchemeMode;
  accent_color: string;
  button_layout: string;
  picture_uri: string;
  picture_uri_dark: string;
  enable_animations?: boolean;
}

export interface IWallpaperSummary {
  activeTitle: string;
  activeSlideshowFolder: string | null;
  activeThumbUrl: string;
  activeLightUri: string;
  activeDarkUri: string;
  pictureOptions: string;
  availableOptions: string[];
}

export interface IAppearanceState {
  liveAppearance: ILiveAppearance;
  suiteStatus: ISuiteStatus;
  ubacThemeName: string;
  accentPalette: IAccentSwatch[];
  supportsAccentColor: boolean;
  iconPacks: IIconPack[];
  previousIconRestore: { id: string; previousIconTheme: string } | null;
  wallpaperSummary: IWallpaperSummary;
}

export interface IWallpaperItem {
  id: string;
  title: string;
  folderName: string;
  scope: string;
  subtitle: string;
  lightPath: string;
  darkPath: string;
  isPaired: boolean;
  thumbUrl: string;
  fullUrl: string;
  active: boolean;
}

export interface IWallpaperGroup {
  folderName: string;
  folderPath: string;
  scope: string;
  itemCount: number;
  coverUrl: string;
  hasCredits: boolean;
  creditsText: string;
  sourceUrl: string;
  commitSha: string;
  isSlideshowActive: boolean;
  items: IWallpaperItem[];
}

export interface ISystemCheckItem {
  name: string;
  status: string;
  detail: string;
}

export interface ISystemInfo {
  distro_name: string;
  distro_version: string;
  gnome_version: string;
  session_type: string;
  gpu_vendor: string;
  ram_gb: number;
  user_theme_available: boolean;
  blur_extension_available: boolean;
  checks?: ISystemCheckItem[];
}

export interface IUbacPreferences {
  schema_version: number;
  wizard_completed: boolean;
  get_started_completed: boolean;
  max_restore_points: number;
  keep_only_latest_restore_point: boolean;
  create_restore_before_next_change: boolean;
  pair_wallpapers_with_mode: boolean;
  use_single_wallpaper_both_modes: boolean;
  watch_external_changes: boolean;
  active_profile_hint: string;
}

export interface IBootstrapPayload {
  version: string;
  stage: OnboardingStage;
  assetBaseUrl: string;
  ubacIconUrl: string;
  sysInfo: ISystemInfo;
  preferences: IUbacPreferences;
  appearance: IAppearanceState;
}

export interface IInstalledFontFamily {
  family: string;
  slug: string;
  styles: string[];
  source: "ubac-custom" | "user" | "system";
  category: "sans-serif" | "serif" | "monospace" | string;
  langs: string[];
  sampleFile: string;
  fontUrl: string;
}

export interface ILanguageProfile {
  code: string;
  name: string;
  fc_lang: string;
  chrome_script: string;
  firefox_group: string;
  fontsource_subset: string;
  sample_text: string;
}

export interface ILanguageFontRule {
  lang_code: string;
  sans_family: string;
  serif_family: string;
  mono_family: string;
}

export interface IEmojiPack {
  id: string;
  family: string;
  license: string;
  sourceKind: string;
  description: string;
  sampleEmojis: string;
  installed: boolean;
  active: boolean;
  fontUrl: string;
}

export interface IOpenFontEntry {
  id: string;
  family: string;
  category: string;
  license: string;
  subsets: string[];
  weights: number[];
  variable: boolean;
  description: string;
  installed: boolean;
}

export interface IFontCompileStatus {
  compiled_active: boolean;
  last_compile_ok: boolean;
  last_compile_error: string;
  last_compiled_summary: string;
  last_compile_at: string;
  glyph_count: number;
  scripts_included: string[];
}

export interface ISystemFontProfile {
  interface_family: string;
  interface_size: number;
  document_family: string;
  document_size: number;
  monospace_family: string;
  monospace_size: number;
  titlebar_font: string;
  antialiasing: string;
  hinting: string;
  scaling_factor: number;
  emoji_family: string;
}

export interface IFontsWorkspace {
  profile: ISystemFontProfile;
  compiledFamilies: { sans: string; serif: string; mono: string };
  compileStatus: IFontCompileStatus;
  antialiasingOptions: string[];
  hintingOptions: string[];
  installedFonts: IInstalledFontFamily[];
  installedEmojiFonts: IInstalledFontFamily[];
  languageCatalog: ILanguageProfile[];
  languageRules: ILanguageFontRule[];
  emojiPacks: IEmojiPack[];
  openFonts: IOpenFontEntry[];
  browserTargets: {
    chromiumCount: number;
    firefoxCount: number;
    chromiumProfiles: string[];
    firefoxProfiles: string[];
  };
}

export interface IExtensionSchemaKey {
  schema_id: string;
  name: string;
  value_type: string;
  summary: string;
  description: string;
  current_value: unknown;
  range_kind: string;
  range_values: unknown;
}

export interface IUbacExtension {
  uuid: string;
  displayName: string;
  role: string;
  category: string;
  installed: boolean;
  enabled: boolean;
  hasPrefs: boolean;
  schemaId: string;
  availableRippleEffects: string[];
  keys: IExtensionSchemaKey[];
}

export interface IPerformanceProfileDef {
  slug: string;
  title: string;
  subtitle: string;
  enableAnimations: boolean | null;
  disableHeavyExtensions: boolean;
  touchShellExtensions: boolean;
}

export interface IPerformanceJournalEntry {
  entry_id: string;
  timestamp: string;
  action_type: string;
  target: string;
  label: string;
  previous_value: unknown;
  new_value: unknown;
  reverted: boolean;
}

export interface IPerformanceState {
  activeProfile: string;
  animationsEnabled: boolean;
  profiles: IPerformanceProfileDef[];
  journal: IPerformanceJournalEntry[];
}

export interface IRestorePoint {
  schema_version: number;
  id: string;
  created_at: string;
  trigger: string;
  description: string;
  pinned: boolean;
  changed_keys_summary: string[];
  icon_state: Record<string, string>;
  directories: Record<string, unknown>[];
}

export interface IBackupsState {
  maxRetention: number;
  keepOnlyLatest: boolean;
  points: IRestorePoint[];
}

export interface ILaunchConfig {
  view: "auto" | "wizard" | "get_started" | "dashboard" | "storybook";
  args: string[];
}

export interface IAboutSystemDetails {
  deviceName: string;
  hostname: string;
  chip: string;
  cores: number;
  memoryGb: number;
  graphics: string;
  osName: string;
  osVersion: string;
  gnomeVersion: string;
  sessionType: string;
  kernel: string;
  architecture: string;
}

export interface IAboutAppDetails {
  name: string;
  version: string;
  edition: string;
  license: string;
  engine: string;
  activeTheme: string;
  activeIcons: string;
  activeScheme: string;
}

export interface IAboutDeveloperInfo {
  name: string;
  handle: string;
  profileUrl: string;
  repoUrl: string;
  issuesUrl: string;
  releasesUrl: string;
  email: string;
  creditNote: string;
}

export interface IAboutPayload {
  system: IAboutSystemDetails;
  app: IAboutAppDetails;
  developer: IAboutDeveloperInfo;
}

export interface IUpdateCheckResult {
  status: "up_to_date" | "update_available" | "offline" | "error";
  currentVersion: string;
  latestVersion: string | null;
  updateAvailable: boolean;
  releaseUrl: string;
  downloadUrl: string;
  releaseNotes: string;
  checkedAt: string;
  note: string;
}
