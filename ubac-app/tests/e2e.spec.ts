import { expect, test, type Page } from "@playwright/test";
import path from "path";
import fs from "fs";

const RPC_URL = process.env.UBAC_TEST_RPC_URL || "http://127.0.0.1:47829/rpc";
const SHOTS_DIR =
  process.env.UBAC_SHOTS_DIR ||
  "/home/uzairserver/.gemini/antigravity/brain/94db81c1-c6a0-4da5-955a-8f80391ded80/screenshots";

fs.mkdirSync(SHOTS_DIR, { recursive: true });

async function rpc(method: string, params: Record<string, unknown> = {}) {
  const res = await fetch(RPC_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id: `pw-${Date.now()}`, method, params }),
  });
  return res.json();
}

async function openAt(page: Page, view: string, rpcUrl = RPC_URL) {
  await page.addInitScript((url: string) => {
    (window as unknown as { __UBAC_RPC_URL__?: string }).__UBAC_RPC_URL__ = url;
  }, rpcUrl);
  await page.goto(`/?view=${view}&rpc=${encodeURIComponent(rpcUrl)}`);
  await page.waitForLoadState("domcontentloaded");
}

function shot(name: string) {
  return path.join(SHOTS_DIR, name);
}

test("1. Setup Assistant (680x540) -> first-time apply triggers auto-logout -> stage get_started", async ({
  page,
}) => {
  await page.setViewportSize({ width: 680, height: 540 });
  await rpc("onboarding.reset");
  await rpc("appearance.setColorScheme", { scheme: "prefer-dark" });
  await rpc("appearance.setAccentColor", { accent: "blue" });

  let logoutCalls = 0;
  await page.addInitScript(() => {
    (window as unknown as { __UBAC_LOGOUT_COUNT__?: number }).__UBAC_LOGOUT_COUNT__ = 0;
    (window as unknown as { __UBAC_LOGOUT_HOOK__?: () => void }).__UBAC_LOGOUT_HOOK__ = () => {
      const w = window as unknown as { __UBAC_LOGOUT_COUNT__?: number };
      w.__UBAC_LOGOUT_COUNT__ = (w.__UBAC_LOGOUT_COUNT__ || 0) + 1;
    };
  });

  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));

  await openAt(page, "wizard");
  await expect(page.getByRole("heading", { name: "Welcome to Ubac" })).toBeVisible();
  await page.waitForTimeout(350);
  await page.screenshot({ path: shot("01_setup_assistant_dark.png") });

  await page.getByRole("button", { name: /Set Up My Mac Experience/i }).click();
  await expect(page.getByText("Saving a backup", { exact: true })).toBeVisible();

  await page.waitForFunction(
    () => (window as unknown as { __UBAC_LOGOUT_COUNT__?: number }).__UBAC_LOGOUT_COUNT__ === 1,
    { timeout: 25_000 },
  );
  logoutCalls = await page.evaluate(
    () => (window as unknown as { __UBAC_LOGOUT_COUNT__?: number }).__UBAC_LOGOUT_COUNT__ || 0,
  );
  expect(logoutCalls).toBe(1);

  const bootAfter = await rpc("app.bootstrap");
  expect(bootAfter.result.stage).toBe("get_started");
  expect(errors).toEqual([]);
});

test("2. Post-login Ubac 1.0 Welcome Popup -> Continue opens Home without logout", async ({
  page,
}) => {
  await page.setViewportSize({ width: 680, height: 540 });
  await page.addInitScript(() => {
    (window as unknown as { __UBAC_LOGOUT_COUNT__?: number }).__UBAC_LOGOUT_COUNT__ = 0;
    (window as unknown as { __UBAC_LOGOUT_HOOK__?: () => void }).__UBAC_LOGOUT_HOOK__ = () => {
      const w = window as unknown as { __UBAC_LOGOUT_COUNT__?: number };
      w.__UBAC_LOGOUT_COUNT__ = (w.__UBAC_LOGOUT_COUNT__ || 0) + 1;
    };
  });

  await openAt(page, "get_started");
  await expect(page.getByText("Ubac", { exact: true })).toBeVisible();
  await expect(page.getByText("1.0", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue" })).toBeVisible();
  await page.waitForTimeout(1100);
  await page.screenshot({ path: shot("02_ubac_1_0_welcome_popup.png") });

  await page.setViewportSize({ width: 1080, height: 720 });
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Appearance" })).toBeVisible();
  await page.waitForTimeout(400);

  const logoutCount = await page.evaluate(
    () => (window as unknown as { __UBAC_LOGOUT_COUNT__?: number }).__UBAC_LOGOUT_COUNT__ || 0,
  );
  expect(logoutCount).toBe(0);

  const bootAfter = await rpc("app.bootstrap");
  expect(bootAfter.result.stage).toBe("dashboard");
  await page.screenshot({ path: shot("03_appearance_dark_1x.png") });
});

test("3. Appearance Light/Dark/2x & Wallpaper Gallery Sheet", async ({ browser }) => {
  const ctx = await browser.newContext({
    viewport: { width: 1080, height: 720 },
    deviceScaleFactor: 2,
  });
  const page = await ctx.newPage();
  await openAt(page, "dashboard");
  await expect(page.getByRole("heading", { name: "Appearance" })).toBeVisible();
  await page.waitForTimeout(350);

  // Switch to Light mode via miniature desktop preview card
  await page.getByRole("radio", { name: /^Light$/i }).click();
  await page.waitForTimeout(400);
  await page.screenshot({ path: shot("04_appearance_light_2x.png") });

  // Open Wallpaper Gallery Sheet
  await page.getByRole("button", { name: /Open Gallery/i }).click();
  await page.waitForTimeout(400);
  await page.screenshot({ path: shot("05_wallpaper_gallery_sheet_light.png") });
  await page.keyboard.press("Escape");
  await page.waitForTimeout(250);

  // Switch back to Dark for following tests
  await page.getByRole("radio", { name: /^Dark$/i }).click();
  await page.waitForTimeout(300);

  // Verify zero horizontal overflow
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflow).toBe(false);
  await ctx.close();
});

test("4. Typography & Emoji Studio: live per-item font & emoji menu previews + draft-before-apply", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1080, height: 720 });
  await rpc("appearance.setColorScheme", { scheme: "prefer-dark" });
  await openAt(page, "dashboard");
  await page.getByRole("button", { name: /Typography & Emojis/i }).click();
  await expect(page.getByRole("heading", { name: "Typography & Emojis" })).toBeVisible();
  await page.waitForTimeout(600);
  await page.screenshot({ path: shot("06_typography_stage_dark.png") });

  // Open System Interface Font preview menu and verify DISTINCT font-family styles per option
  const sysFontBtn = page.getByRole("button", { name: /System Interface Font/i }).first();
  await sysFontBtn.click();
  await page.waitForTimeout(700);
  const distinctFamilies = await page.evaluate(() => {
    const items = Array.from(document.querySelectorAll('[role="listbox"] [data-font-family]'));
    return items.slice(0, 12).map((el) => ({
      name: el.getAttribute("data-font-family"),
      css: getComputedStyle(el).fontFamily,
    }));
  });
  expect(distinctFamilies.length).toBeGreaterThanOrEqual(4);
  const uniqueCss = new Set(distinctFamilies.map((d) => d.css));
  expect(uniqueCss.size).toBeGreaterThanOrEqual(3);
  await page.screenshot({ path: shot("07_font_menu_open_live_preview.png") });

  // Pick a different font and verify draft bar appears WITHOUT mutating OS yet
  await page.locator('[role="listbox"] [role="option"][aria-selected="false"]').first().click();
  await page.waitForTimeout(300);
  await expect(page.getByText(/Unsaved|Previewing Draft/i).first()).toBeVisible();

  // Open Emoji Style preview menu
  const emojiBtn = page.getByRole("button", { name: /Emoji Style/i }).first();
  await emojiBtn.click();
  await page.waitForTimeout(400);
  await page.screenshot({ path: shot("08_emoji_menu_open_live_preview.png") });
  await page.keyboard.press("Escape");

  // Discard draft cleanly
  await page.getByRole("button", { name: /^Discard$/i }).click();
  await page.waitForTimeout(250);
});

test("5. Desktop Features, Speed, Backups, Storybook & Reduced Motion", async ({ browser }) => {
  const ctx = await browser.newContext({
    viewport: { width: 1080, height: 720 },
    reducedMotion: "reduce",
  });
  const page = await ctx.newPage();
  await openAt(page, "dashboard");
  await expect(page.getByRole("heading", { name: "Appearance" })).toBeVisible();

  await page.keyboard.press("Control+3");
  await expect(page.getByRole("heading", { name: "Desktop Features" }).first()).toBeVisible();
  await page.waitForTimeout(300);
  await page.screenshot({ path: shot("09_desktop_features_dark.png") });

  await page.keyboard.press("Control+4");
  await expect(page.getByRole("heading", { name: "Speed & Smoothness" }).first()).toBeVisible();
  await page.waitForTimeout(250);
  await page.screenshot({ path: shot("10_speed_smoothness_dark.png") });

  await page.keyboard.press("Control+5");
  await expect(page.getByRole("heading", { name: "Backups" }).first()).toBeVisible();
  await page.waitForTimeout(250);
  await page.screenshot({ path: shot("11_backups_dark.png") });

  await page.keyboard.press("Control+6");
  await expect(page.getByRole("heading", { name: "About" }).first()).toBeVisible();
  await expect(page.getByText(/Muhammad Uzair/i)).toBeVisible();
  await expect(page.getByText(/iuztech@proton\.me/i)).toBeVisible();
  await expect(page.getByRole("button", { name: /Check for Updates/i })).toBeVisible();
  await page.waitForTimeout(300);
  await page.screenshot({ path: shot("12_about_dark.png") });

  // Open fullscreen Design System Storybook
  await page.getByRole("button", { name: "Design System" }).click();
  await expect(page.getByRole("heading", { name: "Ubac Component Language" })).toBeVisible();
  await page.waitForTimeout(200);
  await page.screenshot({ path: shot("13_storybook_reduced_motion.png") });
  await ctx.close();
});
