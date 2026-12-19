import { useEffect, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, Paper, url } from "./api";
import { readingWindow, prepareReadings } from "./lookahead";
import { KeyRound, FileSearch, LoaderCircle } from "lucide-react";

type AI = {
  localModel?: string;
  configured: boolean;
  automatic: boolean;
  provider: string;
  model: string;
  calls: number;
  daily: number;
  tokens: number;
};
const plans: Record<string, { name: string; url: string; detail: string }> = {
  openai: {
    name: "OpenAI",
    url: "https://platform.openai.com/settings/organization/billing/overview",
    detail:
      "Use the API organization with your credits. Eligible ChatGPT subscribers can claim API credits separately.",
  },
  gemini: {
    name: "Google Gemini",
    url: "https://aistudio.google.com/usage",
    detail:
      "Free API access depends on the selected model and project. A billing-enabled project may incur charges.",
  },
  anthropic: {
    name: "Claude",
    url: "https://platform.claude.com/settings/billing",
    detail:
      "Use Claude API credits. Claude.ai subscriptions do not grant ArxFeed access to your chat allowance.",
  },
};
function Billing({ provider }: { provider: string }) {
  const plan = plans[provider];
  return plan ? (
    <a
      className="planLink"
      href={plan.url}
      target="_blank"
      rel="noopener noreferrer"
    >
      Manage {plan.name} API plan ↗
    </a>
  ) : null;
}
function Usage({ ai }: { ai: AI }) {
  if (!ai) return null;
  const left = Math.max(0, ai.daily - ai.calls);
  return (
    <section className="usageCard" aria-label="AI usage">
      <strong>
        {ai.configured
          ? left
            ? left + " requests left today"
            : "Daily limit reached"
          : "Free reading"}
      </strong>
      <p>
        {ai.configured
          ? ai.calls +
            " of " +
            ai.daily +
            " ArxFeed requests used · " +
            ai.tokens.toLocaleString() +
            " reported tokens"
          : "Search, scroll and read source excerpts without an API key."}
      </p>
      {ai.configured && (
        <>
          <progress
            aria-label="Daily requests used"
            max={ai.daily}
            value={Math.min(ai.calls, ai.daily)}
          />
          <small>
            {!left
              ? "Change your daily cap below or wait until 00:00 UTC. "
              : "Resets at 00:00 UTC. "}
            Provider limits are separate.
          </small>
        </>
      )}
      <small>
        Sign-in connects your profile. ArxFeed cannot see your subscription
        balance.
      </small>
    </section>
  );
}
export function Credentials({
  ai,
  signed,
  login,
}: {
  ai: AI;
  signed: boolean;
  login: () => void;
}) {
  const [provider, set] = useState(ai?.provider || "openai"),
    [error, fail] = useState("");
  async function update(body?: any) {
    try {
      await api("profile/ai", body, body ? "PUT" : "DELETE");
      sessionStorage.removeItem("pf");
      location.reload();
    } catch (e: any) {
      fail(e.message);
    }
  }
  return (
    <details open className="credentials">
      <summary>
        <KeyRound /> Your AI provider
      </summary>
      {!signed ? (
        <>
          <Usage ai={ai} />
          <button className="mini" onClick={login}>
            Sign in to unlock AI settings
          </button>
        </>
      ) : (
        <>
          <Usage ai={ai} />
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              update({
                provider,
                model: f.get("model"),
                key: f.get("key") || null,
                daily: Number(f.get("daily")),
                automatic: f.has("automatic"),
              });
            }}
          >
            <label>
              Provider
              <select value={provider} onChange={(e) => set(e.target.value)}>
                <option value="openai">OpenAI</option>
                <option value="anthropic">Claude · Anthropic</option>
                <option value="gemini">Google Gemini</option>
                {ai.localModel && (
                  <option value="ollama">
                    Local · {ai.localModel} · No API fees
                  </option>
                )}
              </select>
            </label>
            {plans[provider] && (
              <div className="planDetail">
                <small>{plans[provider].detail}</small>
                <Billing provider={provider} />
              </div>
            )}
            <label>
              Model ID
              <input
                key={provider}
                name="model"
                required
                readOnly={provider === "ollama"}
                defaultValue={
                  provider === "ollama"
                    ? ai.localModel
                    : ai.provider === provider
                      ? ai.model
                      : ""
                }
                placeholder="Enter a model available on your account"
              />
            </label>
            {provider !== "ollama" && (
              <label>
                API key
                <input
                  type="password"
                  name="key"
                  autoComplete="off"
                  required={ai.provider !== provider}
                  placeholder={
                    ai.provider === provider
                      ? "Connected · leave blank to keep"
                      : "Paste your provider key"
                  }
                />
              </label>
            )}
            <label>
              Maximum requests per day
              <input
                type="number"
                name="daily"
                min={1}
                max={500}
                defaultValue={ai.daily}
                required
              />
            </label>
            <label className="switch">
              <input
                name="automatic"
                type="checkbox"
                defaultChecked={ai.configured ? ai.automatic : false}
              />
              Prepare the current paper and the next three in For You.
              Elsewhere, analyze only when opening a deep dive. Existing
              readings are reused.
            </label>
            {provider === "ollama" ? (
              <small>
                Selects exact paper excerpts on the server through Ollama. Each
                generation counts toward your daily request limit. No cloud key
                required.
              </small>
            ) : (
              <small>
                ArxFeed encrypts your key on the server. Paper excerpts go to
                your chosen provider, which bills your account. Failed requests
                can count. Preparing papers you skip can use your daily quota.
                Cached analyses are private and free to reopen.
              </small>
            )}
            <button className="primary">Save AI settings</button>
          </form>
          {ai.configured && (
            <button className="mini" onClick={() => update()}>
              {ai.provider === "ollama"
                ? "Disconnect local model"
                : "Remove key"}
            </button>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </details>
  );
}

const readingKey = (p: Paper | undefined, ai: AI) => [
  "reading",
  p?.id,
  p?.version,
  ai?.provider,
  ai?.model,
];
const readingPath = (p?: Paper) =>
  "reading?id=" + encodeURIComponent(p?.id || "");
function figureOptions(p: Paper) {
  const base =
    "figure?id=" + encodeURIComponent(p.id) + "&version=" + p.version;
  return {
    queryKey: ["figure", p.id, p.version],
    queryFn: () => api(base),
    retry: false,
    imageUrl: "/api/v1/" + base + "&image=true",
  };
}

// The browser already knows the exact ranked order, including page boundaries.
// Only the visible window schedules work. Keys and quota enforcement stay on the API.
export function useLookahead(
  items: Paper[],
  pos: number,
  ai: AI,
  enabled: boolean,
) {
  const client = useQueryClient();
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const sync = () => setVisible(document.visibilityState === "visible");
    sync();
    document.addEventListener("visibilitychange", sync);
    return () => document.removeEventListener("visibilitychange", sync);
  }, []);
  const windowItems = readingWindow(items, pos);
  const signature = JSON.stringify(windowItems.map((d) => [d.id, d.version]));
  const active = !!(visible && enabled && ai?.configured && ai.automatic);
  const exhausted = !!ai && ai.calls >= ai.daily;
  useEffect(() => {
    if (!active || !exhausted) return;
    const now = new Date();
    const reset = new Date(now);
    reset.setUTCHours(24, 0, 1, 0);
    const t = setTimeout(
      () => client.invalidateQueries({ queryKey: ["profile"] }),
      reset.getTime() - now.getTime(),
    );
    return () => clearTimeout(t);
  }, [client, active, exhausted]);
  useEffect(() => {
    if (!active || !windowItems.length) return;
    let stopped = false;
    async function figures() {
      for (const paper of windowItems) {
        if (stopped) return;
        const { imageUrl, ...opts } = figureOptions(paper);
        try {
          const info = await client.fetchQuery(opts);
          if (!stopped && info?.available) {
            const img = new Image();
            img.src = imageUrl;
            await img.decode();
          }
        } catch {
          /* A missing figure never blocks the next paper. */
        }
      }
    }
    const analyses = () =>
      prepareReadings(windowItems, ai.daily - ai.calls, {
        stopped: () => stopped || document.visibilityState !== "visible",
        pause: () => new Promise((resolve) => setTimeout(resolve, 1800)),
        read: (paper, fresh) =>
          client.fetchQuery({
            queryKey: readingKey(paper, ai),
            queryFn: () => api(readingPath(paper)),
            retry: false,
            staleTime: fresh ? 0 : Infinity,
          }),
        start: async (paper) => {
          const result = await api(readingPath(paper) + "&automatic=true", {});
          client.setQueryData(readingKey(paper, ai), result);
          return result;
        },
        remaining: async () => {
          await client.invalidateQueries({ queryKey: ["profile"] });
          const profile = client.getQueryData<{ ai: AI }>(["profile"]);
          return profile?.ai.automatic
            ? profile.ai.daily - profile.ai.calls
            : 0;
        },
      });
    const timer = setTimeout(() => {
      void figures();
      void analyses().catch(() =>
        client.invalidateQueries({ queryKey: ["profile"] }),
      );
    }, 750);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [
    active,
    signature,
    client,
    ai?.provider,
    ai?.model,
    ai?.daily,
    exhausted,
  ]);
}

export function useReading(
  p: Paper | undefined,
  ai: AI,
  panel: string,
  lookahead = false,
) {
  const client = useQueryClient();
  const path = readingPath(p);
  const key = readingKey(p, ai);
  const enabled = !!(
    ai?.configured &&
    p &&
    !p.withdrawn &&
    p.id !== "schanuel"
  );
  const query = useQuery({
    queryKey: key,
    enabled,
    queryFn: () => api(path),
    refetchInterval: (q) => (q.state.data?.status === "working" ? 1800 : false),
  });
  const submit = useMutation({
    mutationFn: (args: { automatic: boolean; path: string; key: unknown[] }) =>
      api(args.path + "&automatic=" + args.automatic, {}),
    onSuccess: (data, args) => client.setQueryData(args.key, data),
    onError: (e, args) =>
      client.setQueryData(args.key, { status: "failed", error: e.message }),
  });
  const status = query.data?.status;
  useEffect(() => {
    if (status === "ready" || status === "failed")
      client.invalidateQueries({ queryKey: ["profile"] });
  }, [status]);
  useEffect(() => {
    if (
      !enabled ||
      lookahead ||
      !ai.automatic ||
      status !== "idle" ||
      ai.calls >= ai.daily ||
      panel !== "Deep dive" ||
      (p?.analysis?.scope && p.analysis.scope !== "Excerpts")
    )
      return;
    const run = () => {
      if (document.visibilityState === "visible")
        submit.mutate({ automatic: true, path, key });
    };
    const t = setTimeout(run, 750);
    return () => clearTimeout(t);
  }, [
    enabled,
    lookahead,
    p?.id,
    p?.version,
    status,
    ai?.automatic,
    panel,
    ai?.calls,
  ]);
  return {
    analysis: query.data?.analysis,
    status,
    error: query.data?.error || query.error?.message,
    run: () => submit.mutate({ automatic: false, path, key }),
  };
}
export function ReadingButton({
  reading,
  ai,
  settings,
}: {
  reading: ReturnType<typeof useReading>;
  ai: AI;
  settings: () => void;
}) {
  if (reading.analysis) return null;
  return (
    <div className="aiBar">
      {!ai?.configured ? (
        <button className="mini" onClick={settings}>
          <KeyRound />
          Connect your key for AI analysis
        </button>
      ) : reading.status === "working" ? (
        <span>
          <LoaderCircle className="animate-spin" /> Checking claims against the
          paper…
        </span>
      ) : ai.calls >= ai.daily ? (
        <>
          <strong>
            Daily limit reached · {ai.calls} of {ai.daily} requests used
          </strong>
          <small>
            New AI readings resume at 00:00 UTC. Keep exploring free excerpts
            and saved readings.
          </small>
          <button className="mini" onClick={settings}>
            Adjust daily cap
          </button>
        </>
      ) : (
        <>
          <button className="mini" onClick={reading.run}>
            {reading.error ? "Retry analysis" : "Analyze with " + ai.model}
          </button>
          <small>
            {ai.provider === "ollama" ? "Local AI" : "Uses your key"} ·{" "}
            {ai.daily - ai.calls} requests left today
          </small>
        </>
      )}
      {reading.error && <small>{reading.error}</small>}
      {ai?.configured &&
        /quota|credits exhausted|rate limit/i.test(reading.error || "") &&
        plans[ai.provider] && (
          <>
            <small>
              Keep reading for free. Retry later for temporary limits, or check
              your API balance and upgrade if needed.
            </small>
            <Billing provider={ai.provider} />
          </>
        )}
    </div>
  );
}

type Reply = {
  question: string;
  answer: string;
  scope: string;
  citations: { page: string; quote: string }[];
};
export function PaperChat({
  p,
  ai,
  settings,
}: {
  p: Paper;
  ai: AI;
  settings: () => void;
}) {
  const client = useQueryClient();
  const key = ["paper-chat", p.id, p.version, ai?.provider, ai?.model];
  const [draft, setDraft] = useState("");
  const { data: thread = [] } = useQuery<Reply[]>({
    queryKey: key,
    queryFn: async () => [],
    enabled: false,
    gcTime: Infinity,
  });
  const ask = useMutation({
    mutationKey: key,
    mutationFn: async (question: string) =>
      api("papers/" + encodeURIComponent(p.id.replace("/", "~")) + "/ask", {
        question,
        history: thread
          .slice(-4)
          .map(({ question, answer }) => ({ question, answer })),
      }),
    onSuccess: (result, question) => {
      client.setQueryData(key, [...thread, { question, ...result }]);
      setDraft("");
    },
    onSettled: () => client.invalidateQueries({ queryKey: ["profile"] }),
  });
  const left = Math.max(0, (ai?.daily || 0) - (ai?.calls || 0));
  return (
    <div className="paperChat">
      <div className="usageCard">
        <small>IN THIS PAPER</small>
        <strong>{p.title}</strong>
        <small>
          Replies use the abstract and available PDF excerpts. Check the linked
          passages. This chat stays in this tab until reload.
        </small>
      </div>
      {!thread.length && (
        <div className="chatIdeas">
          {[
            "Explain the central idea in plain English.",
            "Walk me through the method.",
            "What do the results actually establish?",
            "What would I need to reproduce it?",
          ].map((q) => (
            <button className="mini" key={q} onClick={() => setDraft(q)}>
              {q}
            </button>
          ))}
        </div>
      )}
      <div aria-live="polite">
        {thread.map((turn, i) => (
          <div key={i}>
            <p className="chatQuestion">{turn.question}</p>
            <small>✦ ArxFeed · {turn.scope}</small>
            <p className="chatReply">{turn.answer}</p>
            {turn.citations.map(({ page, quote }, j) => (
              <details key={j} className="evidence">
                <summary>
                  Source {j + 1} ·{" "}
                  {page === "abstract" ? "Abstract" : "Page " + page}
                </summary>
                <blockquote>{quote}</blockquote>
                <a
                  target="_blank"
                  rel="noreferrer"
                  href={
                    page === "abstract"
                      ? url(p)
                      : "https://arxiv.org/pdf/" +
                        p.id +
                        "v" +
                        p.version +
                        "#page=" +
                        page
                  }
                >
                  Open source ↗
                </a>
              </details>
            ))}
          </div>
        ))}
        {ask.isPending && <p role="status">Reading the paper…</p>}
        {ask.error && <p role="alert">{ask.error.message}</p>}
      </div>
      {!ai?.configured || !left ? (
        <div className="usageCard">
          <strong>
            {ai?.configured ? "Daily limit reached" : "Choose your AI"}
          </strong>
          <small>
            {ai?.configured
              ? "You used " +
                ai.calls +
                " of " +
                ai.daily +
                " requests. Resets at 00:00 UTC."
              : "Connect an API key" +
                (ai?.localModel ? " or choose the local model" : "") +
                " to ask questions."}
          </small>
          <button className="primary" onClick={settings}>
            AI settings
          </button>
        </div>
      ) : (
        <form
          className="chatComposer"
          onSubmit={(e) => {
            e.preventDefault();
            if (draft.trim() && !ask.isPending) ask.mutate(draft.trim());
          }}
        >
          <textarea
            aria-label="Question about this paper"
            placeholder="Ask about the paper…"
            rows={3}
            value={draft}
            disabled={ask.isPending}
            maxLength={1200}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <div className="row">
            <small>{left} requests left · One per message</small>
            <button
              className="primary"
              disabled={!draft.trim() || ask.isPending}
            >
              Send ↑
            </button>
          </div>
          <small>
            Your question, recent conversation and excerpts go to {ai.model}.
          </small>
          {ask.error && <Billing provider={ai.provider} />}
        </form>
      )}
      {!!thread.length && (
        <button
          className="mini"
          disabled={ask.isPending}
          onClick={() => client.setQueryData(key, [])}
        >
          Clear conversation
        </button>
      )}
    </div>
  );
}
export function Original({
  p,
  expanded = false,
}: {
  p: Paper;
  expanded?: boolean;
}) {
  const { imageUrl, ...opts } = figureOptions(p);
  const { data, isLoading } = useQuery({
    ...opts,
    enabled: p.id !== "schanuel",
    retry: false,
  });
  const pdf =
    "https://arxiv.org/pdf/" +
    p.id +
    (p.version ? "v" + p.version : "") +
    "#page=" +
    data?.page;
  if (data?.available)
    return (
      <div className={"paperImage " + (expanded ? "full" : "")}>
        <img src={imageUrl} alt={data.caption} />
        {expanded ? (
          <>
            <p>{data.caption}</p>
            <small>
              Cropped from {p.title} · {p.authors.slice(0, 3).join(", ")}
              {p.authors.length > 3 ? " et al." : ""} · {p.license}
            </small>
            <a className="mini" href={pdf} target="_blank" rel="noreferrer">
              Open PDF · p. {data.page} ↗
            </a>
          </>
        ) : (
          <small>
            Original figure · p. {data.page} · {p.authors[0]} et al.
          </small>
        )}
      </div>
    );
  return (
    <div className="sourceText">
      {!expanded && <SignalLines id={p.id} />}
      <small>
        {isLoading
          ? "Checking original figures…"
          : p.id === "schanuel"
            ? "Formal proof"
            : expanded ? "Source text · No reusable figure loaded" : "From the paper"}
      </small>
      <strong>{p.abstract || p.title}</strong>
      {expanded && (
        <a
          className="mini"
          href={
            p.id === "schanuel"
              ? url(p)
              : "https://arxiv.org/pdf/" +
                p.id +
                (p.version ? "v" + p.version : "")
          }
          target="_blank"
          rel="noreferrer"
        >
          Open original source ↗
        </a>
      )}
    </div>
  );
}

export function Evidence({
  p,
  mode = "Researcher",
}: {
  p: Paper;
  mode?: string;
}) {
  const a = p.analysis!;
  const titles: Record<string, string> = {
    innovation: "What’s new",
    problem: "Problem",
    prior: "Previous approaches",
    method: "How it works",
    mathematics: "Mathematical intuition",
    experiment: "Evaluation setup",
    results: "Reported results",
    significance: "Why it matters",
    limitations: "Limitations",
    implementation: "Can I build it?",
    future: "Open questions",
  };
  const order =
    mode === "Quick"
      ? ["innovation", "problem", "significance"]
      : mode === "Engineer"
        ? ["implementation", "method", "experiment", "results", "limitations"]
        : mode === "Mathematics"
          ? ["mathematics", "method", "results", "limitations"]
          : Object.keys(titles);
  return (
    <div>
      <small>
        {a.scope === "Excerpts"
          ? "Automatically grouped abstract sentences · No AI analysis"
          : a.model +
            " · " +
            a.scope +
            " · Author claims, not independent verification"}
      </small>
      {order.map((k) => (
        <div key={k}>
          <h3>{titles[k]}</h3>
          {a.claims?.[k]?.length ? (
            a.claims[k].map((c, i) => (
              <div key={i}>
                <p>{c.text}</p>
                {a.scope !== "Excerpts" && (
                  <details className="evidence">
                    <summary>
                      Evidence ·{" "}
                      {c.source === "abstract"
                        ? "Abstract"
                        : "Page " + c.source}
                    </summary>
                    <blockquote>{c.quote}</blockquote>
                    <a
                      href={
                        c.source === "abstract"
                          ? url(p)
                          : "https://arxiv.org/pdf/" +
                            p.id +
                            "v" +
                            p.version +
                            "#page=" +
                            c.source
                      }
                      target="_blank"
                      rel="noreferrer"
                    >
                      Check source ↗
                    </a>
                  </details>
                )}
              </div>
            ))
          ) : (
            <small>Not established by the analyzed passages.</small>
          )}
        </div>
      ))}
    </div>
  );
}


function SignalLines({ id }: { id: string }) {
  const seed = Array.from(id).reduce((n,c) => (n*31 + c.charCodeAt(0)) % 997, 7);
  const hue = [165, 208, 264, 28, 335][seed % 5];
  return (
    <svg className="signalArt" aria-hidden="true" viewBox="0 0 640 300" preserveAspectRatio="none"
      style={{ color: `hsl(${hue} 84% 72%)` }}>
      {Array.from({ length: 39 }, (_,i) => {
        const y = 48 + i*6;
        const bend = Math.round(64 * Math.sin(i/10 + seed));
        return <path key={i} d={`M-10 ${y} C200 ${y-80} 280 ${y+140} 385 ${y+bend} S540 ${y-190+bend} 670 ${y+25-bend}`}/>;
      })}
    </svg>
  );
}
