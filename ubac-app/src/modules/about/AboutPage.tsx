import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Copy,
  Cpu,
  Download,
  ExternalLink,
  Heart,
  Mail,
  RefreshCw,
  ShieldCheck,
  WifiOff,
} from "lucide-react";
import {
  openExternalUrl,
  ubacCall,
  type IAboutPayload,
  type IUpdateCheckResult,
} from "@/shared/api-client";
import {
  GroupedList,
  MacButton,
  SettingsRow,
} from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";

function formatRam(memoryGb: number): string {
  if (!Number.isFinite(memoryGb) || memoryGb <= 0) return "Unknown";
  return `${memoryGb.toFixed(1)} GB`;
}

function formatCheckedTime(iso: string): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "";
  return dt.toLocaleTimeString(undefined, {
    hour: "numeric",
    minute: "2-digit",
  });
}

export function AboutPage() {
  const ubacIconUrl = useAppStore((s) => s.ubacIconUrl);
  const bootstrap = useAppStore((s) => s.bootstrap);
  const appearance = useAppStore((s) => s.appearance);
  const pushToast = useAppStore((s) => s.pushToast);

  const [about, setAbout] = useState<IAboutPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [updateInfo, setUpdateInfo] = useState<IUpdateCheckResult | null>(null);
  const [copiedEmail, setCopiedEmail] = useState(false);

  const loadAbout = useCallback(async () => {
    setLoading(true);
    try {
      const data = await ubacCall<IAboutPayload>("system.getAbout");
      setAbout(data);
    } catch {
      if (bootstrap) {
        const s = bootstrap.sysInfo;
        setAbout({
          system: {
            deviceName: "Ubuntu Desktop",
            hostname: "ubuntu",
            chip: "Desktop Processor",
            cores: 4,
            memoryGb: s.ram_gb,
            graphics: s.gpu_vendor,
            osName: s.distro_name,
            osVersion: s.distro_version,
            gnomeVersion: s.gnome_version,
            sessionType: s.session_type,
            kernel: "Linux",
            architecture: "x86_64",
          },
          app: {
            name: "Ubac",
            version: bootstrap.version,
            edition: "macOS Desktop Experience for Ubuntu",
            license: "GNU GPL v3.0+",
            engine: "Tauri 2, React, and Python GNOME Engine",
            activeTheme: appearance?.liveAppearance.gtk_theme || "Adwaita",
            activeIcons: appearance?.liveAppearance.icon_theme || "Adwaita",
            activeScheme: appearance?.liveAppearance.color_scheme || "prefer-dark",
          },
          developer: {
            name: "Muhammad Uzair",
            handle: "@uzairshahidgithub",
            profileUrl: "https://github.com/uzairshahidgithub",
            repoUrl: "https://github.com/uzairshahidgithub/Ubac",
            issuesUrl: "https://github.com/uzairshahidgithub/Ubac/issues",
            releasesUrl: "https://github.com/uzairshahidgithub/Ubac/releases",
            email: "iuztech@proton.me",
            creditNote:
              "Made for Ubuntu users who want a clean Mac desktop without manual setup.",
          },
        });
      }
    } finally {
      setLoading(false);
    }
  }, [
    appearance?.liveAppearance.color_scheme,
    appearance?.liveAppearance.gtk_theme,
    appearance?.liveAppearance.icon_theme,
    bootstrap,
  ]);

  useEffect(() => {
    void loadAbout();
  }, [loadAbout]);

  const handleCheckUpdate = useCallback(async () => {
    setCheckingUpdate(true);
    try {
      const res = await ubacCall<IUpdateCheckResult>("system.checkUpdate");
      setUpdateInfo(res);
      if (res.updateAvailable) {
        pushToast(`Ubac ${res.latestVersion} is available on GitHub.`, "info");
      } else if (res.status === "offline") {
        pushToast("Offline: could not reach GitHub updates right now.", "warning");
      } else {
        pushToast(`Ubac ${res.currentVersion} is up to date.`, "success");
      }
    } catch {
      pushToast("Could not check for updates right now.", "warning");
    } finally {
      setCheckingUpdate(false);
    }
  }, [pushToast]);

  const handleCopyEmail = useCallback(
    async (email: string) => {
      try {
        await navigator.clipboard.writeText(email);
        setCopiedEmail(true);
        pushToast(`Copied ${email}`, "success");
        window.setTimeout(() => setCopiedEmail(false), 1800);
      } catch {
        pushToast(email, "info");
      }
    },
    [pushToast],
  );

  const sys = about?.system;
  const app = about?.app;
  const dev = about?.developer;

  const chipLine = sys
    ? `${sys.chip} (${sys.cores} ${sys.cores === 1 ? "core" : "cores"})`
    : "Detecting processor...";

  const supportEmail = dev?.email || "iuztech@proton.me";
  const githubProfile = dev?.profileUrl || "https://github.com/uzairshahidgithub";
  const githubRepo = dev?.repoUrl || "https://github.com/uzairshahidgithub/Ubac";
  const releasesUrl = updateInfo?.releaseUrl || dev?.releasesUrl || `${githubRepo}/releases`;

  return (
    <div className="mx-auto flex w-full max-w-[820px] flex-col gap-3.5 pb-4">
      {/* Compact macOS System Settings -> General -> About Hardware Card */}
      <section
        aria-label="This Computer"
        className="overflow-hidden rounded-[12px] border border-macos-separator bg-macos-card px-5 py-3.5 shadow-macos-card"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-[13px] border border-macos-separator bg-[var(--macos-inset-bg)] shadow-macos-control">
              <img
                src={ubacIconUrl}
                alt="Ubac"
                className="h-[38px] w-[38px] rounded-[9px] object-contain"
                draggable={false}
              />
            </div>
            <div>
              <h2 className="text-[19px] font-bold tracking-[-0.02em] text-macos-label leading-tight">
                {sys?.deviceName || "Ubuntu Desktop"}
              </h2>
              <p className="mt-0.5 text-[12.5px] text-macos-secondary-label">
                {sys ? `${sys.osName} (${sys.architecture})` : "Loading computer details..."}
              </p>
            </div>
          </div>

          <div className="rounded-full border border-macos-separator bg-[var(--macos-inset-bg)] px-3 py-1 text-[12px] font-medium tabular-nums text-macos-label">
            Ubac {app?.version || "1.0.0"} · {app?.activeTheme || "Ubac"}
          </div>
        </div>

        {/* Crisp 2-column macOS spec grid so all sections stay visible above the fold */}
        <div className="mt-3 grid grid-cols-1 divide-y divide-macos-separator rounded-[9px] border border-macos-separator bg-[var(--macos-inset-bg)] sm:grid-cols-2 sm:divide-y-0">
          <div className="divide-y divide-macos-separator sm:border-r sm:border-macos-separator">
            <div className="grid grid-cols-[84px_minmax(0,1fr)] items-center gap-2.5 px-3 py-1.5 text-[12px]">
              <span className="font-medium text-macos-secondary-label">Chip</span>
              <span className="truncate font-medium text-macos-label tabular-nums">{chipLine}</span>
            </div>
            <div className="grid grid-cols-[84px_minmax(0,1fr)] items-center gap-2.5 px-3 py-1.5 text-[12px]">
              <span className="font-medium text-macos-secondary-label">Graphics</span>
              <span className="truncate font-medium text-macos-label">{sys?.graphics || "Detecting..."}</span>
            </div>
            <div className="grid grid-cols-[84px_minmax(0,1fr)] items-center gap-2.5 px-3 py-1.5 text-[12px]">
              <span className="font-medium text-macos-secondary-label">Memory</span>
              <span className="font-medium text-macos-label tabular-nums">
                {sys ? formatRam(sys.memoryGb) : "Detecting..."}
              </span>
            </div>
          </div>

          <div className="divide-y divide-macos-separator">
            <div className="grid grid-cols-[84px_minmax(0,1fr)] items-center gap-2.5 px-3 py-1.5 text-[12px]">
              <span className="font-medium text-macos-secondary-label">Desktop</span>
              <span className="truncate font-medium text-macos-label tabular-nums">
                {sys ? `GNOME ${sys.gnomeVersion} (${sys.sessionType})` : "GNOME"}
              </span>
            </div>
            <div className="grid grid-cols-[84px_minmax(0,1fr)] items-center gap-2.5 px-3 py-1.5 text-[12px]">
              <span className="font-medium text-macos-secondary-label">Kernel</span>
              <span className="truncate font-medium text-macos-label tabular-nums">
                {sys ? `Linux ${sys.kernel}` : "Linux"}
              </span>
            </div>
            <div className="grid grid-cols-[84px_minmax(0,1fr)] items-center gap-2.5 px-3 py-1.5 text-[12px]">
              <span className="font-medium text-macos-secondary-label">Icons</span>
              <span className="truncate font-medium text-macos-label">
                {app?.activeIcons || "Ubac-Icons-Dark"}
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* Software Update Row */}
      <GroupedList
        title="Software Update"
        description="Check GitHub releases for newer Ubuntu .deb builds of Ubac."
      >
        <SettingsRow
          icon={
            updateInfo?.status === "offline" ? (
              <WifiOff className="h-[15px] w-[15px]" strokeWidth={1.75} />
            ) : updateInfo?.updateAvailable ? (
              <Download className="h-[15px] w-[15px]" strokeWidth={1.75} />
            ) : (
              <ShieldCheck className="h-[15px] w-[15px]" strokeWidth={1.75} />
            )
          }
          title={
            updateInfo?.updateAvailable
              ? `Update Available: Ubac ${updateInfo.latestVersion}`
              : `Ubac ${app?.version || "1.0.0"}`
          }
          description={
            updateInfo
              ? `${updateInfo.note}${updateInfo.checkedAt ? ` Last checked at ${formatCheckedTime(updateInfo.checkedAt)}.` : ""}`
              : loading
                ? "Checking installed version..."
                : "Installed and running on your desktop. Click Check for Updates to look for newer builds."
          }
          control={
            <div className="flex items-center gap-2">
              {updateInfo?.updateAvailable && (
                <MacButton
                  variant="secondary"
                  size="sm"
                  icon={<ExternalLink className="h-[13px] w-[13px]" />}
                  onClick={() => void openExternalUrl(updateInfo.downloadUrl || releasesUrl)}
                >
                  Download
                </MacButton>
              )}
              <MacButton
                variant="primary"
                size="sm"
                loading={checkingUpdate}
                icon={<RefreshCw className="h-[13px] w-[13px]" />}
                onClick={() => void handleCheckUpdate()}
              >
                {updateInfo ? "Check Again" : "Check for Updates"}
              </MacButton>
            </div>
          }
        />
      </GroupedList>

      {/* Developer Credit & Support List Card */}
      <GroupedList
        title="Developer & Support"
        description="Made for Ubuntu users who want a clean Mac desktop without manual setup."
      >
        <SettingsRow
          icon={<Heart className="h-[15px] w-[15px]" strokeWidth={1.75} />}
          title={`Developer Credit: ${dev?.name || "Muhammad Uzair"}`}
          description={`${dev?.handle || "@uzairshahidgithub"} · ${githubRepo}`}
          control={
            <div className="flex items-center gap-1.5">
              <MacButton
                variant="secondary"
                size="sm"
                icon={<ExternalLink className="h-[13px] w-[13px]" />}
                onClick={() => void openExternalUrl(githubProfile)}
              >
                GitHub
              </MacButton>
              <MacButton
                variant="secondary"
                size="sm"
                icon={<ExternalLink className="h-[13px] w-[13px]" />}
                onClick={() => void openExternalUrl(githubRepo)}
              >
                Open Repo
              </MacButton>
            </div>
          }
        />

        <SettingsRow
          icon={<Mail className="h-[15px] w-[15px]" strokeWidth={1.75} />}
          title="Ask for Support"
          description={`Visit ${githubProfile} or email ${supportEmail}`}
          control={
            <div className="flex flex-wrap items-center gap-1.5">
              <MacButton
                variant="secondary"
                size="sm"
                icon={<ExternalLink className="h-[13px] w-[13px]" />}
                onClick={() => void openExternalUrl(githubProfile)}
              >
                Ask on GitHub
              </MacButton>
              <MacButton
                variant="secondary"
                size="sm"
                icon={<Mail className="h-[13px] w-[13px]" />}
                onClick={() => void openExternalUrl(`mailto:${supportEmail}`)}
              >
                Email Support
              </MacButton>
              <MacButton
                variant="ghost"
                size="sm"
                aria-label="Copy support email"
                title={`Copy ${supportEmail}`}
                icon={
                  copiedEmail ? (
                    <CheckCircle2 className="h-[13px] w-[13px] text-macos-green" />
                  ) : (
                    <Copy className="h-[13px] w-[13px]" />
                  )
                }
                onClick={() => void handleCopyEmail(supportEmail)}
              >
                Copy Email
              </MacButton>
            </div>
          }
        />

        <SettingsRow
          icon={<Cpu className="h-[15px] w-[15px]" strokeWidth={1.75} />}
          title="License & Stack"
          description={`${app?.license || "GNU GPL v3.0+"} · ${app?.engine || "Tauri 2, React, and Python GNOME Engine"}`}
        />
      </GroupedList>
    </div>
  );
}
