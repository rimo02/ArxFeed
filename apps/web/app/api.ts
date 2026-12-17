type Analysis = {
  claims?: Record<string, { text: string; quote: string; source: string }[]>;
  new: string;
  before: string;
  steps: string[];
  why: string;
  result: string;
  build: string;
  scope: string;
  math: string;
  section: string;
  tags: string[];
  difficulty: string;
  model?: string;
  evidence?: string[];
};
export type Paper = {
  id: string;
  title: string;
  authors: string[];
  categories: string[];
  date: string;
  abstract: string;
  version: number;
  date_type?: string;
  license?: string;
  analysis?: Analysis;
  reason?: string;
  withdrawn?: boolean;
};
export type State = Record<string, Record<string, string>>;
export async function api(
  path: string,
  body?: unknown,
  method = body ? "POST" : "GET",
  key = "",
) {
  const r = await fetch("/api/v1/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-PaperFlow": "1",
      ...(key ? { Authorization: "Bearer " + key } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const d = await r.json().catch(() => null);
  if (!r.ok)
    throw Error(
      typeof d?.detail === "string"
        ? d.detail
        : "Request failed. Check input and service availability.",
    );
  return d;
}
export function url(p: Paper) {
  if (p.id === "schanuel")
    return "https://github.com/openai/math/blob/0a7d702ba75db81ba09de7600adeefcd637588c1/lean/docs/382.md";
  return "https://arxiv.org/abs/" + p.id + (p.version ? "v" + p.version : "");
}
export function date(p: Paper) {
  return new Date(p.date.slice(0, 10) + "T12:00:00").toLocaleDateString(
    "en-US",
    { month: "short", day: "numeric", year: "numeric" },
  );
}
