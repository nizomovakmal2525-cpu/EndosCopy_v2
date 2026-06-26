import { chromium } from "playwright";
import fs from "node:fs/promises";

const launchOptions = { headless: true };
if (process.platform === "win32") {
  launchOptions.executablePath =
    process.env.PLAYWRIGHT_EXECUTABLE_PATH ||
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
}
const browser = await chromium.launch(launchOptions);

await fs.mkdir("artifacts/ui", { recursive: true });

async function openNavigation(page, mobile) {
  if (!mobile) return;
  await page.getByRole("button", { name: "Navigatsiyani ochish" }).click();
}

async function verifyViewport(name, viewport) {
  const page = await browser.newPage({ viewport });
  const mobile = viewport.width < 720;
  const errors = [];
  page.on("console", (message) => {
    if (message.type() !== "error") return;
    const text = message.text();
    if (text.includes("status of 401 (Unauthorized)")) return;
    errors.push(text);
  });
  page.on("pageerror", (error) => errors.push(error.message));

  await page.goto("http://127.0.0.1:8000", { waitUntil: "networkidle" });
  await page.screenshot({ path: `artifacts/ui/${name}-login.png`, fullPage: true });
  await page.getByLabel("Username").fill("demo_ceo");
  await page.getByLabel("Password").fill("DemoPassword123!");
  await page.getByRole("button", { name: "Kirish" }).click();
  await page.getByRole("heading", { name: "Dashboard" }).waitFor();
  await page.screenshot({ path: `artifacts/ui/${name}-dashboard.png`, fullPage: true });

  await openNavigation(page, mobile);
  await page.getByRole("button", { name: "AI quality" }).click();
  await page.getByRole("heading", { name: "AI quality" }).waitFor();
  await page.screenshot({ path: `artifacts/ui/${name}-quality.png`, fullPage: true });

  await openNavigation(page, mobile);
  await page.getByRole("button", { name: "Sozlamalar" }).click();
  await page.getByRole("heading", { name: "Settings" }).waitFor();
  await page.screenshot({ path: `artifacts/ui/${name}-settings.png`, fullPage: true });

  const bodyOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  if (bodyOverflow) errors.push(`${name}: horizontal page overflow detected`);
  await page.close();
  return errors;
}

const desktopErrors = await verifyViewport("desktop", { width: 1440, height: 900 });
const mobileErrors = await verifyViewport("mobile", { width: 390, height: 844 });
await browser.close();

const errors = [...desktopErrors, ...mobileErrors];
if (errors.length) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log("UI checks passed for desktop and mobile");
