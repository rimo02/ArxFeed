import { useState } from "react";
import type { Paper } from "./api";
export function Attention() {
  const [query, set] = useState(0);
  const values = [
    [1, 0],
    [0, 1],
    [1, 1],
  ];
  const logits = values.map(([x, y]) =>
    Math.exp((x * values[query][0] + y * values[query][1]) / Math.sqrt(2)),
  );
  const total = logits.reduce((a, b) => a + b, 0);
  return (
    <div>
      <h3>Try scaled dot-product attention</h3>
      <p>
        Illustrative vectors only. Select a query to see how much weight it
        gives each key.
      </p>
      {values.map((v, i) => (
        <button
          key={i}
          className={"mini " + (query === i ? "active" : "")}
          onClick={() => set(i)}
        >
          Q = [{v.join(", ")}]
        </button>
      ))}
      {logits.map((v, i) => (
        <div key={i} className="row">
          <span>K = [{values[i].join(", ")}]</span>
          <progress
            style={{ width: "50%", height: 15 }}
            max={1}
            value={v / total}
          />
          {((v / total) * 100).toFixed(1)}%
        </div>
      ))}
    </div>
  );
}
