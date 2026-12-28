import { expect, test } from "@playwright/test";

test("registration associates backend validation feedback with its field", async ({ page }) => {
  await page.goto("/register");
  const name = page.getByLabel("Full name");
  const email = page.getByLabel("Email address");
  await name.fill("   ");
  await email.fill("synthetic-registration@example.invalid");
  await page.getByLabel("Password", { exact: true }).fill("synthetic-password");
  const submit = page.getByRole("button", { name: "Create account" });
  await submit.click();
  await expect(name).toHaveAttribute("aria-invalid", "true");
  await expect(name).toHaveAccessibleDescription("Enter a full name of 1 to 200 characters.");
  await name.fill("Synthetic Learner");
  await email.fill("synthetic-registration@invalid");
  await submit.click();
  await expect(email).toHaveAttribute("aria-invalid", "true");
  await expect(email).toHaveAccessibleDescription("Enter a valid email address.");
});

test("authentication layouts fit the requested screen sizes", async ({ page }, testInfo) => {
  for (const [width, height] of [[1920, 1080], [1440, 900], [1366, 768], [768, 1024], [390, 844]]) {
    await page.setViewportSize({ width, height });
    for (const [mode, title] of [["login", "Welcome back"], ["register", "Create your account"]]) {
      await page.goto(mode === "login" ? "/" : "/register");
      await expect(page.getByRole("heading", { name: title })).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      const intro = await page.getByRole("region", { name: "Bridge the gap between learning and working." }).boundingBox();
      const panel = await page.getByRole("region", { name: title }).boundingBox();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      if (width >= 768) {
        expect(intro).toMatchObject({ x: 0, y: 0, width: width / 2, height });
        expect(panel).toMatchObject({ x: width / 2, y: 0, width: width / 2, height });
      } else {
        expect(intro).toMatchObject({ x: 0, width });
        expect(panel).toMatchObject({ x: 0, y: intro.height, width });
        await expect(page.getByRole("button", { name: mode === "login" ? "Sign in" : "Create account" })).toBeInViewport();
      }
      if (width === 1440 || width === 390) {
        await page.screenshot({
          path: testInfo.outputPath(`${mode}-${width === 390 ? "mobile" : "desktop"}.png`),
          fullPage: true,
        });
      }
    }
  }
});

test("navigation, form controls and real account requests integrate with onboarding", async ({ page }) => {
  const email = `auth-browser-${Date.now()}@example.invalid`;
  const password = "fixture-password-1234";
  await page.goto("/");
  const switcher = page.getByRole("group", { name: "Authentication view" });
  const emailInput = page.getByLabel("Email address");
  const passwordInput = page.getByLabel("Password", { exact: true });
  const signIn = page.getByRole("button", { name: "Sign in", exact: true });
  const createAccount = page.getByRole("button", { name: "Create account" });
  const alert = page.getByRole("alert");

  await page.keyboard.press("Tab");
  await expect(switcher.getByRole("link", { name: "Log in" })).toBeFocused();
  expect(await page.locator(":focus-visible").evaluate(element => getComputedStyle(element).outlineWidth)).toBe("2px");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/register$/);
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeFocused();
  await page.reload();
  await expect(page.getByLabel("Full name")).toBeVisible();
  await page.goBack();
  await expect(signIn).toBeVisible();
  await page.goForward();
  await expect(createAccount).toBeVisible();
  await page.getByRole("link", { name: "Log in" }).last().click();
  await expect(page).toHaveURL(/\/login$/);
  await signIn.click();
  await expect(emailInput).toBeFocused();
  expect(await emailInput.evaluate(input => input.validity.valueMissing)).toBe(true);

  await emailInput.fill(email);
  await passwordInput.fill(password);
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(passwordInput).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Hide password" }).click();
  await expect(passwordInput).toHaveAttribute("type", "password");

  let attempts = 0;
  let release;
  const hold = new Promise(resolve => { release = resolve; });
  const loginEndpoint = "**/api/auth/login";
  await page.route(loginEndpoint, async route => {
    attempts++;
    await hold;
    await route.continue();
  });
  try {
    await signIn.click();
    const pending = page.getByRole("button", { name: "Signing in…" });
    await expect(pending).toBeDisabled();
    await passwordInput.press("Enter");
  } finally {
    release();
  }
  await expect(alert).toHaveText("Invalid email or password");
  await expect(signIn).toBeEnabled();
  expect(attempts).toBe(1);
  await page.unroute(loginEndpoint);

  await page.getByRole("link", { name: "Register" }).last().click();
  const fillRegistration = async () => {
    await page.getByLabel("Full name").fill("Browser Authentication Student");
    await emailInput.fill(email);
    await passwordInput.fill(password);
  };
  await fillRegistration();
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(passwordInput).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Hide password" }).click();
  await createAccount.click();
  const onboarding = page.getByRole("heading", { name: "Student profile", exact: true });
  await expect(onboarding).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/register");
  await expect(onboarding).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
  const otherTab = await page.context().newPage();
  await otherTab.goto("/");
  await expect(otherTab.getByRole("heading", { name: "Student profile", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(otherTab.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  await otherTab.close();
  await page.goto("/dashboard");
  await expect(signIn).toBeVisible();
  await expect(page).toHaveURL(/\/$/);

  await page.goto("/register");
  await fillRegistration();
  await createAccount.click();
  await expect(alert).toHaveText("An account with this email already exists");
  await page.goto("/login");
  await emailInput.fill(email);
  await passwordInput.fill(password);
  await signIn.click();
  await expect(onboarding).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
  await page.reload();
  await expect(onboarding).toBeVisible();
  const reopened = await page.context().browser().newContext({ storageState: await page.context().storageState() });
  try {
    const freshPage = await reopened.newPage();
    await freshPage.goto(page.url());
    await expect(freshPage.getByRole("heading", { name: "Student profile", exact: true })).toBeVisible();
  } finally {
    await reopened.close();
  }
});
