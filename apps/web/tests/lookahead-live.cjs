const { chromium } = require("playwright"),
  assert = require("node:assert/strict");
(async () => {
  const b = await chromium.launch({ channel: "chrome" });
  const ctx = await b.newContext(),
    base = "http://127.0.0.1:3000";
  async function api(path, method = "GET", data) {
    const r = await ctx.request.fetch(base + "/api/v1/" + path, {
      method,
      data,
      headers: { Origin: base, "X-PaperFlow": "1" },
    });
    if (!r.ok()) throw Error(path + " " + r.status() + " " + (await r.text()));
    return r.json();
  }
  let registered = false;
  try {
    const { ai, name } = await api("profile");
    assert(!name && ai.localModel);
    await api("auth/register", "POST", {
      email: "lookahead-" + Date.now() + "@example.org",
      password: require("crypto").randomUUID(),
    });
    registered = true;
    const ids =
      process.argv.length > 2
        ? process.argv.slice(2)
        : ["2612.23037", "2612.23862", "2609.09166", "2204.08414"];
    for (const p of await api("papers/compare", "POST", ids)) {
      await api("interactions", "POST", { kind: "bookmark", target: p.id });
      await api("interactions", "POST", {
        kind: "follow",
        target: p.authors[0],
      });
    }
    await api("profile/ai", "PUT", {
      provider: "ollama",
      model: ai.localModel,
      daily: 4,
      automatic: true,
    });
    const page = await ctx.newPage(),
      start = Date.now(),
      rows = {},
      posts = new Set();
    let feed = [];
    const time = () => Math.round((Date.now() - start) / 1000);
    page.on("pageerror", (e) => console.log(e.message));
    page.on("response", async (r) => {
      const u = new URL(r.url()),
        id = u.searchParams.get("id");
      if (!r.ok()) console.log(u.pathname, r.status());
      try {
        if (u.pathname.includes("/feed/") && !feed.length) {
          feed = (await r.json()).items.slice(0, 4).map((p) => p.id);
          console.log("feed", feed);
        }
        if (!id) return;
        const row = (rows[id] ??= {});
        if (u.pathname.endsWith("/reading")) {
          if (
            r.request().method() === "POST" &&
            u.searchParams.get("automatic") === "true"
          )
            posts.add(id);
          const a = await r.json();
          if (a.status !== row.status) {
            row.status = a.status;
            if (a.analysis) {
              row.sections = Object.keys(a.analysis.claims).filter(
                (k) => a.analysis.claims[k].length,
              );
              row.ready = time();
            }
            console.log(
              time(),
              id,
              row.status,
              a.error || row.sections?.join(",") || "",
            );
          }
        }
        if (u.pathname.endsWith("/figure")) {
          if (r.headers()["content-type"]?.startsWith("image/")) {
            const buf = await r.body();
            if (buf.toString("ascii", 1, 4) === "PNG") {
              row.bytes = buf.length;
              row.imageAt = time();
              console.log(time(), id, "png", row.bytes);
            }
          } else {
            const f = await r.json();
            row.page = f.page;
            console.log(time(), id, "figure", f.page, Object.keys(f).join(","));
          }
        }
      } catch (e) {
        console.log(e.message);
      }
    });
    await page.addInitScript(() => {
      window.didScroll = false;
      document.addEventListener(
        "scroll",
        (e) => {
          if (e.target.matches?.(".scroll") && e.target.scrollTop)
            window.didScroll = true;
        },
        true,
      );
    });
    await page.goto(base);
    while (time() < 960) {
      await page.waitForTimeout(1500);
      if (
        feed.length === 4 &&
        feed.every((id) => ["failed", "ready"].includes(rows[id]?.status))
      ) {
        await page.waitForTimeout(2500);
        break;
      }
      if (Object.values(rows).some((row) => row.status === "failed")) break;
      if (!posts.size && time() > 45) break;
    }
    const state = await page.evaluate(() => [
      window.didScroll,
      document.querySelector(".scroll")?.scrollTop,
    ]);
    const usage = (await api("profile")).ai;
    console.log(
      JSON.stringify({ feed, rows, state, posts: [...posts], usage }),
    );
    assert.deepEqual(state, [false, 0]);
    assert.equal(feed.length, 4);
    assert.equal(usage.calls, 4);
    for (const id of feed.slice(1))
      assert(
        posts.has(id) &&
          rows[id].sections?.includes("method") &&
          rows[id].bytes &&
          rows[id].page,
        id,
      );
    console.log("PASS");
  } finally {
    try {
      if (registered) await api("profile?delete=true", "DELETE");
    } finally {
      await b.close();
    }
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
