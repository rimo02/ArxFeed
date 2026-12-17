const { chromium } = require("playwright"),
  assert = require("node:assert/strict");
(async () => {
  const b = await chromium.launch({ channel: "chrome" });
  try {
    let first;
    for (const width of [1366, 390]) {
      const ctx = await b.newContext({
        viewport: { width, height: 844 },
        reducedMotion: "reduce",
        baseURL: "http://127.0.0.1:3000",
      });
      const page = await ctx.newPage();
      page.setDefaultTimeout(12000);
      let paid = 0;
      page.on("request", (r) => {
        if (r.method() === "POST" && /\/(reading|ask)\b/.test(r.url())) paid++;
      });
      page.on("pageerror", (e) => console.log(e.message));
      const result = page.waitForResponse((r) =>
        r.url().includes("/feed/for-you"),
      );
      await page.goto("/");
      const data = await (await result).json();
      assert(
        data.guestEdition && data.items.length === 8 && data.next === null,
      );
      if (first) assert.deepEqual(data.items, first);
      first = data.items;
      const active = page.locator('section[aria-hidden="false"] h1');
      for (const d of data.items) {
        await active
          .getByText(d.title, { exact: true })
          .or(
            page
              .locator('section[aria-hidden="false"] h1')
              .filter({ hasText: d.title }),
          )
          .first()
          .waitFor();
        await page.keyboard.press("ArrowDown");
      }
      await page
        .getByRole("button", { name: "Sign in to continue", exact: true })
        .click();
      await page.getByPlaceholder("Email", { exact: true }).waitFor();
      assert.equal(paid, 0);
      console.log(
        width,
        data.guestEdition,
        data.items.length,
        "papers, sign-in visible, zero AI requests",
      );
      await ctx.close();
    }
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
