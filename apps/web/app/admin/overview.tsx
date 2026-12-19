"use client";
import { useEffect, useState, useCallback } from "react";
import {
  ArrowLeft,
  RefreshCw,
  Library,
  Users,
  Activity,
  Sparkles,
  Database,
  ArrowUpRight,
  Clock3,
} from "lucide-react";

type Day = {
  day: string;
  added: number;
  active: number;
  views: number;
  papers: number | null;
  summaries: number | null;
  requests: number | null;
  failures: number | null;
  retries: number | null;
  excerpts: number | null;
};
type Metric = "active" | "added" | "views" | "summaries";
type Group = "views" | "likes" | "saves";
type Data = {
  asOf: string;
  indexed: number;
  registered: number;
  newest: string;
  databaseBytes: number | null;
  ping: number;
  firstView: string | null;
  updated: number | null;
  sourceDown: boolean;
  days: Day[];
  popular: Record<Group, { id: string; title: string; count: number }[]>;
  topics: [string, number][];
  runs:
    | {
        id: string;
        status: string;
        start: string;
        end: string | null;
        scheduled: boolean;
      }[]
    | null;
};
const number = (n: number | null) =>
  n == null ? "—" : n.toLocaleString("en-US");
const date = (d: string) =>
  new Date(d).toLocaleDateString("en-GB", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
const clock = (d: string) =>
  new Date(d).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });
const labels = {
  active: "Active readers",
  views: "Paper views",
  added: "Papers added",
  summaries: "Gemini summaries",
};
const groups = { views: "Viewed", likes: "Liked", saves: "Saved" };

export default function Overview() {
  const [data, setData] = useState<Data | null>(null),
    [busy, setBusy] = useState(true),
    [error, setError] = useState(false);
  const [metric, setMetric] = useState<Metric>("added"),
    [range, setRange] = useState(7),
    [focus, setFocus] = useState<number | null>(null);
  const [group, setGroup] = useState<Group>("views");
  const refresh = useCallback(async () => {
    setBusy(true);
    try {
      const r = await fetch("/api/v1/admin/dashboard", {
        cache: "no-store",
        signal: AbortSignal.timeout(30000),
      });
      if ([401, 403].includes(r.status)) {
        setData(null);
        location.replace("/");
        return;
      }
      if (!r.ok) throw Error();
      setData(await r.json());
      setError(false);
    } catch {
      setError(true);
      setData(null);
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    refresh();
    const update = () => {
      if (!document.hidden) refresh();
    };
    const timer = window.setInterval(update, 120000);
    document.addEventListener("visibilitychange", update);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", update);
    };
  }, [refresh]);
  const days = data?.days.slice(-range) || [],
    today = days[days.length - 1],
    selected = days[focus ?? days.length - 1] || today;
  const peak = Math.max(1, ...days.map((d) => d[metric] || 0));
  const gap = (day: Day) =>
    (metric === "active" || metric === "views") &&
    (!data?.firstView || day.day < data.firstView);
  return (
    <div className="owner">
      <div className="ownerWrap">
        <div className="ownerBar">
          <a href="/">
            <img src="/mark.svg" width="34" alt="" />
            ArxFeed
          </a>
          <span>Owner</span>
          <a href="/">
            <ArrowLeft />
            Back to feed
          </a>
        </div>
        <div className="ownerHead">
          <div>
            <small>PRIVATE WORKSPACE</small>
            <h1>Research pulse</h1>
          </div>
          <button disabled={busy} onClick={refresh}>
            <RefreshCw />
            {busy ? "Updating…" : "Refresh"}
          </button>
        </div>
        {error && (
          <p role="alert">
            Dashboard unavailable. Check your connection and try refreshing.
          </p>
        )}
        {!data && busy && (
          <p role="status">Loading activity and worker history…</p>
        )}
        {data && (
          <>
            <p className="stamp">
              Updated {date(data.asOf)}, {clock(data.asOf)} UTC · All dates in
              UTC
            </p>
            <div className="ownerStats">
              <div>
                <Library /> Indexed papers
                <strong>{number(data.indexed)}</strong>
                <small>+{number(today.added)} added today</small>
              </div>
              <div>
                <Users /> Registered users
                <strong>{number(data.registered)}</strong>
                <small>Excludes guest accounts</small>
              </div>
              <div>
                <Activity /> Daily active readers
                <strong>{number(today.active)}</strong>
                <small>{number(today.views)} paper views today</small>
              </div>
              <div>
                <Sparkles /> Gemini coverage
                <strong>
                  {number(today.summaries)} <i>/ {number(today.papers)}</i>
                </strong>
                <small>{number(today.excerpts)} excerpts today</small>
              </div>
            </div>
            <div className="ownerGrid">
              <div className="ownerBox">
                <div className="boxTitle">
                  <h2>Activity</h2>
                  <div className="segments">
                    {[7, 30].map((n) => (
                      <button
                        key={n}
                        aria-pressed={range === n}
                        onClick={() => {
                          setRange(n);
                          setFocus(null);
                        }}
                      >
                        {n}D
                      </button>
                    ))}
                  </div>
                </div>
                <select
                  aria-label="Chart metric"
                  value={metric}
                  onChange={(e) => setMetric(e.target.value as Metric)}
                >
                  {Object.entries(labels).map(([k, v]) => (
                    <option value={k} key={k}>
                      {v}
                    </option>
                  ))}
                </select>
                <p className="point">
                  {date(selected.day)} ·{" "}
                  {gap(selected)
                    ? "No tracking data"
                    : number(selected[metric]) +
                      " " +
                      labels[metric].toLowerCase()}
                </p>
                <div
                  className="ownerChart"
                  aria-label={labels[metric]}
                  onMouseLeave={() => setFocus(null)}
                >
                  {days.map((d, i) => (
                    <button
                      key={d.day}
                      aria-label={
                        date(d.day) +
                        " " +
                        (gap(d) ? "No data" : number(d[metric]))
                      }
                      aria-pressed={selected === d}
                      onMouseEnter={() => setFocus(i)}
                      onFocus={() => setFocus(i)}
                      onClick={() => setFocus(i)}
                    >
                      <span
                        style={{
                          height:
                            Math.max(1, (100 * (d[metric] || 0)) / peak) + "%",
                          opacity: gap(d) || d[metric] == null ? 0.15 : 1,
                        }}
                      />
                    </button>
                  ))}
                </div>
                <div className="axis">
                  <span>{date(days[0].day)}</span>
                  <span>Today</span>
                </div>
                <small>
                  Views count once per reader and paper per day after two
                  seconds on screen. Includes guests.
                </small>
              </div>
              <div className="ownerBox">
                <h2>System health</h2>
                <dl>
                  {[
                    ["API", "Online"],
                    ["Database", data.ping + " ms"],
                    [
                      "PostgreSQL size",
                      data.databaseBytes == null
                        ? "Unavailable"
                        : (data.databaseBytes / 1048576).toFixed(1) + " MiB",
                    ],
                    ["Newest paper", data.newest || "—"],
                    [
                      "arXiv sync",
                      data.sourceDown
                        ? "Retry pending"
                        : data.updated
                          ? date(new Date(data.updated * 1000).toISOString()) +
                            " · " +
                            clock(new Date(data.updated * 1000).toISOString())
                          : "Pending",
                    ],
                    [
                      "Latest execution",
                      data.runs?.[0]?.status || "Unavailable",
                    ],
                  ].map(([k, v]) => (
                    <div key={k}>
                      <dt>{k}</dt>
                      <dd>{v}</dd>
                    </div>
                  ))}
                </dl>
                <small>
                  <Database /> Database time measures a single query.
                </small>
              </div>
              <div className="ownerBox">
                <div className="boxTitle">
                  <h2>Top papers</h2>
                  <div className="segments">
                    {Object.entries(groups).map(([k, v]) => (
                      <button
                        key={k}
                        aria-pressed={group === k}
                        onClick={() => setGroup(k as Group)}
                      >
                        {v}
                      </button>
                    ))}
                  </div>
                </div>
                <small>
                  {group === "views"
                    ? "Daily views since tracking began"
                    : "Current totals across readers"}
                </small>
                {data.popular[group].map((r, i) => (
                  <a
                    className="paperRow"
                    key={r.id}
                    href={"/?paper=" + encodeURIComponent(r.id)}
                  >
                    <em>{i + 1}</em>
                    <span>{r.title}</span>
                    <b>{number(r.count)}</b>
                    <ArrowUpRight />
                  </a>
                ))}
                {!data.popular[group].length && (
                  <p>No activity recorded yet.</p>
                )}
              </div>
              <div className="ownerBox">
                <h2>Trending categories</h2>
                <small>Views over the past seven days</small>
                {data.topics.map(([tag, n]) => (
                  <div className="topicLine" key={tag}>
                    <b>{tag}</b>
                    <span>
                      <i
                        style={{ width: (100 * n) / data.topics[0][1] + "%" }}
                      />
                    </span>
                    {number(n)}
                  </div>
                ))}
                {!data.topics.length && (
                  <p>Categories appear as readers browse.</p>
                )}
              </div>
              <div className="ownerBox wide">
                <h2>Gemini editions</h2>
                <small>
                  Failed requests include attempts that later succeeded. A dash
                  means the metric was unavailable.
                </small>
                <div className="tableScroll">
                  <table>
                    <thead>
                      <tr>
                        {[
                          "Day",
                          "Summaries",
                          "Excerpts",
                          "Requests",
                          "Failed",
                          "Retries",
                        ].map((t) => (
                          <th key={t}>{t}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {days
                        .slice()
                        .reverse()
                        .filter((d) => d.papers != null)
                        .map((d) => (
                          <tr key={d.day}>
                            <td>{date(d.day)}</td>
                            <td>
                              {number(d.summaries)} / {d.papers}
                            </td>
                            <td>{number(d.excerpts)}</td>
                            <td>{number(d.requests)}</td>
                            <td>{number(d.failures)}</td>
                            <td>{number(d.retries)}</td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <div className="ownerBox wide">
                <h2>Worker history</h2>
                <small>
                  <Clock3 /> Japan East · Daily at 00:05 UTC · 45 requests
                  maximum
                </small>
                {!data.runs ? (
                  <p>Azure execution history unavailable.</p>
                ) : !data.runs.length ? (
                  <p>No recent executions.</p>
                ) : (
                  <div className="tableScroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Started</th>
                          <th>Run</th>
                          <th>Task</th>
                          <th>Duration</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.runs.map((r) => (
                          <tr key={r.id}>
                            <td>
                              {date(r.start)} · {clock(r.start)}
                            </td>
                            <td>{r.id.split("-").pop()}</td>
                            <td>
                              {r.scheduled ? "Daily edition" : "Manual task"}
                            </td>
                            <td>
                              {r.end
                                ? Math.round(
                                    (Date.parse(r.end) - Date.parse(r.start)) /
                                      1000,
                                  ) + "s"
                                : "—"}
                            </td>
                            <td>
                              <span className="run" data-status={r.status}>
                                {r.status}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
