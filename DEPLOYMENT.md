# ArxFeed sign-in and deployment

Production runs at https://arxfeed.vercel.app with Google callback https://arxfeed.vercel.app/api/v1/oauth/google. Deploy only apps/web to Vercel. Set API_URL to the Azure API origin and ORIGIN on Azure to the public Vercel URL. Keep existing PAPERFLOW_KEY and X-PaperFlow identifiers for compatibility.

## Free local pilot

Use [localhost](http://localhost:3000) on the existing Windows PC. No domain, hosting plan, Docker, Redis or cloud AI account is required. The API runs the daily scheduler while it is running. SQLite stores data under apps/api. Keep the database and local.key private and back them up together. Use the local callbacks below for sign-in.

Keep DAILY_AI_CALLS=0 and GUEST_AI_DAILY=0. Leave AI_KEY and GUEST_AI_KEY empty. These caps apply to server-funded jobs. Individual users can still opt into billable requests by connecting their own cloud keys. For no API charges use source excerpts or a locally installed Ollama model. Local inference uses the computer's resources.

When the services are stopped, start them in separate PowerShell terminals from the project root using the existing installation.

```powershell
Set-Location apps/api
$env:PAPERFLOW_LOCAL_MODEL="mistral:latest"
../../.venv/Scripts/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
Set-Location apps/web
npm.cmd start -- --hostname 127.0.0.1 --port 3000
```

The second command uses the existing production build. Run `npm.cmd run build` first if the build is missing or the frontend has changed. For the optional local model, run Ollama on loopback with the installed Mistral model and cloud features disabled. Omit PAPERFLOW_LOCAL_MODEL if you only want excerpts.

For a short public demo, [ngrok's free development domain](https://ngrok.com/docs/pricing-limits/free-plan-limits) can forward HTTPS to port 3000. This makes the app publicly reachable. Use a separate demo database without personal data, disable local inference for visitors, and keep the API and Ollama ports private. Register the assigned HTTPS origin and OAuth callbacks before testing. Stop the tunnel after the demo. The computer must stay awake. Free-plan traffic limits apply.

## Register clients

Use the exact address in the browser and the same origin in the API configuration. Choose separate development and production clients for isolation. Register the URLs below, replacing research.example.com with your real hostname.

| Provider | Local redirect | Production redirect |
|---|---|---|
| Google | `http://localhost:3000/api/v1/oauth/google` | `https://research.example.com/api/v1/oauth/google` |
| GitHub | `http://localhost:3000/api/v1/oauth/github` | `https://research.example.com/api/v1/oauth/github` |
| ChatGPT | `http://localhost:3000/api/v1/oauth/openai` | `https://research.example.com/api/v1/oauth/openai` |

1. In [Google Auth Platform](https://console.cloud.google.com/auth/clients), create or select a project. Configure Branding, Audience and contact details. Choose External for public users, add test users during testing and publish the audience when ready. Create a Web application client. Add the callback under Authorized redirect URIs. Store the client ID and secret as GOOGLE_ID and GOOGLE_SECRET. ArxFeed requests openid and profile. Complete any verification requested by Google before public launch.
2. In [GitHub OAuth Apps](https://github.com/settings/applications/new), create an OAuth App named ArxFeed. Enter the homepage origin and the callback URL. Register the app, copy the client ID and generate a client secret. Use GITHUB_ID and GITHUB_SECRET.
3. For [Sign in with ChatGPT](https://developers.openai.com/siwc/website), request partner access through your OpenAI representative. Register the exact callbacks the partner program permits. Use OPENAI_ID and, for a confidential client, OPENAI_SECRET. The implementation uses authorization code with S256 PKCE, a nonce, RS256 verification and a form-body secret for confidential clients. Confirm that method matches the registration before enabling it. An OpenAI API key cannot serve as a sign-in client.

OAuth identifies users by provider and stable account ID. Google, GitHub, ChatGPT and password sign-ins create separate profiles. There is no automatic account merging or subscription transfer.

## Local setup on Windows

In PowerShell at the project root, run one command per approved provider. Enter the credentials at the terminal prompts. Secrets are hidden. The commands update the git-ignored root .env file. Keep ORIGIN=http://localhost:3000 and use that hostname consistently.

```powershell
.\.venv\Scripts\python.exe scripts\setup_oauth.py google
.\.venv\Scripts\python.exe scripts\setup_oauth.py github
.\.venv\Scripts\python.exe scripts\setup_oauth.py openai
```

Restart the API once after saving credentials. The frontend reads the provider list from the API on reload. Use a new private window to test each provider. On return, check the profile, save a paper, sign out, sign in again using the same provider and confirm the saved paper is present. Test cancellation too.

## Single-server production setup

For a pilot, start with a Linux Docker host with 2 vCPUs, 4 GB RAM and persistent SSD storage. Monitor usage and increase resources for parallel PDF processing. This is a starting estimate. Leave local inference and optional embeddings off on a small host.

1. Use a [DigitalOcean Docker Droplet](https://docs.digitalocean.com/products/marketplace/catalog/docker/) or equivalent. Use SSH keys and restrict SSH to trusted administrators. Point an A record at the public IPv4 address. Only add AAAA if IPv6 works. Allow public TCP 80 and 443. Keep PostgreSQL, Redis, API and Next.js ports private. [Caddy](https://caddyserver.com/docs/automatic-https) handles HTTPS.
2. Transfer the source including both Compose files, Caddyfile and .env.example. Exclude local .env, databases, local.key, logs and node_modules. This creates a new PostgreSQL database. Local SQLite users are not migrated automatically.
3. From the project root on a **new** server, initialize a private configuration. This refuses to overwrite an existing .env. Substitute your hostname first.

```sh
umask 077
python3 - <<'PY'
from pathlib import Path
import base64, secrets
host = "research.example.com"
values = dict(SITE_HOST=host, ORIGIN="https://"+host,
              DB_PASSWORD=secrets.token_hex(32),
              PAPERFLOW_KEY=base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
with Path(".env").open("x") as out:
    for line in Path(".env.example").read_text().splitlines():
        name = line.partition("=")[0]
        print(name+"="+values[name] if name in values else line, file=out)
PY
```

4. Edit .env privately on the server. Enter production OAuth credentials, a contact address in ARXIV_AGENT and ADMIN_GOOGLE_SUB on the API only for the dashboard owner. Keep GUEST_AI_DAILY and DAILY_AI_CALLS at zero until you choose a budget. Never expose secrets as NEXT_PUBLIC variables. Back up PAPERFLOW_KEY separately and securely. Changing it without re-encryption makes stored user keys unreadable.
5. Start the stack with Docker Compose v2 or newer.

```sh
docker compose -f docker-compose.yml -f compose.production.yml config --quiet
docker compose -f docker-compose.yml -f compose.production.yml up -d --build
docker compose -f docker-compose.yml -f compose.production.yml ps
curl -fsS https://research.example.com/api/v1/profile
```

6. Check the providers list and repeat the browser tests. After editing .env, run the same Compose up command again to recreate affected containers. Keep the same project directory and volume names. Schedule off-host PostgreSQL backups, test recovery, monitor disk usage and provider spend, and prepare a privacy policy, terms and account-deletion information before opening registration publicly. Keep the server clock synchronized for token verification.

## Daily edition worker

The production Japan East job runs at 00:05 UTC. Only the scheduled worker uses
GUEST_AI_DAILY=45 and GUEST_AI_START=2026-12-20. Keep the web service budget at
zero. Each provider request consumes one reservation, even on failure. The worker
prioritizes untried papers and makes at most three attempts per paper. It retries
with a shorter prompt while keeping quote and number checks enabled.

The daily-v2:YYYY-MM-DD row in ingestion_jobs stores coverage in info.coverage
(verified, target, papers, requests, complete). Per-paper guest-work records
store attempts and error categories. An incomplete edition exits with a failure
status and retains the successful summaries. Check the next run before increasing
any budget. Missing papers, provider outages and quotas can leave excerpts.


## Production releases

The Vercel project arxfeed tracks main in rimo02/ArxFeed. Its root is apps/web. Push frontend changes to main to release them. Check the deployment for the commit in Vercel. The Azure API and scheduled job are separate releases.

The /admin route and the metrics API require a current Google session matching ADMIN_GOOGLE_SUB on the backend. Use the stable Google subject, never an email or password. Leaving this variable unset disables access. WORKER_RESOURCE_ID and WORKER_READER_CLIENT_ID identify the Azure job and managed identity with Reader scoped to that job. The Azure API serves only aggregate metrics and sanitized run information. Keep credentials out of Vercel and version control.
