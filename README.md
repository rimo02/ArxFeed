# ArxFeed

[Open ArxFeed](https://arxfeed.vercel.app) · [Privacy](https://arxfeed.vercel.app/privacy.html)

Research discovery through vertical reels. Open http://localhost:3000 and use the mouse wheel, touch, arrows or Space. Open QLoRA and expand the original diagram to see the caption and PDF page. Open [Schanuel’s conjecture](http://localhost:3000/?paper=schanuel) for a proof sketch and independent verification link. Use More for collections, highlights, notes, comparisons, topic follows and feedback. Guest data lives in the database and is linked to a cookie.

## Discover papers

For You starts with the daily edition and continues through the catalog. Following collects papers from topics and authors you follow. Latest sorts by publication date and lets you refresh when the index updates. Swipe sideways or press the left and right arrow keys to change feeds. Scroll vertically to read the next paper.

The production API uses CATALOG_FEED=1 and GUEST_PREVIEW=0. Guest readers can browse without connecting a model. The daily selection has a separate analysis budget. Other papers show excerpts when an analysis is unavailable. The metadata pipeline checks arXiv while the API is active and during the scheduled daily run. The initial PostgreSQL import in apps/api/backfill.py is a one-time operation, independent of the ongoing refresh.

## Personal AI analysis

1. Register or sign in under Profile. Open Settings → Your AI provider (on mobile, Profile → Settings).
2. Choose OpenAI, Anthropic or Gemini. Enter a model ID that supports JSON output and enough context, and paste the corresponding API key. Set a daily request cap (default 10, maximum 500).
3. Automatic preparation is selected by default for new keys. Leave it checked to prepare the current For You post and up to three upcoming arXiv papers after a short pause. ArxFeed warms the figure cache in parallel and submits one AI request at a time in feed order. This can spend credits on papers you skip. Other feeds request analysis after four seconds on an active reel or upon opening a Deep dive. Uncheck the option for manual AI requests only.
4. Preparation follows the visible personalized feed. Moving to another post replaces the queue and hiding the tab stops new work. Requests already sent may finish and be billed. Cached readings and previously started jobs are reused. The daily cap is enforced on the server across tabs. Licensed figure extraction does not use AI credits and can continue after the daily cap.
5. Review provider-reported token usage in Settings. Counts reset at midnight UTC. Requests include failed attempts. Token counts can be incomplete on errors. Your provider controls billing. Remove key deletes the credential. Account deletion removes private readings and usage as well.

The key is sent to the ArxFeed backend and encrypted at rest with Fernet. Operator access to the running server must be trusted. The key is never returned through profile/export or placed in a task payload. Local SQLite creates apps/api/local.key on first use. Protect it with OS permissions and store separately from DB backups. **PostgreSQL requires PAPERFLOW_KEY in the server environment for BYOK**. Generate a stable secret with the command below, store it in the protected .env or a secret manager and keep it out of logs and source control. Changing the key makes prior credentials unreadable. The web application does not need provider secrets.

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Analysis runs as a background API task. A private cache is keyed by account, paper, revision, provider, model and prompt. The API checks a quote against the indicated passage and numeric tokens against that quote. These checks cannot prove that a paraphrase is entailed or that the authors were first. A failed response requires manual retry to avoid surprise charges. If the API process stops, a stale task becomes retryable after about five minutes.

## Finding arXiv papers

Search accepts keywords, an arXiv ID, or an arxiv.org abstract/PDF URL. Leave the optional filters blank for archive-wide discovery. Applying an author, category, date, depth or difficulty filter searches the saved collection. An identifier resolves the current indexed version through a local hit or OAI GetRecord. Keyword results use arXiv Atom, with a fallback to OpenAlex filtered to arXiv locations. Only canonical arxiv.org identifiers are accepted. Queries may reach both services. The fallback can lack version, abstract or category metadata and is labeled accordingly. Set OPENALEX_API_KEY server-side for a separate optional quota.

GET /api/v1/live?q=... returns pages of 20 results. Pass the returned next as cursor and source as provider to continue. Identical queries share a lock and cached page IDs for an hour. ArxFeed respects Retry-After, pauses repeated searches during throttling, and can use prior matches when upstream services are offline. These protections cannot ensure availability for an uncached ID. GET /api/v1/archive reports the local count and last refresh. Search results and recent metadata remain in the database so bookmarks, notes and evidence links survive refreshes.

## Feed preparation

The default local API starts a background refresh loop. Set LIVE_FEED=0 to turn off the local loop. With REDIS_URL configured, run Beat and a worker instead. The pipeline checks recent metadata across all arXiv sets, initially from two days ago. A refresh processes up to six pages before yielding. Incomplete runs resume from the stored token. A completed run schedules its next check in 30 minutes. New papers are limited to recent submissions, and matching older records can receive revisions. There is no full-history download on startup.

Metadata normalization, revision checks, indexing and extractive post preparation run before publication. Latest uses a snapshot cutoff for new arrivals. Ranked feed pages reuse a compact, per-viewer post order for up to 30 minutes within a single API process. The browser preloads pages as the reader approaches the end. Following matches authors, categories and tagged concepts across the database. Optional model-backed batch processing uses separate operator configuration. Personal AI and licensed PDF extraction are demand-driven.

Source material for non-curated records without a key is grouped into an extractive reading guide using sentence cues. These excerpts can be incomplete or misclassified. Generated analyses use the abstract and, for eligible PDFs, up to 36,000 characters selected from the first 32 pages. The interface distinguishes abstract-only analysis from selected PDF passages. Evidence expands to exact quotes and page links. Missing details remain unavailable.

The figure viewer uses a nearby numbered caption and page geometry to identify an original embedded image or vector diagram. It prefers architecture and method captions. Cropping is heuristic and can miss figures or include adjacent text. Automatic PDF handling is restricted to recognized CC BY and CC0 records. A text fallback and original link appear otherwise. No synthetic paper illustrations are used. The bundled qlora.png is a crop of Figure 1, p. 3 of [QLoRA](https://arxiv.org/pdf/2305.14314v1#page=3) by Tim Dettmers, Artidoro Pagnoni, Ari Holtzman, and Luke Zettlemoyer, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Local development

Requires Python 3.11+ and Node 22. Run these PowerShell commands from the checkout. The core experience needs no credentials, Redis, or Docker.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r apps/api/requirements.txt
Set-Location apps/api
../../.venv/Scripts/python -m alembic upgrade head
../../.venv/Scripts/python -m uvicorn main:app --port 8000
```

In a second terminal at the checkout root run

```powershell
Set-Location apps/web
npm.cmd ci
npm.cmd run dev
```

For a production frontend build run `npm.cmd run build` and then `npm.cmd start -- --hostname 127.0.0.1` in apps/web. On Linux use .venv/bin/python and npm. The API serves [OpenAPI docs](http://localhost:8000/docs), /health and /ready. The frontend proxies /api to port 8000. Set API_URL **at frontend build time** to override. State-changing API requests need the X-ArxFeed header set to 1, the configured origin and session cookie. SQLite defaults to apps/api/paperflow.db when launched as above.

## Scheduled imports and PostgreSQL

Copy .env.example to .env if absent. Set DB_PASSWORD to a strong random alphanumeric value. Set ARXIV_AGENT to include operator contact information. Start Docker with Linux containers.

```sh
docker compose config --quiet
docker compose up --build -d
docker compose exec api alembic current
docker compose exec worker python worker.py rss
docker compose logs -f worker beat
```

The API runs migrations on startup. Compose creates separate persistent PostgreSQL and Redis volumes. It does not copy the local SQLite database. Run one Beat scheduler. Beat checks the all-category refresh schedule every five minutes and sweeps pending analyses every 30 minutes. RSS is optional. RSS checkpoints are keyed by category and day. Run targeted Atom import or an OAI backfill as needed.

```sh
docker compose exec worker python worker.py atom --term "cat:cs.CL AND ti:attention"
docker compose exec worker python worker.py oai --start 2026-12-01
```

OAI uses arXivRaw history directly across all sets, without per-paper Atom calls. The date selects metadata updates, not publication dates. The live feed does not require a manual backfill. A failed page can be retried with the same command while its continuation token remains valid. Expired tokens can require a restart. The SQLite-only archive.py CLI also supports bounded page counts. Large backfills can require hours, tens of gigabytes and permission from the machine owner. No complete archive is bundled. RSS carries announcement dates which can differ from first submission dates. API and OAI access can be throttled. Docker workers share a Redis mutex and cooldown, wait at least 3.1 seconds after each request, and back off on failures. Keep all importers on the same Redis database. The offline starter preparation scripts are provenance tools, outside the scheduled worker. Do not run them alongside active ingest workers. See [arXiv terms](https://info.arxiv.org/help/api/tou.html) and [metadata harvesting](https://info.arxiv.org/help/oa/index.html).

Without REDIS_URL the local API uses a shared file lock for arXiv requests. For Celery without Docker use a dedicated Redis database, set REDIS_URL in .env, and run the following from apps/api with the virtual environment activated in separate terminals.

```sh
python -m celery -A worker:queue worker --pool=solo -l INFO
python -m celery -A worker:queue beat -l INFO
python worker.py rss
```

## Configuration

- ORIGIN is the public web origin without a trailing slash. HTTPS enables secure cookies. DATABASE_URL can select postgresql+psycopg outside Compose. REDIS_URL selects the queue and shared limiter. CATEGORIES is comma-separated. RANK_WEIGHTS tunes relevance, recency, follows, positive affinity, analysis coverage and exploration in order.
- Optional GOOGLE_ID, GOOGLE_SECRET, GITHUB_ID, GITHUB_SECRET enable identity buttons. Register callback URLs `http://localhost:3000/api/v1/oauth/google` and `http://localhost:3000/api/v1/oauth/github` or their production equivalents. Scholar users can use their Google account. No Scholar identity or publication ownership verification is performed.
- ADMIN_KEY gates Settings → Admin and /api/v1/admin via Bearer authentication. Leave blank to disable. Do not expose secret values to the web container.
- AI_PROVIDER accepts openai, anthropic, gemini or ollama. Configure AI_MODEL and AI_KEY (optional for Ollama). AI_URL overrides the trusted OpenAI-compatible base including /v1. Ollama defaults to http://localhost:11434/v1 outside containers. Set DAILY_AI_CALLS above zero to allow processing and USD_PER_MILLION for a blended estimate. RETRIES controls exponential retries. Limits count attempts, cost estimates cover successful reported usage only. Use provider-side spending limits.
- Optional EMBEDDINGS=1 installs sentence-transformers when building Compose. Set EMBED_MODEL to a trusted 384-dimensional model such as sentence-transformers/all-MiniLM-L6-v2. Local installs require `pip install sentence-transformers`. The first run needs model access. PostgreSQL supports vector and text search. SQLite uses lexical retrieval. Both use real interactions and topic matches.
- Restart services after configuration changes. Keep .env out of source control.

## Architecture and evidence

- apps/web/app contains the Next.js App Router UI, typed API helpers, topic icons, original PDF figures, KaTeX and React Flow. TanStack Query fetches pages, Zustand manages dialogs. CSS snap and a bounded reel window handle navigation.
- apps/api/main.py handles FastAPI routes, Argon2 password accounts, OAuth, authorization and opaque sessions. db.py holds SQLAlchemy models and recommendation scoring. Versions are retained separately. Several entities including authors, evidence, analyses, notes and collections are represented using JSON or keyed interaction rows in this MVP.
- apps/api/ingestion.py implements RSS, Atom and OAI. worker.py schedules and batches work. novelty.py validates structured abstract excerpts and rejects unsupported excerpts, links and priority claims. It cannot independently establish novelty. The user’s auto-analysis setting controls generation on viewed reels. Operator-managed AI is separate and disabled by default.
- starter.json contains 52 arXiv records. announcements.json contains 24 additional CC BY 4.0 RSS announcements. Source titles, authors, arXiv identifiers, abstracts and licenses are retained. Whitespace is normalized. See [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). ArxFeed is independent of arXiv. Source papers remain subject to their respective rights. Review redistribution and attribution before public hosting.
- editorial.py provides 12 curated readings. schanuel.py adds one separately labeled formal result linking to [OpenAI’s scope document](https://github.com/openai/math/blob/0a7d702ba75db81ba09de7600adeefcd637588c1/lean/docs/382.md) and [MIT checks](https://math.mit.edu/~drew/schanuel/). The date is the report date. Explanatory art and examples are illustrative. Unaudited preprints and automated extracts are not verified scientific consensus.

## Verification

```powershell
.venv/Scripts/python -m pytest -q
Set-Location apps/web
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd test -- --workers=1
```

Browser tests require both services running on localhost. To use installed Chrome instead of downloading Chromium set `$env:CHROME='chrome'`. Tests create guest records, so use a development database. CI is in .github/workflows/test.yml.

## Production boundaries

Ranked feeds currently use a recent 2,000-record pool plus optional vector neighbors. Latest and search paginate the corpus by numeric offsets. Revisions, an expired order cache, or routing to a different API process can still shift page boundaries. Library preview/export shows up to 100 saves. Related links and the graph are inferred. The proof explanation is a sketch. Detailed readings depend on model access and available paper excerpts. There is no automated full-text rights review, exhaustive prior-art verification, verified institutional graph, generalized code verification, or complete cost accounting. The PWA manifest and icon cache require a connection for papers.

Before public deployment run integration tests with the intended PostgreSQL, Redis and model providers. Validate OAuth redirects, add email verification and recovery, harden CSP and distributed throttling behind a trusted proxy, set HTTPS and retention policies, monitor worker queues and backups, load-test search and pagination, and add independent review for generated scientific material. The initial Alembic baseline uses the current mapped tables. Freeze that baseline before evolving the schema.
