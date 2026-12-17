import type { Paper } from "./api";

// Keep the active post first. The window advances with the rendered order, not
// with newly fetched pages, so pagination alone cannot spend another batch.
export function readingWindow(items: Paper[], pos: number) {
  const selected: Paper[] = [];
  let upcoming = 0;
  for (let j = pos; j < items.length && upcoming < 3; j++) {
    const paper = items[j];
    if (paper.id === "schanuel" || paper.withdrawn) continue;
    if (j > pos) upcoming++;
    selected.push(paper);
  }
  return selected;
}

type ReadingState = { status: string; error?: string };
type WindowWork = {
  stopped: () => boolean;
  read: (p: Paper, refresh: boolean) => Promise<ReadingState>;
  start: (p: Paper) => Promise<ReadingState>;
  remaining: () => Promise<number>;
  pause: () => Promise<void>;
};

export async function prepareReadings(
  papers: Paper[],
  left: number,
  work: WindowWork,
) {
  for (const paper of papers) {
    if (work.stopped() || left <= 0) return;
    if (
      !paper.abstract ||
      (paper.analysis?.scope && paper.analysis.scope !== "Excerpts")
    )
      continue;
    let state = await work.read(paper, false);
    if (work.stopped()) return;
    if (state.status === "ready" || state.status === "failed") continue;
    const submitted = state.status === "idle";
    if (submitted) state = await work.start(paper);
    while (state.status === "working" && !work.stopped()) {
      await work.pause();
      if (work.stopped()) return;
      state = await work.read(paper, true);
    }
    if (work.stopped()) return;
    // The server counter includes other tabs and manual submissions. A job
    // already underway when we arrived may have been accounted for already.
    left = Math.min(left - Number(submitted), await work.remaining());
    if (
      state.status === "failed" &&
      state.error?.includes("schema or evidence")
    )
      continue;
    if (state.status !== "ready") return;
  }
}
