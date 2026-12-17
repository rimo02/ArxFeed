import { test, expect } from "@playwright/test";
import { prepareReadings, readingWindow } from "../app/lookahead";
import type { Paper } from "../app/api";

const papers = ["A", "B", "schanuel", "C", "D", "E", "F"].map(
  (id) => ({ id, abstract: "Source", version: 1 }) as Paper,
);
const window = readingWindow(papers, 0);

test("prepare in feed order, skipping cached work and stopping at the daily cap", async () => {
  expect(window.map((p) => p.id)).toEqual(["A", "B", "C", "D"]);
  expect(readingWindow(papers, 2).map((p) => p.id)).toEqual(["C", "D", "E"]);
  const requests: string[] = [];
  await prepareReadings(window, 2, {
    stopped: () => false,
    read: async (p, fresh) => ({
      status: p.id === "B" || fresh ? "ready" : "idle",
    }),
    start: async (p) => {
      requests.push(p.id);
      return { status: "working" };
    },
    remaining: async () => 2,
    pause: async () => {},
  });
  expect(requests).toEqual(["A", "C"]);
});

test("an existing request is reused and an updated server limit wins", async () => {
  let starts = 0;
  await prepareReadings(window, 4, {
    stopped: () => false,
    read: async (_, fresh) => ({ status: fresh ? "ready" : "working" }),
    start: async () => {
      starts++;
      return { status: "working" };
    },
    remaining: async () => 0,
    pause: async () => {},
  });
  expect(starts).toBe(0);
});

test("a changed window, no budget or a failed provider stops new submissions", async () => {
  for (const mode of ["cancel", "empty", "failed"]) {
    let stopped = false,
      starts = 0;
    await prepareReadings(window, mode === "empty" ? 0 : 4, {
      stopped: () => stopped,
      read: async () => {
        stopped = mode === "cancel";
        return { status: "idle" };
      },
      start: async () => {
        starts++;
        return { status: "failed" };
      },
      remaining: async () => 3,
      pause: async () => {},
    });
    expect(starts).toBe(mode === "failed" ? 1 : 0);
  }
});
