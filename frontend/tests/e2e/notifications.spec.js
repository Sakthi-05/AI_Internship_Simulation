import { expect, test } from "@playwright/test";

test("manager workspace displays notifications with push and polling", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("aiwse:auth", JSON.stringify({ studentId: "test", token: "mock" }));
    localStorage.setItem("aiwse:simulation", JSON.stringify({
      studentId: "test", companyId: "company", projectId: "project",
    }));
  });
  const item = (id) => ({
    id, message: "Update " + id, is_read: false,
    notification_type: "task_submitted", created_at: "2020-01-01T00:00:00Z",
  });
  const inbox = [item("old")];
  let socket;
  await page.routeWebSocket("**/ws/companies/**", (ws) => { socket = ws; });
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/notifications")) return route.fulfill({ json: inbox });
    if (path.endsWith("/read")) {
      const entry = inbox.find((n) => path.endsWith("/" + n.id + "/read"));
      entry.is_read = true;
      return route.fulfill({ json: entry });
    }
    return route.fulfill({ json: /timeline|meetings/.test(path) ? [] : { name: "Demo", title: "Example" } });
  });
  await page.goto("/timeline");
  const bell = page.getByRole("button", { name: "Notifications, 1 unread" });
  await bell.click({ timeout: 10000 });
  const popups = page.locator(".notification-popup");
  await expect(popups).toHaveCount(0);
  inbox.unshift(item("one"), item("two"));
  socket.send(JSON.stringify({ type: "notification" }));
  await expect(popups).toHaveCount(2, { timeout: 2500 });
  await popups.filter({ hasText: "Update one" }).getByText("Update one").click();
  await expect(popups).toHaveCount(1);
  await expect(popups).toContainText("Update two");
  await page.getByRole("button", { name: "Dismiss notification" }).click();
  await expect(popups).toHaveCount(0);
  await socket.close();
  await page.setViewportSize({ width: 390, height: 844 });
  inbox.unshift(item("three"));
  await expect(popups).toHaveCount(1, { timeout: 6000 });
  await expect(popups).toContainText("Update three");
  await expect(popups).toBeInViewport();
  await page.reload();
  await expect(page.getByRole("button", { name: "Notifications, 3 unread" })).toBeVisible();
  await expect(popups).toHaveCount(0);
});
