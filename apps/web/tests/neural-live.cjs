const { chromium } = require("playwright"),
  assert = require("node:assert/strict");
(async () => {
  const b = await chromium.launch({ channel: "chrome" }),
    ctx = await b.newContext({ baseURL: "http://127.0.0.1:3000" }),
    p = await ctx.newPage();
  const api = async (path, method = "GET", data) => {
    const r = await ctx.request.fetch("/api/v1/" + path, {
      method,
      data,
      headers: { "X-PaperFlow": "1" },
    });
    assert(r.ok(), path + " " + r.status());
    return r.json();
  };
  try {
    assert(!(await api("profile")).name);
    await api("auth/register", "POST", {
      email: "neural-" + Date.now() + "@example.org",
      password: require("crypto").randomUUID(),
    });
    const before = await api("feed/for-you");
    for (const d of before.items.filter((d) => d.id !== "schanuel").slice(0, 3))
      await api("interactions", "POST", { kind: "like", target: d.id });
    const after = await api("feed/for-you");
    console.log("Suggested", after.suggestedTopics);
    assert(after.suggestedTopics.length);
    await p.goto("/");
    await p.locator('[title^="Neural recommendation"]').first().waitFor();
    await p.getByRole("button", { name: "Latest", exact: true }).click();
    for (const [group, code] of [
      ["Computer Science", "cs.AI"],
      ["Physics", "quant-ph"],
    ]) {
      await p
        .getByLabel("Subject", { exact: true })
        .selectOption({ label: group });
      const result = p.waitForResponse(
        (r) =>
          r.url().includes("/feed/latest") &&
          new URL(r.url()).searchParams.get("sub") === code,
      );
      await p.getByLabel("Subcategory", { exact: true }).selectOption(code);
      const data = await (await result).json();
      console.log(code, data.items.length, data.source);
      assert(
        data.items.length &&
          data.items.every((x) => x.categories.includes(code)),
      );
    }
    console.log("PASS");
  } finally {
    try {
      await api("profile?delete=true", "DELETE");
    } finally {
      await b.close();
    }
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
