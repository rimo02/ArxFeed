"use client";
import taxonomy from "./subjects.json";
import { Bot, GitBranch, ArrowUpRight as SignInArrow } from "lucide-react";
import { PaperChat } from "./research";
import { useEffect, useRef, useState } from "react";
import {
  QueryClient,
  QueryClientProvider,
  useInfiniteQuery,
  useQuery,
} from "@tanstack/react-query";
import { create } from "zustand";
import { motion, useReducedMotion } from "framer-motion";
import {
  Home,
  Compass,
  Search,
  Network,
  Bookmark,
  UserRound,
  Settings,
  Sun,
  Moon,
  SlidersHorizontal,
  ChevronDown,
  ChevronUp,
  ChevronRight,
  ArrowUpRight,
  Heart,
  Share2,
  Ellipsis,
  Maximize2,
  Sparkles,
  BookOpen,
  Plus,
  X,
  Check,
  Layers,
  FileText,
  ChartNoAxesColumn,
  GitCompare,
  CornerDownRight,
  ArrowRight,
  LogIn,
  Copy,
  BrainCircuit,
  Clock3,
  ExternalLink,
  Atom,
  EyeOff,
  LibraryBig,
} from "lucide-react";
import {
  Credentials,
  Original,
  ReadingButton,
  Evidence,
  useReading,
  useLookahead,
} from "./research";
import { Art } from "./art";
import { Technical, Graph, Comparison } from "./technical";
import { api, date, url, type Paper, type State } from "./api";
const topics = [
  ["AI", "cs.AI"],
  ["Quantum", "quant-ph"],
  ["Physics", "gr-qc"],
  ["Biology", "q-bio"],
  ["Vision", "cs.CV"],
  ["Robotics", "cs.RO"],
  ["Math", "math."],
  ["NLP", "cs.CL"],
];
const modes = [
  "For You",
  "Following",
  "Latest",
  "Trending",
  "Discover",
  "High Potential",
  "Implementable",
];
const navigation = [Home, Compass, Search, Network, LibraryBig, UserRound];
const names = [
  "Home",
  "Explore",
  "Search",
  "Knowledge Graph",
  "Library",
  "Profile",
];
const client = new QueryClient({
  defaultOptions: {
    queries: { refetchOnWindowFocus: false, retry: 1, staleTime: Infinity },
  },
});
const useUI = create<{ panel: string; show: (s: string) => void }>((set) => ({
  panel: "",
  show: (panel) => set({ panel }),
}));
export default function Page() {
  return (
    <QueryClientProvider client={client}>
      <Feed />
    </QueryClientProvider>
  );
}
function Feed() {
  const { panel, show } = useUI();
  const [mode, setMode] = useState("For You"),
    [filters, setFilters] = useState(""),
    [pos, setPos] = useState(0),
    [dark, setDark] = useState(true),
    [msg, notify] = useState(""),
    [selected, choose] = useState<Paper[]>([]),
    [solo, setSolo] = useState<Paper[]>([]),
    [collection, setCollection] = useState(""),
    [story, setStory] = useState(""),
    [revision, refresh] = useState(0);
  const scroll = useRef<HTMLDivElement>(null),
    timer = useRef<any>(null),
    touch = useRef([0, 0]);
  const toast = (s: string) => {
    notify(s);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => notify(""), 3200);
  };
  const user = useQuery({
    queryKey: ["profile"],
    queryFn: () => api("profile"),
  });
  const st: State = user.data?.state || {};
  const reduceMotion = useReducedMotion();
  const positions = useRef<Record<string, number>>({});
  const [direction, setDirection] = useState(1);
  const [visit, setVisit] = useState(0);
  const newVisit = () => Math.floor(Math.random() * 0x100000000) + 1;
  useEffect(() => { setVisit(newVisit()); }, []);
  const preview = !!user.data?.preview;
  useEffect(() => {
    if (preview && (mode !== "For You" || filters || pos >= 35)) reset();
  }, [preview]);
  const params = new URLSearchParams(filters);
  const live = params.get("remote") === "1";
  const feed = useInfiniteQuery({
    queryKey: ["feed", mode, filters, revision, mode === "For You" && !filters ? visit : 0, mode === "Following" ? Object.keys(st.follow || {}) : null],
    enabled: !!user.data && !solo.length && (mode !== "For You" || !!filters || !!visit) && (!preview || (mode === "For You" && !filters)),
    initialPageParam: { cursor: 0, snapshot: 0, provider: "" },
    retry: false,
    queryFn: ({ pageParam: { cursor, snapshot, provider } }) =>
      live
        ? api("live?cursor=" + cursor + "&provider=" + provider + "&" + filters)
        : api(
            "feed/" +
              mode.toLowerCase().replace(" ", "-") +
              "?cursor=" +
              cursor +
              "&snapshot=" +
              snapshot +
              "&visit=" + (mode === "For You" && !filters ? visit : "") + "&" +
              filters,
          ),
    getNextPageParam: (p) =>
      p.next == null
        ? undefined
        : {
            cursor: p.next,
            snapshot: p.snapshot || 0,
            provider: p.source || "",
          },
  });
  const head = feed.data?.pages[0];
  const latest =
    mode === "Latest" && (!filters || params.has("subjects")) && !solo.length;
  const groups: Record<string, Record<string, string>> = taxonomy;
  const group = params.get("group") || "";
  const sub = params.get("sub") || "";
  function browse(subject: string, code = "") {
    const f = subject
      ? new URLSearchParams({
          group: subject,
          sub: code,
          subjects: code || Object.keys(groups[subject]).join(","),
        }).toString()
      : "";
    reset("Latest", f);
  }
  const freshness = useQuery({
    queryKey: ["freshness"],
    queryFn: () => api("archive"),
    enabled: !!user.data,
    refetchInterval: latest ? 60000 : 300000,
    staleTime: 0,
  });
  const newer =
    latest && freshness.data?.recent?.updated > (head?.snapshot || Infinity);
  const freshFeed = !filters && !solo.length && ["For You", "Latest"].includes(mode) &&
    freshness.data?.newestAdded > (head?.snapshot || Infinity);
  const loaded: Paper[] = solo.length
    ? solo
    : Array.from(
        new Map<string, Paper>(
          (feed.data?.pages.flatMap((d) => d.items) || []).map(
            (item: Paper) => [item.id, item],
          ),
        ).values(),
      );
  const lookahead =
    mode === "For You" &&
    !filters &&
    !solo.length &&
    (!panel || panel === "Deep dive") &&
    user.data?.prefs?.personalized !== false;
  useLookahead(loaded, pos, user.data?.ai, lookahead);
  const reading = useReading(loaded[pos], user.data?.ai, panel, lookahead);
  const papers: Paper[] = loaded.map((d, i) =>
    i === pos && reading.analysis ? { ...d, analysis: reading.analysis } : d,
  );
  const p = papers[pos];
  useEffect(() => {
    if (!p || panel) return;
    let timer: number | undefined;
    function schedule() {
      window.clearTimeout(timer);
      if (document.visibilityState === "visible") {
        timer = window.setTimeout(() => {
          api("views", { paper: p.id }).catch(() => {});
        }, 2000);
      }
    }
    schedule();
    document.addEventListener("visibilitychange", schedule);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", schedule);
    };
  }, [p?.id, panel]);
  const guestEdition =
    !!head?.guestEdition &&
    !solo.length &&
    mode === "For You";
  const atEnd = !solo.length && mode === "For You" && !filters &&
    !!papers.length && !feed.hasNextPage && !feed.isFetchingNextPage;
  const slideCount = papers.length + Number(atEnd);
  useEffect(() => {
    if (!guestEdition) return;
    const rollover = Date.parse(head.guestEdition + "T00:00:00Z") + 86400000;
    const id = setTimeout(
      () => reset("For You"),
      Math.max(60000, rollover - Date.now() + 1000),
    );
    return () => clearTimeout(id);
  }, [guestEdition, head?.guestEdition]);
  const list = Object.keys(st.bookmark || {});
  const saved = useQuery<Paper[]>({
    queryKey: ["saved", list],
    queryFn: () => api("papers/compare", list.slice(0, 100)),
    enabled: panel === "Library",
  });
  const rel = useQuery<Paper[]>({
    queryKey: ["related", p?.id],
    queryFn: () => api("papers/" + p.id.replace("/", "~") + "/related"),
    enabled: !!p && ["Related", "Knowledge Graph", "Compare"].includes(panel),
  });
  const topicData = useQuery({
    queryKey: ["topics"],
    queryFn: () => api("topics"),
  });
  const jump = (i: number) => {
    if (scroll.current)
      scroll.current.scrollTo({
        top: Math.max(0, i) * scroll.current.clientHeight,
        behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "instant"
          : "smooth",
      });
  };
  function reset(m = "For You", f = "", arr: Paper[] = [], s = "") {
    if (preview && (m !== "For You" || f || arr.length)) {
      show("Profile");
      return;
    }
    positions.current = {};
    if (m === "For You" && !f) setVisit(newVisit());
    setMode(m);
    setFilters(f);
    setSolo(arr);
    setStory(s);
    show("");
    setPos(0);
    refresh((x) => x + 1);
    scroll.current?.scrollTo(0, 0);
    history.replaceState(null, "", "/");
  }
  function switchFeed(next: string) {
    if (next === mode || filters || solo.length || !modes.slice(0,3).includes(mode)) {
      reset(next);
      return;
    }
    positions.current[mode] = pos;
    setDirection(modes.indexOf(next) > modes.indexOf(mode) ? 1 : -1);
    setMode(next);
    setStory("");
    setPos(positions.current[next] || 0);
    show("");
  }
  function focus(d: Paper) {
    reset("For You", "", [d, ...papers.filter((x) => x.id !== d.id)]);
  }
  useEffect(() => {
    setDark(localStorage.theme !== "light");
    const q = new URLSearchParams(location.search);
    if (q.has("paper"))
      api("papers/" + encodeURIComponent(q.get("paper")!.replace("/", "~")))
        .then((d) => setSolo([d]))
        .catch((e) => toast(e.message));
    else if (q.has("compare"))
      api("papers/compare", q.get("compare")!.split(","))
        .then((ds) => {
          choose(ds);
          show("Compare");
        })
        .catch((e) => toast(e.message));
    else if (sessionStorage.pf) {
      const a = JSON.parse(sessionStorage.pf);
      setMode(a.mode);
      setFilters(a.filters);
      setPos(a.pos);
    }
    if ("serviceWorker" in navigator)
      navigator.serviceWorker.register("/sw.js").catch(() => {});
  }, []);
  useEffect(() => {
    if (
      !solo.length &&
      feed.hasNextPage &&
      pos >= papers.length - 4 &&
      !feed.isFetchingNextPage
    )
      feed.fetchNextPage();
    if (p && !solo.length)
      sessionStorage.pf = JSON.stringify({ mode, filters, pos });
  }, [pos, papers.length, feed.hasNextPage, mode]);
  useEffect(() => {
    if (p && scroll.current && pos && scroll.current.scrollTop === 0)
      scroll.current.scrollTop = scroll.current.clientHeight * pos;
  }, [!!p, mode]);
  useEffect(() => {
    function keys(e: KeyboardEvent) {
      if (e.key === "Escape") {
        show("");
        return;
      }
      if (
        panel ||
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      )
        return;
      if (["ArrowLeft", "ArrowRight"].includes(e.key) &&
          !(e.target instanceof HTMLSelectElement) && modes.slice(0,3).includes(mode)) {
        e.preventDefault();
        switchFeed(modes[(modes.indexOf(mode)+(e.key === "ArrowRight" ? 1 : 2)) % 3]);
        return;
      }
      if (e.key === "/") {
        e.preventDefault();
        show("Search");
      }
      if (
        ["ArrowDown", "ArrowUp", " "].includes(e.key) &&
        !(e.key === " " && e.target instanceof HTMLButtonElement)
      ) {
        e.preventDefault();
        jump(pos + (e.key === "ArrowUp" ? -1 : 1));
      }
    }
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  }, [panel, pos, mode, filters, solo]);

  async function action(kind: string, target = p?.id, value?: string) {
    if (!target) return;
    try {
      const before = st[kind]?.[target],
        v = value ?? (before ? "" : "1");
      const state = await api("interactions", { kind, target, value: v });
      client.setQueryData(["profile"], (old: any) => ({ ...old, state }));
      if (kind === "follow") {
        positions.current.Following = 0;
        if (mode === "Following") { setPos(0); scroll.current?.scrollTo(0, 0); }
        toast(v ? "Following " + target : "Unfollowed " + target);
      }
      if (kind === "hide" && v) {
        show("");
        jump(pos + 1);
        toast("Hidden from future recommendations");
      }
      if (kind === "bookmark")
        toast(v ? "Saved to Library" : "Removed from Library");
    } catch (e: any) {
      toast(e.message);
    }
  }
  function open(name: string) {
    if (name === "Home") reset();
    else if (name === "Deep dive") {
      show(name);
      action("read", p.id, "1");
    } else show(name);
  }
  const has = (k: string, id = p?.id) => !!st[k]?.[id];
  async function share(compare = false) {
    const u =
      location.origin +
      (compare
        ? "/?compare=" + selected.map((x) => x.id).join(",")
        : "/?paper=" + p.id);
    try {
      if (navigator.share) await navigator.share({ url: u });
      else {
        await navigator.clipboard.writeText(u);
        toast("Link copied");
      }
    } catch (e: any) {
      if (e.name !== "AbortError") prompt("Copy link", u);
    }
  }
  function download(name: string, data: string) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([data]));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 500);
  }
  function toggle() {
    localStorage.theme = dark ? "light" : "dark";
    setDark(!dark);
  }
  const follow = (t: string) => (
    <button className="mini" onClick={() => action("follow", t)}>
      {has("follow", t) ? <Check /> : <Plus />}
      {has("follow", t) ? "Following" : "Follow"}
    </button>
  );
  const cards = (arr: Paper[] = [], compare = false) =>
    arr.map((d) => (
      <button
        key={d.id}
        className="row"
        onClick={() =>
          compare
            ? choose(
                selected.some((x) => x.id === d.id)
                  ? selected.filter((x) => x.id !== d.id)
                  : [...selected, d],
              )
            : focus(d)
        }
      >
        <span>
          {d.title}
          <small>
            {d.categories[0]} · {date(d)}
          </small>
        </span>
        {compare ? (
          selected.some((x) => x.id === d.id) ? (
            <Check />
          ) : (
            <Plus />
          )
        ) : (
          <ChevronRight />
        )}
      </button>
    ));
  const lib =
    saved.data?.filter((x) => !collection || st.list?.[x.id] === collection) ||
    [];
  const button = (Icon: any, name: string, fn: () => void, active = false) => (
    <button
      className={"circle " + (active ? "active" : "")}
      aria-label={name}
      title={name}
      onClick={fn}
    >
      <Icon fill={active ? "currentColor" : "none"} />
    </button>
  );
  const error = (e: any) => toast(e.message);
  return (
    <div className={dark ? "shell" : "shell light"}>
      <aside>
        <button className="brand" onClick={() => reset()}>
          <img src="/mark.svg" alt="" />
          ArxFeed
        </button>
        <button className="catalogPulse" onClick={() => reset("Latest")} title="Browse the latest papers">
          <span />{freshness.data?.indexed?.toLocaleString("en-US") || "…"} papers indexed
        </button>
        <nav>
          {navigation.map((Icon, i) => (
            <button
              key={i}
              aria-label={names[i]}
              className={panel === names[i] || (!panel && !i) ? "active" : ""}
              onClick={() => open(names[i])}
            >
              <Icon />
              <span>{names[i]}</span>
              {i === 2 && <kbd>/</kbd>}
            </button>
          ))}
        </nav>
        <div className="bottom">
          <a href="/privacy.html" style={{fontSize: 13, padding: "0 12px"}}>Privacy</a>
          <button onClick={toggle}>
            {dark ? <Sun /> : <Moon />}
            <span>{dark ? "Light" : "Dark"} mode</span>
          </button>
          <button onClick={() => show("Settings")}>
            <Settings />
            <span>Settings</span>
          </button>
          <button className="login" onClick={() => show("Profile")}>
            <span className="avatar">
              <UserRound />
            </span>
            <span>
              {user.data?.name?.split("@")[0] || "Guest"}
              <small>{user.data?.name ? "View profile" : "Sign in"}</small>
            </span>
            <ChevronRight />
          </button>
        </div>
      </aside>
      <main>
        <header>
          <button className="mobile" onClick={() => reset()}>
            <img src="/mark.svg" width={30} alt="Home" />
          </button>
          {(modes.slice(0, 3).includes(mode)
            ? modes.slice(0, 3)
            : [mode, "For You", "Latest"]
          ).map((m) => (
            <button
              key={m}
              className={m === mode ? "current" : ""}
              aria-pressed={m === mode}
              onClick={() => switchFeed(m)}
            >
              {m}
              {m === mode && <motion.span className="tabSignal" layoutId="current-feed"
                transition={reduceMotion ? { duration: 0 } : { type: "spring", stiffness: 425, damping: 34 }} />}
            </button>
          ))}
          <button
            className="filter"
            aria-label="Feed filters"
            onClick={() => show("Feed filters")}
          >
            <SlidersHorizontal />
          </button>
        </header>
        {mode === "Following" && !solo.length && !filters ? (
          <div className="followStrip">
            <button onClick={() => show("Explore")}><Plus/> Follow topics</button>
            {Object.keys(st.follow || {}).map(t => <button key={t} onClick={() => reset("Latest","category="+encodeURIComponent(t),[],t)}>{t}</button>)}
          </div>
        ) : latest ? (
          <div className="story streamHead">
            <select
              className="subjectPicker"
              aria-label="Subject"
              value={group}
              onChange={(e) => browse(e.target.value)}
            >
              <option value="">All categories</option>
              {Object.keys(groups).map((g) => (
                <option key={g}>{g}</option>
              ))}
            </select>
            {group && (
              <select
                className="subjectPicker"
                aria-label="Subcategory"
                value={sub}
                onChange={(e) => browse(group, e.target.value)}
              >
                <option value="">All subcategories</option>
                {Object.entries(groups[group] || {})
                  .sort((a, b) => a[1].localeCompare(b[1]))
                  .map(([id, name]) => (
                    <option key={id} value={id}>
                      {name} · {id}
                    </option>
                  ))}
              </select>
            )}
            <small>
              {head?.source === "cached"
                ? "Saved feed · retry scheduled"
                : head?.source === "partial" || head?.source === "refreshing"
                  ? "Updating from arXiv…"
                  : head?.updated
                    ? "Updated " +
                      new Date(head.updated * 1000).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })
                    : "Loading…"}
            </small>
            <button className="mini" onClick={() => browse(group, sub)}>
              {newer || freshFeed ? "New papers ↑" : "Refresh"}
            </button>
          </div>
        ) : story || filters || solo.length ? (
          <div className="story">
            <b>
              {story ||
                new URLSearchParams(filters).get("q") ||
                "Selected papers"}
            </b>
            <span>
              {live
                ? head?.source === "local"
                  ? "Cached matches"
                  : head?.source === "OpenAlex"
                    ? "arXiv via OpenAlex"
                    : head?.source || "Searching…"
                : pos + 1 + " / " + papers.length}
            </span>
            <button onClick={() => reset()}>
              <X />
            </button>
            <progress value={pos + 1} max={papers.length || 1} />
          </div>
        ) : (
          <div className="stories">
            {freshFeed && <button onClick={() => reset(mode)}><SignInArrow /> New papers</button>}
            {mode === "For You" &&
              head?.suggestedTopics?.map((code: string, index: number) => {
                const subject = Object.keys(groups).find(
                  (g) => groups[g][code],
                );
                if (!subject) return null;
                const name = groups[subject][code];
                return (
                  <button
                    key={"ai-" + code}
                    title={"Neural recommendation · " + name}
                    onClick={() => browse(subject, code)}
                  >
                    <i>
                      <Art index={index} />
                    </i>
                    ✦ {name.length > 14 ? code : name}
                  </button>
                );
              })}
            {topics.map(([title, key], i) => (
              <button
                key={key}
                onClick={() => reset("Latest", "category=" + key, [], title)}
              >
                <i>
                  <Art index={i} />
                </i>
                {title}
              </button>
            ))}
          </div>
        )}
        <div className="stage" key={mode} data-entry={direction > 0 ? "right" : "left"}>
          {feed.isFetchNextPageError && (
            <button
              className="mini loadPage"
              onClick={() => feed.fetchNextPage()}
            >
              Retry next page
            </button>
          )}
          {feed.isFetchingNextPage && (
            <small className="loadPage">Loading more papers…</small>
          )}
          <div
            className="scroll"
            ref={scroll}
            onScroll={(e) =>
              setPos(
                Math.round(
                  e.currentTarget.scrollTop / e.currentTarget.clientHeight,
                ),
              )
            }
            onTouchStart={(e) => { touch.current = [e.touches[0].clientX, e.touches[0].clientY]; }}
            onTouchEnd={(e) => {
              const dx = touch.current[0] - e.changedTouches[0].clientX;
              const dy = touch.current[1] - e.changedTouches[0].clientY;
              if (Math.abs(dx) < 70 || Math.abs(dx) < Math.abs(dy)*1.7) return;
              const target = modes.slice(0,3)[modes.indexOf(mode)+Math.sign(dx)];
              if (story) jump(pos + Math.sign(dx));
              else if (target && !filters) switchFeed(target);
            }}
          >
            {papers.length > 0 ? (
              <div
                style={{
                  height: slideCount * 100 + "%",
                  position: "relative",
                }}
              >
                {papers.map((d, j) => {
                  if (Math.abs(pos - j) > 3) return null;
                  const a = d.analysis,
                    category = d.categories[0];
                  return (
                    <section
                      key={j}
                      style={{
                        top: (j * 100) / slideCount + "%",
                        height: 100 / slideCount + "%",
                      }}
                      aria-hidden={j !== pos}
                      inert={j !== pos}
                    >
                      <article className={j === pos ? "paperActive" : ""}>
                        <div
                          className="hero originalHero"
                          onClick={() => show("Figure")}
                        >
                          {j === pos && <Original p={d} />}
                          <div className="label">
                            <Atom size={16} />
                            {d.id === "schanuel"
                              ? "Mathematics"
                              : groups[group]?.[category] ||
                                Object.keys(groups).find(
                                  (g) => groups[g][category],
                                ) ||
                                category}{" "}
                            <em>•</em> {category}
                          </div>
                          <button className="expand" aria-label="Expand figure">
                            <Maximize2 />
                          </button>
                        </div>
                        <div className="copy">
                          <div className="paperContext">
                            <span>{mode === "For You" && j < (head?.featuredCount || 0)
                              ? "Daily selection" : mode === "Following" ? d.reason || "Following"
                              : mode === "Latest" ? "Latest · " + category : d.reason || category}</span>
                            <button onClick={() => action("follow",category)} aria-label={(has("follow",category) ? "Unfollow " : "Follow ")+category}>
                              {has("follow",category) ? <Check/> : <Plus/>}{category}
                            </button>
                          </div>
                          <div className="meta">
                            <span>
                              {d.authors[0]}
                              {d.authors.length > 1 ? " et al." : ""}
                            </span>
                            <em>•</em>
                            {date(d)}
                            <em>•</em>
                            <span>
                              <ChartNoAxesColumn />
                              {a?.difficulty || "Unrated"}
                            </span>
                          </div>
                          <h1 onClick={() => open("Deep dive")}>{d.title}</h1>
                          <h3>
                            <Sparkles />
                            {d.withdrawn
                              ? "Withdrawn"
                              : a?.scope === "Excerpts"
                                ? reading.status === "working"
                                  ? "Analyzing…"
                                  : "From the abstract"
                                : a
                                  ? "What’s new"
                                  : reading.status === "working"
                                    ? "Analyzing…"
                                    : "From the abstract"}
                          </h3>
                          <p
                            style={{
                              background: has("highlight", d.id)
                                ? "#96969633"
                                : undefined,
                            }}
                          >
                            {a?.new || d.abstract}
                          </p>
                          <div className="tags">
                            {(a?.tags || d.categories).slice(0, 4).map((t) => (
                              <button
                                key={t}
                                onClick={() =>
                                  reset(
                                    "Latest",
                                    "category=" + encodeURIComponent(t),
                                    [],
                                    t,
                                  )
                                }
                              >
                                {t}
                              </button>
                            ))}
                          </div>
                          <div className="cta">
                            <button
                              className="primary"
                              onClick={() => open("Deep dive")}
                            >
                              <BookOpen />
                              Deep dive
                              <ArrowRight />
                            </button>
                            <a href={url(d)} target="_blank" rel="noreferrer">
                              <FileText />
                              View paper
                              <ArrowUpRight />
                            </a>
                            <button
                              className="source"
                              onClick={() => show("Evidence")}
                            >
                              {a?.scope || "arXiv"} ·{" "}
                              {d.id === "schanuel"
                                ? "Lean"
                                : d.version
                                  ? "v" + d.version
                                  : "OpenAlex"}
                            </button>
                          </div>
                        </div>
                      </article>
                    </section>
                  );
                })}
                {atEnd && (
                  <section
                    className="editionEnd"
                    aria-hidden={pos !== papers.length}
                    inert={pos !== papers.length}
                    style={{
                      top: (100 * papers.length) / slideCount + "%",
                      height: 100 / slideCount + "%",
                    }}
                  >
                    <div>
                      <Sparkles size={38} />
                      <small>
                        FOR YOU · {papers.length}{" "}
                        PAPERS
                      </small>
                      <h1>You’ve reached the end.</h1>
                      <p>You’ve explored this feed. Check the latest arrivals or discover another topic.</p>
                      <button className="primary" onClick={() => reset("Latest")}>Latest papers <ArrowRight /></button>
                      <button className="mini" onClick={() => jump(0)}>
                        Back to the top
                      </button>
                      <small>
                        New papers appear at the top when available.
                      </small>
                    </div>
                  </section>
                )}
              </div>
            ) : (
              mode === "Following" && !feed.isFetching && !feed.error && !user.error && !Object.keys(st.follow || {}).length ? (
                <div className="empty pickTopics">
                  <small>FOLLOWING</small>
                  <h2>What are you curious about?</h2>
                  <p>Pick a field to see its newest papers here.</p>
                  <div>{[["AI","cs.AI"],["Quantum","quant-ph"],["Robotics","cs.RO"],["Vision","cs.CV"],["Language","cs.CL"],["Cosmology","astro-ph.CO"]].map(([title,code], i) =>
                    <button key={code} onClick={() => action("follow",code)}><Art index={i}/><span>{title}<small>{code}</small></span><Plus/></button>)}</div>
                  <button onClick={() => show("Explore")}>Browse all topics <ArrowRight/></button>
                </div>
              ) : <div className="empty">
                {user.error || feed.error
                  ? "Connection failed"
                  : feed.isFetching || user.isLoading
                    ? "Loading papers…"
                    : mode === "Following"
                      ? "Follow a topic or author to start your feed."
                      : mode === "Trending"
                        ? "No recent likes or saves yet."
                        : head?.source === "local"
                          ? "Archive busy. No cached matches."
                          : "No papers found."}
                <button
                  className="primary"
                  onClick={() =>
                    user.error || feed.error
                      ? location.reload()
                      : show("Explore")
                  }
                >
                  {user.error || feed.error ? "Retry" : "Explore topics"}
                </button>
              </div>
            )}
          </div>
          {p && (
            <>
              <div className="rail">
                {!p.withdrawn && p.id !== "schanuel" && (
                  <button
                    className="circle askPaper"
                    aria-label="Ask AI"
                    title="Ask AI about this paper"
                    onClick={() => show("Ask AI")}
                  >
                    <Sparkles size={18} />
                    <span>Ask AI</span>
                  </button>
                )}
                {button(Heart, "Like", () => action("like"), has("like"))}
                {button(
                  Bookmark,
                  "Save",
                  () => action("bookmark"),
                  has("bookmark"),
                )}
                {button(Share2, "Share", () => share())}
                {button(Network, "Related papers", () => show("Related"))}
                {button(Ellipsis, "More actions", () => show("More"))}
              </div>
              <div className="arrows">
                {button(ChevronUp, "Previous paper", () => jump(pos - 1))}
                {button(ChevronDown, "Next paper", () => jump(pos + 1))}
              </div>
            </>
          )}
        </div>
      </main>
      {panel && (
        <div
          className="overlay"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) show("");
          }}
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className={
              "dialog " +
              (["Deep dive", "Compare", "Knowledge Graph", "Figure"].includes(
                panel,
              )
                ? "wide"
                : "")
            }
            key={panel}
          >
            <div className="bar">
              <h2>
                {panel === "Profile" && !user.data?.name
                  ? "Sign in to ArxFeed"
                  : panel}
              </h2>
              <button aria-label="Close" onClick={() => show("")}>
                <X />
              </button>
            </div>
            {["Explore", "Feed filters"].includes(panel) && (
              <>
                <div className="flex flex-wrap gap-2">
                  {modes.map((m) => (
                    <button className="mini" key={m} onClick={() => reset(m)}>
                      {m}
                    </button>
                  ))}
                </div>
                <p>
                  High Potential ranks papers by analysis availability and
                  recency. It does not measure scientific importance.
                </p>
                <h3>Topics</h3>
                {Object.keys(topicData.data || {}).map((t) => (
                  <div className="row" key={t}>
                    <button
                      onClick={() =>
                        reset(
                          "Latest",
                          "category=" + encodeURIComponent(t),
                          [],
                          t,
                        )
                      }
                    >
                      {t}
                    </button>
                    {follow(t)}
                  </div>
                ))}
              </>
            )}

            {panel === "Search" && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new URLSearchParams(
                    new FormData(e.currentTarget) as any,
                  );
                  const query = f.get("q")?.trim() || "";
                  if (
                    query.length >= 2 &&
                    ![
                      "category",
                      "author",
                      "depth",
                      "difficulty",
                      "since",
                    ].some((k) => f.get(k))
                  )
                    f.set("remote", "1");
                  reset("Latest", f.toString());
                }}
              >
                <input
                  autoFocus
                  name="q"
                  aria-label="Search papers"
                  placeholder="Search papers, ideas, authors…"
                  maxLength={180}
                />
                <small>
                  Search across arXiv by keywords, paper ID or URL. If arXiv is
                  busy, keyword searches use OpenAlex’s arXiv index.
                </small>
                <button className="primary">
                  <Search />
                  Search papers
                </button>
                <h3>Filter the local collection</h3>
                <input name="author" placeholder="Author" />
                <input name="category" placeholder="Topic or category" />
                <label>
                  Published or announced since
                  <input type="date" name="since" />
                </label>
                <select name="depth">
                  <option value="">All analysis levels</option>
                  <option>Editorial</option>
                  <option>Abstract</option>
                </select>
                <select name="difficulty">
                  <option value="">Any difficulty</option>
                  <option>Intermediate</option>
                  <option>Advanced</option>
                  <option>Beginner</option>
                </select>
              </form>
            )}
            {panel === "Library" && (
              <>
                <div className="flex flex-wrap gap-2">
                  <button className="mini" onClick={() => setCollection("")}>
                    All saved ({list.length})
                  </button>
                  {Object.keys(st.collection || {}).map((t) => (
                    <button
                      className="mini"
                      key={t}
                      onClick={() => setCollection(t)}
                    >
                      {t}
                    </button>
                  ))}
                  <button
                    className="mini"
                    onClick={() => {
                      let t = prompt("Collection name")?.trim();
                      if (t) action("collection", t, "1");
                    }}
                  >
                    <Plus />
                    Collection
                  </button>
                </div>
                <h3>{collection || "Saved papers"}</h3>
                {cards(lib)}
                {!lib.length && (
                  <p>
                    Use the bookmark button to save research. Organize it from
                    More actions.
                  </p>
                )}
                <div className="flex gap-2 flex-wrap">
                  <button
                    className="mini"
                    onClick={() =>
                      download(
                        "library.bib",
                        lib
                          .map((d) =>
                            d.id === "schanuel"
                              ? "@misc{schanuel, title={Schanuel conjecture}, author={OpenAI}, url={" +
                                url(d) +
                                "}}"
                              : "@misc{arxiv" +
                                d.id +
                                ",\n title={" +
                                d.title +
                                "}, author={" +
                                d.authors.join(" and ") +
                                "}, year={" +
                                d.date.slice(0, 4) +
                                "}, eprint={" +
                                d.id +
                                "}, archivePrefix={arXiv}\n}",
                          )
                          .join("\n"),
                      )
                    }
                  >
                    BibTeX
                  </button>
                  <button
                    className="mini"
                    onClick={() =>
                      download(
                        "notes.md",
                        lib
                          .map(
                            (d) =>
                              "# " +
                              d.title +
                              "\n" +
                              url(d) +
                              "\n" +
                              (st.note?.[d.id] || ""),
                          )
                          .join("\n\n"),
                      )
                    }
                  >
                    Markdown
                  </button>
                  <button
                    className="mini"
                    onClick={() => download("papers.json", JSON.stringify(lib))}
                  >
                    JSON
                  </button>
                </div>
                {Object.keys(st.compare || {}).map((k) => (
                  <button
                    className="row"
                    key={k}
                    onClick={() =>
                      api("papers/compare", k.split(",")).then((ds) => {
                        choose(ds);
                        show("Compare");
                      })
                    }
                  >
                    Comparison · {st.compare[k]}
                  </button>
                ))}
              </>
            )}
            {panel === "Settings" && (
              <Credentials
                ai={user.data?.ai}
                signed={!!user.data?.name}
                login={() => show("Profile")}
              />
            )}
            {["Profile", "Settings"].includes(panel) && (
              <>
                {!user.data?.name && panel === "Profile" ? (
                  <div className="authIntro">
                    Sign in to keep scrolling and save papers. AI usage requires
                    a separate connection in Settings.
                    {" "}<a href="/privacy.html">Privacy policy</a>
                  </div>
                ) : (
                  <>
                    <h3>{user.data?.name || "Guest researcher"}</h3>
                    <p>
                      {Object.keys(st.read || {}).length} papers read ·{" "}
                      {list.length} saved ·{" "}
                      {Object.keys(st.follow || {}).length} following
                    </p>
                  </>
                )}
                {!user.data?.name && panel === "Profile" && (
                  <>
                    <div
                      className="authProviders"
                      aria-label="Sign-in providers"
                    >
                      {["openai", "google", "github"].map((id) => {
                        if (!user.data?.providers?.includes(id)) return null;
                        const label =
                          id === "openai"
                            ? "ChatGPT"
                            : id === "google"
                              ? "Google"
                              : "GitHub";
                        const content = (
                          <>
                            {id === "openai" ? (
                              <Bot size={21} />
                            ) : id === "google" ? (
                              <b aria-hidden="true">G</b>
                            ) : (
                              <GitBranch size={20} />
                            )}
                            <span>Continue with {label}</span>
                          </>
                        );
                        return (
                            <a
                              key={id}
                              className="authProvider"
                              href={"/api/v1/oauth/" + id}
                              onClick={() => { if (preview) sessionStorage.removeItem("pf"); }}
                          >
                            {content}
                            <SignInArrow size={17} />
                          </a>
                        );
                      })}
                    </div>
                    <div className="authDivider">{user.data?.providers?.length ? "or use email" : "Use email"}</div>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        api(
                          "auth/" +
                            (
                              (e.nativeEvent as SubmitEvent)
                                .submitter as HTMLButtonElement
                            ).value,
                          Object.fromEntries(new FormData(e.currentTarget)),
                        )
                          .then(() => {
                            if (preview) sessionStorage.removeItem("pf");
                            location.reload();
                          })
                          .catch(error);
                      }}
                    >
                      <input
                        type="email"
                        required
                        placeholder="Email"
                        name="email"
                      />
                      <input
                        type="password"
                        name="password"
                        placeholder="Password · 10+ characters"
                        minLength={10}
                        required
                      />
                      <div className="flex gap-2">
                        <button value="login" className="primary">
                          Sign in
                        </button>
                        <button value="register" className="mini">
                          Create account
                        </button>
                      </div>
                    </form>
                  </>
                )}
                <button className="row" onClick={toggle}>
                  Switch theme {dark ? <Sun /> : <Moon />}
                </button>
                <button
                  className="row"
                  onClick={() =>
                    api(
                      "profile/preferences",
                      { personalized: user.data?.prefs.personalized === false },
                      "PATCH",
                    ).then(() => location.reload())
                  }
                >
                  Personalization{" "}
                  {user.data?.prefs.personalized === false ? "Off" : "On"}
                </button>
                <button
                  className="row"
                  onClick={() =>
                    api("profile/preferences", { reset: true }, "PATCH").then(
                      () => location.reload(),
                    )
                  }
                >
                  Reset interests and history
                </button>
                <button
                  className="row"
                  onClick={() =>
                    download("profile.json", JSON.stringify(user.data))
                  }
                >
                  Export profile
                </button>
                {user.data?.name && (
                  <button
                    className="row"
                    onClick={() =>
                      api("profile", null, "DELETE").then(() =>
                        location.reload(),
                      )
                    }
                  >
                    Log out
                  </button>
                )}
                <button
                  className="row"
                  onClick={() =>
                    confirm("Permanently delete your account and data?") &&
                    api("profile?delete=true", null, "DELETE").then(() =>
                      location.reload(),
                    )
                  }
                >
                  Delete account and data
                </button>
                {panel === "Profile" && (
                  <button className="row" onClick={() => show("Settings")}>
                    Settings
                  </button>
                )}
                {user.data?.owner && <a className="row" href="/admin">Owner dashboard <ArrowRight /></a>}
              </>
            )}
            {p && (
              <>
                {panel === "Deep dive" &&
                  p.id !== "schanuel" &&
                  !p.withdrawn && (
                    <ReadingButton
                      reading={reading}
                      ai={user.data?.ai}
                      settings={() => show("Settings")}
                    />
                  )}
                {panel === "Deep dive" && (
                  <Technical
                    p={p}
                    follow={follow}
                    related={() => show("Related")}
                  />
                )}
                {panel === "Ask AI" && (
                  <PaperChat
                    key={p.id + p.version}
                    p={p}
                    ai={user.data?.ai}
                    settings={() => show("Settings")}
                  />
                )}
                {panel === "Figure" && <Original expanded p={p} />}
                {panel === "Related" && (
                  <>
                    <p>
                      Shared concepts, authors or categories. These links are
                      inferred.
                    </p>
                    {cards(rel.data)}
                    <button
                      className="mini"
                      onClick={() => show("Knowledge Graph")}
                    >
                      Knowledge Graph
                    </button>
                  </>
                )}
                {panel === "Knowledge Graph" && (
                  <Graph p={p} related={rel.data || []} focus={focus} />
                )}
                {panel === "Compare" && (
                  <>
                    <Comparison papers={selected} />
                    <button className="mini" onClick={() => share(true)}>
                      Share comparison
                    </button>
                    <button
                      className="mini"
                      onClick={() =>
                        action(
                          "compare",
                          selected.map((d) => d.id).join(","),
                          selected.map((d) => d.title).join(" / "),
                        ).then(() => toast("Saved to Library"))
                      }
                    >
                      Save comparison
                    </button>
                    {cards([p, ...(rel.data || [])], true)}
                  </>
                )}
                {panel === "Evidence" && (
                  <>
                    {p.analysis?.claims && <Evidence p={p} />}
                    <h3>
                      {p.analysis?.scope || "Metadata only"} ·{" "}
                      {p.id === "schanuel" ? "Formal proof" : "arXiv preprint"}
                    </h3>
                    <p>
                      {p.analysis?.section || "Analysis pending"}{" "}
                      {p.analysis?.model}
                    </p>
                    <p>{p.abstract}</p>
                    <small>{p.license}</small>
                    <a
                      className="mini"
                      href={url(p)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {p.id === "schanuel"
                        ? "Lean source"
                        : "arXiv " +
                          p.id +
                          (p.version ? "v" + p.version : "")}{" "}
                      ↗
                    </a>
                  </>
                )}
                {panel === "More" && (
                  <>
                    <p>
                      {p.reason || "Selected feed"} · {p.categories.join(", ")}
                    </p>
                    {(p.analysis?.tags || p.categories).map((t) => (
                      <div key={t} className="row">
                        {t}
                        {follow(t)}
                      </div>
                    ))}
                    <button className="row" onClick={() => action("hide")}>
                      <EyeOff />
                      {has("hide") ? "Show again" : "Not interested"}
                    </button>
                    <button
                      className="row"
                      onClick={() => {
                        choose([p]);
                        show("Compare");
                      }}
                    >
                      <GitCompare />
                      Compare papers
                    </button>
                    {["read", "implement", "highlight"].map((k) => (
                      <button key={k} className="row" onClick={() => action(k)}>
                        {k === "read"
                          ? "Mark as read"
                          : k === "implement"
                            ? "Plan to implement"
                            : "Highlight contribution"}
                        {has(k) && <Check />}
                      </button>
                    ))}
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        let data = new FormData(e.currentTarget);
                        await action("bookmark", p.id, "1");
                        await action("note", p.id, String(data.get("note")));
                        let t = String(data.get("name")).trim();
                        if (t) await action("collection", t, "1");
                        await action("list", p.id, t);
                        show("");
                      }}
                    >
                      <textarea
                        placeholder="Personal notes"
                        name="note"
                        defaultValue={st.note?.[p.id]}
                      />
                      <input
                        placeholder="Collection name"
                        list="lists"
                        name="name"
                        defaultValue={st.list?.[p.id]}
                      />
                      <datalist id="lists">
                        {Object.keys(st.collection || {}).map((k) => (
                          <option key={k}>{k}</option>
                        ))}
                      </datalist>
                      <button className="primary">Save to Library</button>
                    </form>
                  </>
                )}
              </>
            )}
            {!p && panel === "Knowledge Graph" && (
              <button onClick={() => reset()}>Open a paper first</button>
            )}
          </motion.div>
        </div>
      )}
      {msg && (
        <div className="toast" role="status">
          {msg}
        </div>
      )}
    </div>
  );
}
