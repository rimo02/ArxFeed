from db import *
from fastapi import BackgroundTasks
from fastapi.exceptions import RequestValidationError
import personal, sources, ingestion, asyncio, discovery
import guest_feed
from excerpts import preview
from fastapi import FastAPI, APIRouter, Request, Response, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from urllib.parse import urlencode
import hashlib, httpx, logging
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app):
    init()

    async def pipeline():
        while True:
            await asyncio.to_thread(discovery.refresh)
            await asyncio.sleep(60)

    # Production can refresh metadata while serving traffic without running
    # publisher-funded AI generation in the API process.
    metadata_enabled = env("LIVE_FEED", "1") == "1" or env("CATALOG_METADATA_REFRESH", env("CATALOG_FEED", "0")) == "1"
    task = (
        asyncio.create_task(pipeline())
        if metadata_enabled and not env("REDIS_URL")
        else None
    )
    async def daily():
        while True:
            try:
                if env("GUEST_AI_KEY"):
                    await asyncio.to_thread(guest_feed.prepare)
            except Exception:
                logging.warning("Daily edition preparation unavailable")
            await asyncio.sleep(300)

    guest_task=asyncio.create_task(daily()) if env("LIVE_FEED","1")=="1" else None
    try:
        yield
    finally:
        if guest_task:
            guest_task.cancel()
        if task:
            task.cancel()


app = FastAPI(lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation(req, exc):
    return JSONResponse({"detail": "Check the submitted fields."}, 422)


api = APIRouter(prefix="/api/v1")
origin = env("ORIGIN", "http://localhost:3000").rstrip("/")
counts = collections.Counter()
# Retain a compact post order, not full articles, between scroll requests.
from threading import Lock

orders = collections.OrderedDict()
order_lock = Lock()


def cache_order(key, items):
    with order_lock:
        orders[key] = [(x["id"], x.get("reason")) for x in items]
        while len(orders) > 64:
            orders.popitem(last=False)


def cached_page(s, key, start, limit):
    if not key or key[-1] < time.time() - 1800:
        return None
    with order_lock:
        refs = orders.get(key)
    if refs is None:
        return None
    refs = refs[start : start + limit + 1]
    docs = {
        p.id: p.data
        for p in s.scalars(select(Paper).where(Paper.id.in_([i for i, _ in refs])))
    }
    return [
        dict(docs[i], reason=why)
        for i, why in refs
        if i in docs and not docs[i].get("withdrawn")
    ]


def fail(status, msg):
    raise HTTPException(status, msg)


@app.middleware("http")
async def guard(req, call):
    minute = int(time.time() / 60)
    key = (minute, digest(req.cookies.get("pf") or req.client.host))
    if len(counts) > 5000:
        for k in list(counts):
            if k[0] < minute:
                del counts[k]
    counts[key] += 1
    if counts[key] > 300:
        return JSONResponse({"detail": "Slow down"}, 429)
    if req.method not in ("GET", "HEAD") and (
        req.headers.get("origin", origin)
        not in (
            {origin, "http://127.0.0.1:3000"}
            if origin == "http://localhost:3000"
            else {origin}
        )
        or req.headers.get("x-paperflow") != "1"
    ):
        return JSONResponse({"detail": "Invalid origin or missing X-PaperFlow"}, 403)
    r = await call(req)
    r.headers["Cache-Control"] = (
        "private, max-age=3600"
        if req.url.path == "/api/v1/figure"
        and r.headers.get("content-type") == "image/png"
        else "private, no-store"
    )
    logging.info(json.dumps(dict(path=req.url.path, status=r.status_code)))
    return r


def session():
    with Session() as s:
        yield s


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


def issue(s, u, r):
    token = secrets.token_urlsafe(32)
    s.flush()
    s.add(Login(token=digest(token), user=u.id, expires=time.time() + 2592000))
    s.commit()
    r.set_cookie(
        "pf",
        token,
        httponly=True,
        secure=origin.startswith("https:"),
        samesite="lax",
        max_age=2592000,
    )


def current(req: Request, r: Response, s=Depends(session)):
    login = s.get(Login, digest(req.cookies.get("pf", "")))
    if login and login.expires > time.time() and (u := s.get(User, login.user)):
        return u
    u = User()
    s.add(u)
    issue(s, u, r)
    return u


def state(s, u):
    out = {}
    for e in s.scalars(
        select(Event).where(Event.user == u.id).order_by(Event.stamp.desc())
    ):
        out.setdefault(e.kind, {})[e.target] = e.value
    return out


@api.get("/profile")
def profile(u=Depends(current), s=Depends(session)):
    return dict(
        preview=not u.name and env("GUEST_PREVIEW") == "1",
        name=u.name,
        owner=is_owner(u),
        ai=personal.describe(s, u),
        prefs=u.prefs,
        state=state(s, u),
        providers=[
            k
            for k in providers
            if env(k.upper() + "_ID") and (k=="openai" or env(k.upper() + "_SECRET"))
        ],
    )


class Account(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


@api.post("/auth/{action}")
def auth(action: str, a: Account, r: Response, u=Depends(current), s=Depends(session)):
    name = a.email.lower()
    existing = s.scalar(select(User).where(User.name == name))
    if action == "register":
        if existing or u.name:
            fail(409, "Account already exists or signed in")
        s.query(Login).filter_by(user=u.id).delete()
        u.name = name
        u.password = PasswordHasher().hash(a.password)
    elif action == "login" and existing and existing.password:
        try:
            PasswordHasher().verify(existing.password, a.password)
        except VerifyMismatchError:
            fail(401, "Invalid login")
        u = existing
    else:
        fail(401, "Invalid login")
    issue(s, u, r)
    return True


@api.delete("/profile")
def logout(
    req: Request,
    r: Response,
    delete: bool = False,
    u=Depends(current),
    s=Depends(session),
):
    if delete:
        for cls in (PaperView, Breakdown, Usage, Credential, Event, Login):
            s.query(cls).filter(cls.user == u.id).delete()
        s.delete(u)
    else:
        s.query(Login).filter_by(token=digest(req.cookies.get("pf", ""))).delete()
    s.commit()
    r.delete_cookie("pf")
    return True


providers = {
    "openai": (
        "https://auth.openai.com/api/accounts/authorize",
        "https://auth.openai.com/api/accounts/oauth/token",
        "https://auth.openai.com/.well-known/jwks.json",
        "openid profile email",
    ),
    "google": (
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://openidconnect.googleapis.com/v1/userinfo",
        "openid profile",
    ),
    "github": (
        "https://github.com/login/oauth/authorize",
        "https://github.com/login/oauth/access_token",
        "https://api.github.com/user",
        "read:user",
    ),
}


@api.get("/oauth/{provider}")
async def oauth(
    provider: str, req: Request, state: str = "", code: str = "", s=Depends(session)
):
    if provider not in providers:
        fail(404, "Provider unavailable")
    from chatgpt_login import digest as challenge
    if req.query_params.get("error"):
        r = RedirectResponse(origin)
        r.delete_cookie("pf_openai" if provider=="openai" else "oauth")
        return r
    # Start on the same host that receives the browser-bound verifier cookie.
    if not code and origin=="http://localhost:3000" and req.url.hostname=="127.0.0.1" and req.headers.get("host")=="127.0.0.1:3000":
        return RedirectResponse(origin + req.url.path)
    auth, token, info, scope = providers[provider]
    params = dict(
        client_id=env(provider.upper() + "_ID"),
        redirect_uri=origin + "/api/v1/oauth/" + provider,
    )
    secret = env(provider.upper() + "_SECRET")
    if (not secret and provider!="openai") or not params["client_id"]:
        fail(503, "Provider not configured")
    if provider=="openai":
        from chatgpt_login import authorize
        identity=await authorize(req,params,secret,auth,token,info,scope,code,state)
        if isinstance(identity,RedirectResponse):
            return identity
        name="openai:"+identity
        user=s.scalar(select(User).where(User.name==name)) or User(name=name)
        s.add(user)
        r=RedirectResponse(origin)
        r.delete_cookie("pf_openai")
        issue(s,user,r)
        return r
    if not code:
        verifier = secrets.token_urlsafe(48)
        r = RedirectResponse(
            auth
            + "?"
            + urlencode(dict(**params, state=challenge(provider+":"+verifier), scope=scope,
                             response_type="code", code_challenge=challenge(verifier),
                             code_challenge_method="S256"))
        )
        r.set_cookie(
            "oauth",
            verifier,
            httponly=True,
            samesite="lax",
            max_age=600,
            secure=origin.startswith("https:"),
        )
        return r
    verifier = req.cookies.get("oauth")
    if not verifier or not secrets.compare_digest(state.encode(),challenge(provider+":"+verifier).encode()):
        fail(403, "Expired login")
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            t = await c.post(
                token,
                data=dict(**params,client_secret=secret,code=code,code_verifier=verifier,
                          grant_type="authorization_code"),
                headers={"Accept": "application/json"},
            )
            access=t.raise_for_status().json()["access_token"]
            if not isinstance(access,str) or not access:
                fail(401,"Authorization failed")
            data=await c.get(info,headers={"Authorization":"Bearer "+access})
            sub=data.raise_for_status().json()["sub" if provider=="google" else "id"]
            if type(sub) not in (str,int) or not sub or not str(sub).strip():
                fail(401,"Invalid identity")
            name=provider+":"+str(sub)
    except (httpx.HTTPError,KeyError,TypeError,ValueError):
        fail(401,"Sign-in failed. Start again from Profile.")
    u = s.scalar(select(User).where(User.name == name)) or User(name=name)
    s.add(u)
    r = RedirectResponse(origin)
    r.delete_cookie("oauth")
    issue(s, u, r)
    return r


@api.patch("/profile/preferences")
def prefs(body: dict, u=Depends(current), s=Depends(session)):
    if body.get("reset"):
        s.query(Event).filter(
            Event.user == u.id, Event.kind.in_(["like", "read", "follow", "hide"])
        ).delete()
        u.prefs = {"reset_at": time.time()}
    else:
        u.prefs = {**u.prefs, "personalized": bool(body.get("personalized", True))}
    s.commit()
    return True


class Action(BaseModel):
    kind: str = Field(
        default="bookmark",
        pattern="^(like|read|bookmark|note|collection|follow|hide|implement|highlight|compare|list)$",
    )
    target: str = Field(min_length=1, max_length=200)
    value: str = Field(default="1", max_length=8000)


@api.post("/bookmarks")
@api.post("/collections")
@api.post("/interactions")
def act(body: Action, u=Depends(current), s=Depends(session)):
    key = (u.id, body.kind, body.target)
    if body.kind not in ("follow", "collection", "compare") and not s.get(
        Paper, body.target
    ):
        fail(404, "Paper unavailable")
    if body.value:
        s.merge(Event(user=u.id, **body.model_dump()))
    elif e := s.get(Event, key):
        s.delete(e)
    s.commit()
    return state(s, u)


@api.delete("/bookmarks/{id}")
def unsave(id: str, u=Depends(current), s=Depends(session)):
    return act(Action(target=id, value=""), u, s)


@api.get("/collections")
def collections_list(u=Depends(current), s=Depends(session)):
    return state(s, u).get("collection", {})


@api.patch("/collections/{id}")
def collection(id: str, body: Action, u=Depends(current), s=Depends(session)):
    return act(Action(kind="collection", target=id, value=body.value), u, s)


@api.put("/profile/ai")
def connect_ai(body: personal.Settings, u=Depends(current), s=Depends(session)):
    return personal.configure(s, u, body)


@api.delete("/profile/ai")
def remove_ai(u=Depends(current), s=Depends(session)):
    return personal.configure(s, u, None)


def get(s, i):
    p = s.get(Paper, i.replace("~", "/"))
    if not p:
        fail(404, "Paper unavailable")
    return p.data


@api.post("/papers/compare")
def compare(ids: list[str], s=Depends(session)):
    if len(ids) > 100:
        fail(422, "Too many papers")
    return [get(s, i) for i in ids]


@api.get("/papers/{id}")
def paper(id: str, s=Depends(session)):
    return preview(get(s, id))


@api.get("/papers/{id}/analysis")
@api.get("/papers/{id}/innovations")
def analysis(id: str, u=Depends(current), s=Depends(session)):
    d = preview(get(s, id))
    return personal.state(s, u, d).get(
        "analysis", d.get("analysis", {"status": "pending"})
    )


import assistant

@api.post("/papers/{id}/ask")
def ask_paper(id: str, body: assistant.Question, u=Depends(current), s=Depends(session)):
    return assistant.ask(s,u,get(s,id),body)


@api.get("/reading")
def reading(id: str, u=Depends(current), s=Depends(session)):
    return personal.state(s, u, get(s, id))


@api.post("/reading")
def analyze_paper(
    id: str,
    bg: BackgroundTasks,
    automatic: bool = False,
    u=Depends(current),
    s=Depends(session),
):
    return personal.queue_analysis(s, u, get(s, id), bg, automatic)


@api.get("/figure")
def figure(id: str, version: int, image: bool = False, s=Depends(session)):
    d = get(s, id)
    if version != d["version"] or not sources.licensed(d):
        return {"available": False}
    s.close()
    if d["id"] == "2305.14314" and version == 1:
        if image:
            return Response(
                content=pathlib.Path(__file__).with_name("qlora.png").read_bytes(),
                media_type="image/png",
            )
        return dict(
            available=True,
            page=3,
            caption="Figure 1 · Full fine-tuning, LoRA and QLoRA memory requirements.",
        )
    doc = sources.source(d)
    if not doc or not doc.figure:
        return {"available": False}
    if image:
        return Response(content=doc.image, media_type="image/png")
    return dict(available=True, **doc.figure)


@api.post("/archive")
def archive(
    q: str = Query(min_length=2, max_length=180), offset: int = Query(0, ge=0, le=9980)
):
    return discovery.search(q, offset)["items"]


@api.get("/live")
def live(
    q: str = Query(min_length=2, max_length=180),
    cursor: int = Query(0, ge=0, le=9980),
    provider: str = Query("", pattern="^(OpenAlex|arXiv|local)?$"),
    u=Depends(current),
):
    if not u.name and env("GUEST_PREVIEW") == "1":
        fail(401, "Sign in to search beyond the daily picks")
    if not q.strip():
        fail(422, "Enter a search query")
    return discovery.search(q, cursor, provider)


@api.get("/archive")
def coverage(s=Depends(session)):
    return dict(
        indexed=s.query(Paper).count(),
        newestAdded=s.scalar(select(func.max(Paper.added))) or 0,
        complete=ingestion.previous("oai:").get("done", False),
        recent=ingestion.previous(discovery.LATEST),
    )


@api.get("/papers/{id}/related")
@api.get("/papers/{id}/graph")
def related(id: str, s=Depends(session)):
    p = get(s, id)
    items = s.scalars(
        select(Paper).where(Paper.id != id).order_by(Paper.date.desc()).limit(1000)
    )
    return sorted(
        [x.data for x in items if tokens(p) & tokens(x.data)],
        key=lambda d: -len(tokens(p) & tokens(d)),
    )[:10]


@api.get("/topics")
def topics(s=Depends(session)):
    return collections.Counter(
        t
        for d in s.scalars(select(Paper.data).order_by(Paper.date.desc()).limit(2000))
        for t in d["categories"] + d.get("analysis", {}).get("tags", [])
    )


@api.get("/feed")
@api.get("/feed/{mode}")
@api.get("/search")
@api.get("/trending")
def feed(
    req: Request,
    snapshot: float = Query(0, ge=0),
    mode: str = "for-you",
    q: str = Query("", max_length=180),
    category: str = "",
    subjects: str = Query("", max_length=1500),
    author: str = "",
    since: str = "",
    depth: str = "",
    difficulty: str = "",
    cursor: int = Query(0, ge=0),
    visit: str = Query("", max_length=32, pattern=r"^[a-zA-Z0-9]*$"),
    limit: int = Query(12, ge=1, le=50),
    u=Depends(current),
    s=Depends(session),
):
    catalog = env("CATALOG_FEED") == "1"
    if not u.name and env("GUEST_PREVIEW") == "1":
        if req.url.path.endswith(("/feed", "/feed/for-you")) and mode == "for-you":
            return guest_feed.page(cursor, limit)
        fail(401, "Sign in to continue beyond the daily picks")
    if not catalog and not u.name and req.url.path.endswith("/feed/for-you"):
        return guest_feed.page(cursor,limit)
    if (env("GUEST_PREVIEW") == "1" and u.name and mode == "for-you"
            and req.url.path.endswith(("/feed", "/feed/for-you"))
            and not any((q, category, subjects, author, since, depth, difficulty))
            and not s.get(Credential, u.id)):
        return guest_feed.page(cursor, limit, archive=True)
    st = state(s, u)
    if req.url.path.endswith("/trending"):
        mode = "trending"
    if mode == "for-you" and not u.prefs.get("personalized", True):
        mode = "latest"
    if (
        req.url.path.endswith("/search")
        and len(q.strip()) >= 2
        and not any([category, author, since, depth, difficulty])
        and cursor % 20 == 0
    ):
        return discovery.search(q, cursor)
    stmt = select(Paper)
    info = {}
    continuous = catalog and mode == "for-you" and not any(
        (q, category, subjects, author, since, depth, difficulty))
    if catalog and mode in ("latest", "following", "for-you"):
        snapshot = snapshot or time.time()
        info["snapshot"] = snapshot
        stmt = stmt.where(Paper.added <= snapshot,
                          func.coalesce(Paper.data["withdrawn"].as_boolean(), False) == False)
    if mode == "latest" and not q:
        snapshot = snapshot or time.time()
        stmt = stmt.where(Paper.added <= snapshot)
        last = ingestion.previous(discovery.LATEST)
        info = dict(
            snapshot=snapshot,
            source=(
                "cached"
                if last.get("unavailable")
                else (
                    "partial"
                    if last.get("partial")
                    else "arXiv" if last.get("updated") else "refreshing"
                )
            ),
            updated=last.get("updated"),
        )
    if since:
        stmt = stmt.where(Paper.date >= since)
    if author:
        stmt = stmt.where(
            func.lower(Paper.data["authors"].as_string()).contains(
                author.lower(), autoescape=True
            )
        )
    if subjects:
        from sqlalchemy import or_ as any_subject
        codes = subjects.split(",")
        if len(codes)>80 or any(not re.fullmatch(r"[\w.-]{1,40}", c) for c in codes):
            fail(422,"Invalid subject codes")
        stmt = stmt.where(any_subject(*(Paper.data["categories"].as_string().contains('"'+c+'"',autoescape=True) for c in codes)))
    if category:
        stmt = stmt.where(
            func.lower(Paper.data["categories"].as_string()).contains(
                category.lower(), autoescape=True
            )
            | func.lower(Paper.data["analysis"]["tags"].as_string()).contains(
                category.lower(), autoescape=True
            )
        )
    if depth:
        stmt = stmt.where(Paper.data["analysis"]["scope"].as_string() == depth)
    if difficulty:
        stmt = stmt.where(
            Paper.data["analysis"]["difficulty"].as_string() == difficulty
        )
    if q.strip():
        words = [
            w
            for w in re.findall(r"[\w.-]+", q.lower())
            if w
            not in "a in of the for papers new that on with i can to how are".split()
        ][:12] or [q.lower()]
        score = sum(
            func.coalesce(
                func.nullif(
                    func.sign(
                        func.strpos(Paper.body, w) if pg else func.instr(Paper.body, w)
                    ),
                    0,
                ),
                0,
            )
            for w in words
        )
        if pg:
            score = score + func.ts_rank(
                func.to_tsvector(text("'english'"), Paper.body),
                func.websearch_to_tsquery("english", q),
            )
            if env("EMBED_MODEL"):
                from worker import encode

                score = score + func.coalesce(
                    1 - Paper.vec.cosine_distance(encode([q])[0]), 0
                )
        stmt = stmt.where(score > 0.25).order_by(score.desc())
    if mode == "saved":
        stmt = stmt.where(Paper.id.in_(st.get("bookmark", {})))
    if mode == "following":
        from sqlalchemy import or_, exists

        followed = list(st.get("follow", {}))

        def matches(field):
            if pg:
                from sqlalchemy.dialects.postgresql import JSONB, array

                return field.cast(JSONB).has_any(array(followed, type_=String))
            entries = func.json_each(field).table_valued("value")
            return exists(
                select(1)
                .select_from(entries)
                .where(entries.c.value.in_(followed))
                .correlate(Paper)
            )

        if not followed:
            return dict(items=[], next=None)
        stmt = stmt.where(
            or_(
                *(
                    matches(field)
                    for field in (
                        Paper.data["authors"],
                        Paper.data["categories"],
                        Paper.data["analysis"]["tags"],
                    )
                )
            ),
            func.coalesce(Paper.data["withdrawn"].as_boolean(), False) == False,
        )
    stmt = stmt.order_by(Paper.date.desc(), Paper.id)
    order_key = None
    if mode not in ("latest", "saved", "following") and not q:
        snapshot = snapshot or time.time()
        info["snapshot"] = snapshot
        order_key = (u.id, mode, category, author, since, depth, difficulty, snapshot)
    prior = cached_page(s, order_key, cursor, limit) if cursor else None
    if continuous:
        # Pin the daily issue, then page through the rest without loading the catalog.
        issue = guest_feed.edition()
        hidden = set(st.get("hide", {}))
        featured = [d for d in issue["items"] if d["id"] not in hidden and not d.get("withdrawn")]
        if visit:
            # Keep the order stable across pages of one visit.
            featured.sort(key=lambda d: hashlib.sha256((visit + ":" + d["id"]).encode()).digest())
            # Surface papers indexed after the edition was created immediately.
            excluded = hidden.union(d["id"] for d in featured)
            arrivals = s.scalars(stmt.where(Paper.added > issue.get("created", snapshot),
                                            Paper.id.notin_(excluded))
                                 .limit(3))
            featured = [r.data for r in arrivals] + featured
        info["guestEdition"] = issue["day"]
        info["featuredCount"] = len(featured)
        info["suggestedTopics"] = []
        prefix = featured[cursor:cursor + limit + 1]
        data = prefix
        if len(prefix) <= limit:
            exclude = hidden.union(d["id"] for d in featured)
            tail = stmt.where(Paper.id.notin_(exclude)).offset(max(0, cursor-len(featured)))
            batch = [r.data for r in s.scalars(tail.limit(limit + 1 - len(prefix)))]
            more = len(batch) + len(prefix) > limit
            batch = batch[:limit-len(prefix)]
            # Rank inside a fixed page so changing interests cannot rearrange other pages.
            context = set()
            for kind in ("like", "bookmark", "read"):
                context.update(list(st.get(kind, {}))[:12])
            ids = {d["id"] for d in batch}
            items = {d["id"]: d for d in batch}
            if context:
                items.update({r.id: r.data for r in s.scalars(select(Paper).where(Paper.id.in_(context)))})
            ranked = rank(items, st, "for-you", {}, suggestions=info["suggestedTopics"])
            data = prefix + [d for d in ranked if d["id"] in ids]
            if more:
                info["moreCatalog"] = True
    elif prior is not None:
        data = prior
    elif mode in ("latest", "saved", "following") or q:
        data = [x.data for x in s.scalars(stmt.offset(cursor).limit(limit + 1))]
        if mode == "following":
            data = [
                dict(
                    d,
                    reason="Following "
                    + next(iter(tokens(d) & set(followed)), "a topic"),
                )
                for d in data
            ]
    else:
        pop = (
            dict(
                s.execute(
                    select(Event.target, func.count())
                    .where(
                        Event.kind.in_(["like", "bookmark"]),
                        Event.stamp > time.time() - 604800,
                    )
                    .group_by(Event.target)
                ).all()
            )
            if mode == "trending"
            else {}
        )
        if mode == "trending":
            stmt = stmt.where(Paper.id.in_(list(pop)))
        candidates = list(s.scalars(stmt.limit(2000)))
        if mode == "for-you":
            interacted = set().union(
                *(st.get(k, {}) for k in ("bookmark", "read", "like", "hide"))
            )
            if interacted:
                candidates.extend(
                    s.scalars(stmt.where(Paper.id.in_(interacted)).limit(150))
                )
        if mode in ("for-you", "implementable", "high-potential"):
            candidates.extend(
                s.scalars(
                    stmt.where(
                        Paper.data["analysis"]["scope"].as_string() != None
                    ).limit(80)
                )
            )
        semantic = {}
        if mode == "for-you" and env("EMBED_MODEL"):
            vec = interests(s, u.id, u.prefs.get("reset_at", 0))
            if vec.any():
                if pg:
                    candidates.extend(
                        s.scalars(
                            stmt.order_by(None)
                            .where(Paper.vec != None)
                            .order_by(Paper.vec.cosine_distance(vec.tolist()))
                            .limit(100)
                        )
                    )
                semantic = {
                    x.id: float(vec @ x.vec) for x in candidates if x.vec is not None
                }
        items = {x.id: x.data for x in candidates}
        if u.prefs.get("reset_at"):
            st["bookmark"] = {
                e.target: e.value
                for e in s.scalars(
                    select(Event).where(
                        Event.user == u.id,
                        Event.kind == "bookmark",
                        Event.stamp > u.prefs["reset_at"],
                    )
                )
            }
        info["suggestedTopics"] = []
        ordered = rank(items, st, mode, pop, semantic, info["suggestedTopics"])
        cache_order(order_key, ordered)
        data = ordered[cursor : cursor + limit + 1]
    if (c := s.get(Credential, u.id)) and data:
        keys = {d["id"]: personal.identity(c, d) for d in data}
        owned = s.scalars(
            select(Breakdown).where(
                Breakdown.user == u.id,
                Breakdown.paper.in_(keys.keys()),
                Breakdown.status == "ready",
            )
        )
        found = {
            r.paper: r.result["analysis"]
            for r in owned
            if keys[r.paper][2:] == (r.version, r.config)
        }
        data = [
            dict(d, analysis=found[d["id"]]) if d["id"] in found else d for d in data
        ]
    return dict(
        **info,
        items=[preview(d) for d in data[:limit]],
        next=cursor + limit if len(data) > limit or info.get("moreCatalog") else None,
    )


def is_owner(u):
    sub = env("ADMIN_GOOGLE_SUB", "").strip()
    return bool(re.fullmatch(r"[0-9]{1,64}", sub) and u and not u.password
                and u.name == "google:" + sub)


def owner(req: Request, s=Depends(session)):
    # Never create a guest account on a failed dashboard request.
    token = req.cookies.get("pf")
    login = s.get(Login, digest(token)) if token else None
    if not login or login.expires <= time.time() or not is_owner(s.get(User, login.user)):
        fail(403, "Owner access required")


@api.get("/admin/access", dependencies=[Depends(owner)])
def access():
    return {"owner": True}


@api.get("/admin/jobs", dependencies=[Depends(owner)])
@api.get("/admin/ingestion/status", dependencies=[Depends(owner)])
@api.get("/admin/dashboard", dependencies=[Depends(owner)])
def dashboard(s=Depends(session)):
    from dashboard import report
    return report(s)


class Viewed(BaseModel):
    paper: str = Field(min_length=1, max_length=200)


@api.post("/views")
def record_view(body: Viewed, u=Depends(current), s=Depends(session)):
    if pg:
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    if not s.scalar(select(Paper.id).where(Paper.id == body.paper)):
        fail(404, "Paper unavailable")
    s.execute(insert(PaperView).values(day=guest_feed.today(), user=u.id,
                                      paper=body.paper).on_conflict_do_nothing())
    s.commit()
    return True


app.include_router(api)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/ready")
def ready(s=Depends(session)):
    return {"ok": s.scalar(select(1)) == 1}
