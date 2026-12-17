import { Attention } from "./figures";
import { Evidence } from "./research";
import { useState } from "react";
import { ReactFlow, Background, Controls } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import katex from "katex";
import { Paper, url, date } from "./api";
export function Technical({
  p,
  follow,
  related,
}: {
  p: Paper;
  follow: (s: string) => React.ReactNode;
  related: () => void;
}) {
  const a = p.analysis,
    [mode, set] = useState("Researcher"),
    [step, next] = useState(0);
  return (
    <>
      <div className="flex flex-wrap gap-2">
        {["Quick", "Researcher", "Engineer", "Mathematics"].map((t) => (
          <button
            className={"mini " + (mode === t ? "active" : "")}
            key={t}
            onClick={() => set(t)}
          >
            {t}
          </button>
        ))}
      </div>
      <h1>{p.title}</h1>
      <p>{p.authors.join(", ")}</p>
      <a className="mini" href={url(p)} target="_blank" rel="noreferrer">
        {p.id === "schanuel"
          ? "Lean source"
          : "arXiv:" +
            p.id +
            (p.version ? "v" + p.version : " · OpenAlex metadata")}{" "}
        ↗
      </a>
      {p.id === "schanuel" && (
        <a
          className="mini"
          href="https://math.mit.edu/~drew/schanuel/"
          target="_blank"
          rel="noreferrer"
        >
          MIT verification ↗
        </a>
      )}
      <p>
        {p.date_type === "announcement" ? "Announced " : ""}
        {date(p)} · {p.id === "schanuel" ? "Verification report" : "Preprint"} ·{" "}
        {a ? a.scope + " · " + a.section : "Analysis pending"}
      </p>
      {a?.claims ? (
        <Evidence p={p} mode={mode} />
      ) : (
        a && (
          <>
            <h3>What’s new</h3>
            <p>{a.new}</p>
            {mode !== "Mathematics" && (
              <div className="pair">
                <div>
                  <h3>Problem</h3>
                  <p>{a.before || "Not stated"}</p>
                </div>
                <div>
                  <h3>Why it matters & limits</h3>
                  <p>{a.why || "Not stated"}</p>
                </div>
              </div>
            )}
            {mode !== "Quick" && (
              <>
                <h3>How it works</h3>
                <div className="flex gap-2">
                  {a.steps.map((s, j) => (
                    <button
                      key={j}
                      className={"mini " + (step === j ? "active" : "")}
                      onClick={() => next(j)}
                    >
                      Step {j + 1}
                    </button>
                  ))}
                </div>
                <p>{a.steps[step] || "Method unavailable"}</p>
                {(a.math || mode === "Mathematics") && (
                  <>
                    <h3>Mathematics</h3>
                    {a.math ? (
                      <div
                        className="formula"
                        dangerouslySetInnerHTML={{
                          __html: katex.renderToString(a.math, {
                            throwOnError: false,
                            trust: false,
                          }),
                        }}
                      />
                    ) : (
                      <p>Equations unavailable in this analysis.</p>
                    )}
                    {p.id === "1706.03762" && (
                      <p>
                        Each query Q scores keys K. Scaling by the square root
                        of key dimension reduces saturation. Softmax turns
                        scores into weights that mix the value vectors V.
                      </p>
                    )}
                  </>
                )}
                {p.id === "1706.03762" && <Attention />}
                <h3>Reported results</h3>
                <p>{a.result || "Results unavailable"}</p>
                <h3>Implementation</h3>
                <p>{a.build || "Implementation details unavailable"}</p>
                {a.evidence?.map((s, i) => (
                  <blockquote key={i}>{s}</blockquote>
                ))}
              </>
            )}
          </>
        )
      )}
      <details open={!a}>
        <summary>
          {p.id === "schanuel" ? "Editorial overview" : "Original abstract"}
        </summary>
        <p>{p.abstract}</p>
        <small>{p.license}</small>
      </details>
      <details>
        <summary>Follow authors</summary>
        {p.authors.slice(0, 60).map((s, i) => (
          <div key={i} className="row">
            {s}
            {follow(s)}
          </div>
        ))}
      </details>
      <button className="primary" onClick={related}>
        Related papers
      </button>
    </>
  );
}
export function Graph({
  p,
  related,
  focus,
}: {
  p: Paper;
  related: Paper[];
  focus: (p: Paper) => void;
}) {
  const [line, set] = useState(false);
  const all = [p, ...related.slice(0, 6)];
  return (
    <>
      <p>
        Dotted links represent inferred similarity by topic, author or wording.
        Select a paper to open it.
      </p>
      <button className="mini" onClick={() => set(!line)}>
        {line ? "Graph" : "Timeline"}
      </button>
      {line ? (
        all
          .sort((a, b) => a.date.localeCompare(b.date))
          .map((d) => (
            <button className="row" key={d.id} onClick={() => focus(d)}>
              {date(d)} · {d.title}
            </button>
          ))
      ) : (
        <div style={{ height: "60vh" }}>
          <ReactFlow
            key={all.length}
            fitView
            nodes={all.map((d, i) => ({
              id: d.id,
              data: { label: d.title },
              style: {
                background: i ? "#3d3d3d" : "#606060",
                color: "#fff",
                border: "1px solid #aaaaaa",
                borderRadius: 12,
              },
              position: {
                x: i ? 270 * Math.cos(i * 1.047) : 0,
                y: i ? 220 * Math.sin(i * 1.047) : 0,
              },
            }))}
            edges={related.slice(0, 6).map((d) => ({
              id: d.id,
              source: p.id,
              target: d.id,
              style: { strokeDasharray: "5 5", stroke: "#b6b6b6" },
            }))}
            onNodeClick={(_, n) => focus(all.find((x) => x.id === n.id)!)}
          >
            <Background />
            <Controls />
          </ReactFlow>
        </div>
      )}
    </>
  );
}
export function Comparison({ papers }: { papers: Paper[] }) {
  return (
    <div className="compare">
      {papers.map((d) => (
        <div key={d.id}>
          <a href={url(d)} target="_blank" rel="noreferrer">
            {d.title} ↗
          </a>
          <small>{date(d)}</small>
          {d.analysis ? (
            <>
              {[
                ["Contribution", d.analysis.new],
                ["Method", d.analysis.steps.join(" ")],
                ["Results", d.analysis.result],
                ["Implications and limits", d.analysis.why],
                ["Implementation", d.analysis.build],
              ].map(([t, v]) => (
                <div key={t}>
                  <h3>{t}</h3>
                  <p>{v}</p>
                </div>
              ))}
            </>
          ) : (
            <p>{d.abstract}</p>
          )}
        </div>
      ))}
    </div>
  );
}
