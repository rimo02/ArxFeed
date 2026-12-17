"""No-key reading guide. Exact sentences only, never fill gaps with invented text."""

import re
from functools import lru_cache

cues = {
    "innovation": r"\b(we (present|propose|introduce|develop|provide|prove|establish|derive|describe|demonstrate|construct|report|formulate|show)|this (paper|work|study) (presents|proposes|introduces|investigates)|our (main|contribution|approach|method))\b",
    "problem": r"\b(challenge|problem|difficult|inefficient|limited|bottleneck|struggle|costly|expensive|however|limitation|obstacle)\w*",
    "prior": r"\b(previous|traditional|conventional|existing|prior|earlier|standard)\b",
    "method": r"\b(by using|via|based on|method|algorithm|architecture|procedure|framework|using|mechanism|training|trained|uses|designed|combines|approach|proof)\b",
    "mathematics": r"\b(proof|theorem|equation|convergence|bound|inequality|lemma|loss function|objective function)\b",
    "experiment": r"\b(evaluat\w*|experiment\w*|benchmark\w*|dataset\w*|simulation\w*|test\w*)\b",
    "results": r"\b(outperform\w*|achieve\w*|results?|findings|improve\w*|observed|accuracy|we (show|find|prove|obtain)|reduces?|increases?)\b",
    "significance": r"\b(enable\w*|implications?|potential|applications?|opens?|suggests?|allows?)\b",
    "limitations": r"\b(remains?|limitation\w*|restricted|fails?|caveats?)\b",
    "implementation": r"\b(repository|source code|implementation|software|publicly available|github|open-source|code)\b",
    "future": r"\b(future|further research|open question|open problem)\b",
}


@lru_cache(maxsize=1000)
def guide(abstract):
    lines = [
        s
        for s in re.split(r"(?<=[.?!])\s+(?=[A-Z0-9$])", " ".join(abstract.split()))
        if s
    ]
    claims = {k: [] for k in cues}
    for line in lines:
        matches = [k for k, pat in cues.items() if re.search(pat, line, re.I)]
        if not matches:
            continue
        k = min(matches, key=lambda k: (len(claims[k]), list(cues).index(k)))
        if len(claims[k]) < 3:
            claims[k].append(dict(source="abstract", text=line, quote=line))
    return claims


def preview(p):
    if "prepared" in p:
        p = dict(p)
        prepared = p.pop("prepared")
        if prepared and not p.get("analysis") and not p.get("withdrawn"):
            return dict(p, analysis=prepared)
    if p.get("analysis") or not p.get("abstract") or p.get("withdrawn"):
        return p
    groups = guide(p["abstract"])

    def val(k):
        return " ".join(x["text"] for x in groups[k])

    return dict(
        p,
        analysis=dict(
            scope="Excerpts",
            section="Automatic sentence grouping · Abstract only",
            version=p["version"],
            new=val("innovation") or p["abstract"].split(". ")[0],
            before=val("problem"),
            steps=[c["text"] for c in groups["method"]],
            result=val("results"),
            why=val("significance"),
            build=val("implementation"),
            math="",
            tags=p["categories"],
            claims=groups,
        ),
    )
