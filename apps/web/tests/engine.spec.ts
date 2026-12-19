import { test, expect } from "@playwright/test";
test("archive import and source evidence", async ({ page }) => {
  await page.goto("/");
  await page.locator("nav button").nth(2).click();
  await page
    .getByPlaceholder("Search papers, ideas, authors…")
    .fill("https://arxiv.org/abs/2305.14314");
  await page.getByRole("button", { name: "Search papers" }).click();
  const current = page.locator("section[aria-hidden=false]");
  await expect(current.locator("img")).toBeVisible();
  await current.getByLabel("Expand figure").click();
  await expect(page.getByRole("dialog").getByRole("link")).toHaveAttribute(
    "href",
    /2305.14314v1#page=3/,
  );
  await page.keyboard.press("Escape");
  await current.getByText("Deep dive").click();
  await page.getByText("Connect your key for AI analysis").click();
  await expect(page.getByText("Sign in to unlock AI settings")).toBeVisible();
});
test("private automatic analysis and page citation", async ({ page }) => {
  let calls = 0;
  await page.route("**/api/v1/profile", (route) =>
    route.fulfill({
      json: {
        name: "test",
        prefs: {},
        state: {},
        providers: [],
        ai: {
          automatic: true,
          configured: true,
          calls: 0,
          daily: 5,
          tokens: 0,
          model: "test",
          provider: "openai",
        },
      },
    }),
  );
  await page.route("**/api/v1/reading?*", (route) => {
    if (route.request().method() === "POST") calls++;
    return route.fulfill({
      json: calls
        ? {
            status: "ready",
            analysis: {
              scope: "PDF excerpts",
              model: "test",
              new: "Fixture contribution",
              tags: [],
              steps: [],
              claims: {
                innovation: [
                  {
                    text: "Fixture contribution",
                    quote: "Fixture passage",
                    source: "3",
                  },
                ],
              },
            },
          }
        : { status: "idle" },
    });
  });
  await page.goto("/");
  await page
    .locator("section[aria-hidden=false]")
    .getByText("Deep dive")
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.getByText("Evidence · Page 3").click();
  await expect(dialog.getByText("Fixture passage")).toBeVisible();
  await expect(dialog.getByText("Check source")).toHaveAttribute(
    "href",
    /#page=3/,
  );
  expect(calls).toEqual(1);
});
