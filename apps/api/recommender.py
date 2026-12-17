"""Per-reader pairwise neural ranker. No shared user parameters or cloud calls."""
from functools import lru_cache
import re
import zlib
import numpy as np


@lru_cache(maxsize=12000)
def features(title, abstract, categories, authors):
    terms = {}
    def add(token, weight):
        idx = zlib.crc32(token.encode()) % 4096
        terms[idx] = max(weight, terms.get(idx, 0))

    for cat in categories:
        add("category:" + cat, 4)
        add("field:" + cat.split(".")[0], 2)
    for name in authors:
        add("author:" + name, 1)
    for text, weight in ((title, 2), (abstract, 0.45)):
        for word in re.findall(r"[^\W_]{4,}", text.casefold()):
            if word not in {"that","this","with","from","their","paper","which","these","using","have","show"}:
                add(word, weight)
    ids = np.array(list(terms), dtype=np.int32)
    values = np.array(list(terms.values()), dtype=np.float32)
    return ids, values / max(np.linalg.norm(values), 1e-6)


def scores(items, state):
    # Only interactions supplied by this user's filtered feed state are labels.
    strength = {}
    for kind, w in (("read", 1), ("like", 3), ("bookmark", 4), ("hide", -5)):
        for key in state.get(kind, {}):
            if key in items:
                strength[key] = w
    positives = sorted(k for k,v in strength.items() if v>0)
    negatives = sorted(k for k,v in strength.items() if v<0)
    unseen = sorted(items.keys() - strength.keys())
    if not positives or len(strength)<2 or not unseen:
        return {}

    rng = np.random.default_rng(491)
    # Unobserved items are weaker contrasts than explicit hides.
    n = min(96, max(24, len(positives)*3))
    pos = rng.choice(positives, n)
    neg = rng.choice(unseen, n)
    neg = list(neg)
    if negatives:
        neg[:n//2] = list(rng.choice(negatives, n//2))
    pairs = list(pos) + neg
    weights = np.array([strength[a]*(2 if b in strength else 1) for a,b in zip(pos,neg)], dtype=np.float32)
    weights /= weights.sum()
    def row(key):
        p = items[key]
        return features(p["title"],p.get("abstract","")[:900],tuple(p["categories"]),tuple(p.get("authors",[])[:5]))

    # Sparse input -> learned embedding -> tanh -> scalar preference.
    embedding = rng.normal(0, .06, (4096,32)).astype(np.float32)
    output = rng.normal(0,.15,32).astype(np.float32)
    train = [row(k) for k in pairs]
    indices = np.concatenate([i for i,v in train])
    values = np.concatenate([v for i,v in train])
    lengths = [len(i) for i,v in train]
    offset = np.cumsum([0]+lengths[:-1])
    for _ in range(14):
        hidden = np.tanh(np.add.reduceat(embedding[indices]*values[:,None],offset,axis=0))
        logits = hidden @ output
        # Gradient of weighted -log sigmoid(score(positive) - score(negative)).
        error = weights / (1+np.exp(np.clip(logits[:n]-logits[n:],-30,30)))
        delta = np.concatenate((-error,error))
        grad = delta[:,None]*output*(1-hidden**2)
        output -= .45*(hidden.T @ delta + .005*output)
        np.add.at(embedding,indices,-.45*values[:,None]*np.repeat(grad,lengths,axis=0))
    result = {}
    for key in items:
        i,v = row(key)
        result[key] = float(np.tanh(np.tanh(v @ embedding[i]) @ output))
    return result
