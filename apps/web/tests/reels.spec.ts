import { test, expect } from "@playwright/test";
test("discovery and library", async ({ page }, info) => {
  page.on("pageerror", (e) => console.error(e));
  await page.goto("/");
  const active = page.locator("section[aria-hidden=false]");
  await expect(active.locator("h1")).toHaveText(
    "QLoRA: Efficient Finetuning of Quantized LLMs",
    {
      timeout: 30000,
    },
  );
  await expect(active.locator("img")).toBeVisible();
  await page.screenshot({ path: "../../" + info.project.name + ".png" });
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("status")).toHaveText("Saved to Library");
  await page.keyboard.press("ArrowDown");
  await expect(active.locator("h1")).not.toHaveText(
    "QLoRA: Efficient Finetuning of Quantized LLMs",
  );
  await expect
    .poll(() =>
      page
        .locator(".scroll")
        .evaluate((el) => Math.abs(el.scrollTop - el.clientHeight)),
    )
    .toBeLessThan(1);
  await active.getByText("Deep dive").click();
  await expect(
    page.getByText(/Original abstract|Editorial overview/),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await page.reload();
  await page.locator("nav button").nth(4).click();
  await expect(page.getByRole("dialog")).toContainText(
    "QLoRA: Efficient Finetuning of Quantized LLMs",
  );
  await page.keyboard.press("Escape");
  await page.locator("nav button").nth(2).click();
  await page.getByPlaceholder("Search papers, ideas, authors…").fill("LoRA");
  await page.getByPlaceholder("Author", { exact: true }).fill("Edward J. Hu");
  await page.getByRole("button", { name: "Search papers" }).click();
  await expect(active.locator("h1")).toContainText("LoRA");
});
test("math story, proof source, and topic following", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Math", exact: true }).click();
  const active = page.locator("section[aria-hidden=false]");
  await expect(page.locator(".story")).toContainText("Math");
  await expect(active.locator("h1")).toBeVisible();
  await page.goto("/?paper=schanuel");
  await expect(active.locator("h1")).toContainText("Schanuel");
  await active.getByText("Deep dive").click();
  await expect(
    page.getByRole("link", { name: /MIT verification/ }),
  ).toHaveAttribute("href", /math.mit.edu/);
  await page.getByRole("button", { name: "Mathematics" }).click();
  await expect(page.locator(".katex")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "More actions" }).click();
  await page
    .getByRole("button", { name: "Follow", exact: true })
    .first()
    .click();
  await expect(page.getByRole("dialog").getByText("Following")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Following", exact: true }).click();
  await expect(active.locator("h1")).toContainText("Schanuel");
});
