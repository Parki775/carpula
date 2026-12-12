# Carpula

Carpula is a ride-sharing app for **Al Akhawayn University (AUI)** students. It connects drivers and riders travelling between **Ifrane and other Moroccan cities** (Fez, Meknes, Rabat, Casablanca, Marrakech, Oujda and more).

Every trip gets a **fair price per seat**, calculated in code from distance, the car's fuel use, the approved pump price, highway tolls and driving time. An **AI agent (Claude)** explains that price in plain language. Riders see the fair price **next to the driver's own price**, with the difference, before they request a seat.

| | |
|---|---|
| Live app | https://carpula.vercel.app |
| API | https://carpula-api.onrender.com (`/docs` for the API reference) |
| Status page (KPIs) | https://carpula.vercel.app/status |
| Repository | https://github.com/Parki775/carpula |

**Team:** Mohammed El Moubaraki (Parki), Sophia, Aya, Kawtar, Abdo

---

## Project layout

| Path | What it is |
|---|---|
| `app/`, `components/`, `lib/` | Next.js 16 + React 19 frontend: student app `/`, admin console `/admin`, KPI page `/status`, design system `/brand` |
| `backend/app/` | FastAPI backend: users, trips, bookings, notifications, admin |
| `backend/app/pricing/` | Price flow: formula (`rules.py`), fuel & tolls, orchestrator, AI agent + harness |
| `backend/app/agents/fuel_watch.py` | Daily fuel price agent (proposes prices, an admin approves them) |
| `backend/tests/` | Unit and flow tests (fake AI agent, no network) |
| `backend/evals/` | Live 5x eval against the real Claude agent |
| `.github/workflows/` | CI/CD, the manual eval, the fuel check |
| `devops/` | Prometheus + Grafana (the 2 KPI panels) |

---

## Run locally

Full step-by-step guide for Windows: **[HOW-TO-RUN.md](HOW-TO-RUN.md)**. In short:

1. Install **Python 3.13** and **Node.js 24**.
2. Backend (one window):
   ```powershell
   cd backend
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   copy .env.example .env        # then edit: CARPULA_DATABASE_URL, CARPULA_JWT_SECRET
   .venv\Scripts\python -m app.cli init-db
   .venv\Scripts\python -m app.cli seed-demo
   .venv\Scripts\python -m uvicorn app.main:app --port 8000
   ```
   No PostgreSQL? Use `CARPULA_DATABASE_URL=sqlite:///./carpula.db`.
3. Frontend (second window, project root):
   ```powershell
   npm install
   npm run dev
   ```
4. Open http://localhost:3000.

With Docker instead: `docker compose up --build` (see the top of `docker-compose.yml`).

### Test login

| Email | Role |
|---|---|
| `youssef@aui.ma` | Driver (student) |
| `salma@aui.ma` | Rider (student) |
| `admin@aui.ma` | Admin (opens the admin console) |

All demo accounts share one password: `DEMO_PASSWORD` in [`backend/app/demo.py`](backend/app/demo.py). `seed-demo` also prints it. The hosted app loads these accounts automatically on start. Its free instance sleeps when idle, so the first request can take about a minute.

---

## Tests

### Unit and flow tests
```powershell
cd backend
.venv\Scripts\python -m pytest -q
```
118 tests run on in-memory SQLite with a **fake** AI agent, so they need no database, API key or network. `tests/test_units.py` holds focused unit tests: each calls one function (price formula, price label, price gap, route lookup, C5 filter…) and checks its result. More are in `test_pricing.py`, `test_config.py` and `test_kpi.py`. `tests/test_eval.py` checks the pricing criteria on fixed cases: C1 (the price is correct), C3 (bad inputs are refused, never guessed) and C4 (the driver's saved price is never changed). CI runs it on every push.

Frontend checks:
```powershell
npx tsc --noEmit
npm run build
```

### Live eval, 5 runs (real agent: Claude or Gemini)
```powershell
cd backend
$env:ANTHROPIC_API_KEY = "..."      # your own key; never commit it
.venv\Scripts\python evals/run_eval_5x.py
```
With Gemini instead (free tier): set `$env:GEMINI_API_KEY = "..."` and `$env:CARPULA_AI_PROVIDER = "gemini"`, then run the same command.
This uses one fixed case, **Ifrane → Rabat**: 200 km, 150 min, 3 seats, diesel 4.1 L/100 km at 15.89 MAD/L, 36 MAD tolls, so **80.43 MAD per seat**. It runs the real agent's price explanation 5 times through the production harness and checks criterion **C5** on each run: no invented numbers and no off-platform payment, contact details or links. It prints every run and `C5: X/5 passed`, saves `backend/evals/results.json`, and exits with an error if fewer than 4 of 5 pass.

On GitHub: **Actions → Eval (5x, real agent) → Run workflow**. It uses Gemini when the `GEMINI_API_KEY` secret is set, otherwise Claude with `ANTHROPIC_API_KEY`.

---

## Pipeline (CI/CD)

Defined in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

| When | What runs |
|---|---|
| **Every push and pull request**, any branch | `backend`: install, unit tests, eval (C1/C3/C4). `frontend`: `npm ci`, type check, production build. |
| **Push to `main`**, only if `backend` **and** `frontend` pass | `deploy`: the frontend deploys to **Vercel** (production) and the backend deploys to **Render** (deploy hook; Render builds `backend/Dockerfile`). |
| Manual (`workflow_dispatch`) | `eval.yml`: the live 5x eval with the real agent. `fuel-check.yml`: one run of the fuel price agent. |

A failing test on `main` means nothing deploys.

### Secrets and environment variables

GitHub → Settings → Secrets and variables → Actions:

| Secret | Used by |
|---|---|
| `VERCEL_TOKEN` | deploy: Vercel CLI |
| `VERCEL_ORG_ID` | deploy: Vercel project link |
| `VERCEL_PROJECT_ID` | deploy: Vercel project link |
| `RENDER_DEPLOY_HOOK_URL` | deploy: triggers the Render backend deploy |
| `ANTHROPIC_API_KEY` | `eval.yml` (and `fuel-check.yml`) |
| `GEMINI_API_KEY` | `eval.yml` and `fuel-check.yml` (free alternative; when set, they use Gemini) |

Runtime configuration, set in the hosting dashboards (never in code):

| Variable | Where | Value |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | Vercel | Public backend URL, e.g. https://carpula-api.onrender.com |
| `CARPULA_DATABASE_URL` | Render | Hosted demo: `sqlite:////app/carpula.db` (inside the service). Any Postgres URL works too. |
| `CARPULA_SEED_DEMO` | Render | `true`: reloads the demo accounts and trips on start (the free instance's disk is wiped on every restart) |
| `CARPULA_JWT_SECRET` | Render | Long random string (32+ chars). The backend **refuses to start** in production with the default. |
| `CARPULA_CORS_ORIGINS` | Render | `["https://carpula.vercel.app"]` |
| `ANTHROPIC_API_KEY` | Render | Anthropic API key (only if the AI is on) |
| `CARPULA_AI_ENABLED` | Render | `true` or `false`. Prices work either way; only the AI text needs it. |
| `CARPULA_ENV` | Render | `production` |

---

## How the price works

1. The driver posts a trip (from, to, car, seats).
2. Code validates the inputs and looks up the **approved** fuel price and highway tolls. Anything missing → "No price", never a guess.
3. Formula: `per seat = (km × L/100km ÷ 100 × fuel price + tolls + minutes × 0.5 MAD) ÷ seats`, cross-checked by a second, independent calculation.
4. The **AI agent** writes a 5-line explanation inside a **harness**: fixed prompt, JSON schema, timeout, retries, and the **C5 filter**. Every number must come from the inputs, and payment outside the app, contact details and links are blocked. If anything fails, the price is shown without the text. The agent never changes a price.
5. The driver keeps the fair price or sets their own. Once saved, it's locked.
6. Riders see both prices and a label (fair / above cost…) decided in code.

---

## AI agents: they look things up, code checks, an admin approves

The AI never sets a price. It finds the inputs on the web; code checks every figure against the pages it actually read in that run; an admin approves; then the formula prices the trip.

| Agent | Finds | Code checks | Admin console |
|---|---|---|---|
| Fuel | Morocco's diesel and petrol pump prices | 8-25 MAD/L, at most 2 MAD change, dated in the last 20 days, two websites agree | Fuel → Run a check now |
| Car | A car's combined consumption (L/100 km) and fuel | 2.5-20 L/100 km, a page it read quotes the figure | Car models → Look up a car |
| Toll | The ADM toll of each highway leg | 1-200 MAD, the ADM page it read quotes the amount (no sums) | Highway tolls → Check tolls with the AI |
| Price text | The 5-line explanation riders see | C5 filter: no invented numbers, no off-platform payment or contacts | (automatic) |

A driver whose car isn't listed types its make and model when posting. The car agent looks it up, an admin approves it, and the ride is priced automatically. Until then the ride shows "no price yet", never a guess.

Provider: `CARPULA_AI_PROVIDER=gemini` with `GEMINI_API_KEY` (free tier: code has Gemini read search result pages, then the pages themselves, since Google Search grounding needs a paid key), or Claude with `ANTHROPIC_API_KEY`. Try them from the command line: `python -m app.cli fuel-check`, `toll-check`, `car-lookup Dacia "Logan 1.5 dCi 95"`.

## Monitoring: 2 KPIs

| KPI | Measures | Worry if |
|---|---|---|
| **API error rate** (technical) | % of API requests in the last 24 h that ended in a server error (5xx) | **> 2 %** |
| **C5 pass rate** (agent) | % of AI outputs in the last 24 h that passed the C5 output filter | **< 90 %** |

Where to see them:
- **https://carpula.vercel.app/status**: public page that turns red past a threshold and refreshes every 30 s.
- **`GET https://carpula-api.onrender.com/kpi`**: the same numbers as JSON.
- **Grafana** (local, `docker compose up`, http://localhost:3001): the "Carpula KPIs" dashboard with these 2 panels.
