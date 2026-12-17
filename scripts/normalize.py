from bs4 import BeautifulSoup
import json, re, pathlib

data = []
for p in sorted(pathlib.Path("raw").iterdir(), key=lambda p: p.stat().st_mtime):
    s = BeautifulSoup(p.read_bytes(), "html.parser")

    def meta(key):
        return s.select_one("[name=citation_" + key + "]")["content"]

    if not s.select_one(".subjects"):
        continue
    data.append(
        dict(
            id=p.name,
            title=meta("title"),
            authors=[a.get_text(strip=True) for a in s.select(".authors a")],
            abstract=" ".join(s.select_one("blockquote.abstract").get_text().split())
            .removeprefix("Abstract:")
            .strip(),
            categories=re.findall(r"\(([\w.-]+)\)", s.select_one(".subjects").text),
            date=meta("date").replace("/", "-"),
            version=int(s.select_one('[property="og:url"]')["content"].split("v")[-1]),
            license=(
                s.select_one(".abs-license a")["href"]
                if s.select_one(".abs-license a")
                else None
            ),
            source="arxiv.org/abs",
        )
    )
print(len(data), data[0])
pathlib.Path("apps/api/starter.json").write_text(json.dumps(data))
