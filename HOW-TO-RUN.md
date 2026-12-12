# How to run Carpula on your PC

Carpula has two parts, and both must be running at the same time:

| Part | What it is | Address |
|---|---|---|
| **Backend** | Python (FastAPI): data, logins, prices | http://localhost:8000 |
| **Frontend** | Next.js: the website you click on | http://localhost:3000 |

This guide is for **Windows**. Setup takes about 10 minutes the first time and about 30 seconds after that.

---

## 1. Install the tools (once)

1. **Python 3.13**: https://www.python.org/downloads/
   During install, tick **"Add python.exe to PATH"**.
2. **Node.js 24 (LTS)**: https://nodejs.org/ (the default options are fine).

Open a **new** PowerShell window and check that both work:

```powershell
python --version
node --version
```

You should see `Python 3.13.x` and `v24.x`. If either says "not recognized", close PowerShell, open it again, and if that doesn't help, reinstall with the PATH option ticked.

You do **not** need to install PostgreSQL. This guide uses a simple file database (SQLite) that needs no setup.

---

## 2. Unzip the project

Unzip `carpula.zip` somewhere easy, for example `C:\carpula`. The commands below assume that folder, so change the path if yours is different.

---

## 3. Set up the backend (once)

Open PowerShell and run these one at a time:

```powershell
cd C:\carpula\backend
```

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\pip install -r requirements.txt
```

The last one downloads the Python packages and takes a minute or two.

### Create the settings file

```powershell
copy .env.example .env
```

```powershell
notepad .env
```

In Notepad, change these two lines, then save and close:

```
CARPULA_DATABASE_URL=sqlite:///./carpula.db
CARPULA_JWT_SECRET=paste-a-long-random-string-here
```

For the secret, any long random text works (32+ characters). This command makes one you can copy:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Leave `CARPULA_AI_ENABLED=false`. The app works fully without it; only the AI-written price explanation needs an Anthropic API key.

### Create the database and demo data

```powershell
.venv\Scripts\python -m app.cli init-db
```

```powershell
.venv\Scripts\python -m app.cli seed-demo
```

`seed-demo` adds about 80 students, 60 trips and seat requests, and **prints the demo password at the end**. Write it down.

---

## 4. Set up the frontend (once)

Open a **second** PowerShell window:

```powershell
cd C:\carpula
```

```powershell
npm install
```

This downloads the website packages and takes a minute or two.

---

## 5. Run it (every time)

You need **two PowerShell windows open at the same time**.

**Window 1, the backend:**

```powershell
cd C:\carpula\backend; .venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Wait until it says `Application startup complete`.

**Window 2, the frontend:**

```powershell
cd C:\carpula; npm run dev
```

Wait until it says `Ready`.

Then open **http://localhost:3000** in Chrome or Edge.

To stop either one, click its window and press **Ctrl + C**.

---

## 6. Sign in

Every demo account uses the password that `seed-demo` printed. It's also written in `backend\app\demo.py` as `DEMO_PASSWORD`.

| Email | Who | Try |
|---|---|---|
| `youssef@aui.ma` | Driver | Offer a ride, set a price, accept riders |
| `salma@aui.ma` | Rider | Find a ride, request a seat, My rides |
| `admin@aui.ma` | Admin | http://localhost:3000/admin (fuel prices, tolls, approvals) |

You can also **sign up** with any new `@aui.ma` email.

Tips:
- Each browser tab keeps its own sign-in, so you can be the driver in one tab and the rider in another.
- **Switch theme** (light/dark) is in the menu under your initials, top right.
- The design system page is at http://localhost:3000/brand.

---

## Problems?

| What you see | Fix |
|---|---|
| `python` or `npm` "is not recognized" | Reinstall with "Add to PATH" ticked, then open a **new** PowerShell window. |
| `running scripts is disabled on this system` (on `npm`) | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, answer `Y`, then try again. |
| "Address already in use" / port 3000 or 8000 busy | Something is already running there. Close the other window, or restart the PC. |
| The website loads but you can't sign in, or nothing loads | The backend window isn't running, or it shows a red error. Start window 1 again. |
| `no such table` | You skipped `init-db`. Run it from the `backend` folder. |
| You saved `.env` as `.env.txt` | Run `copy .env.example .env` from the `backend` folder instead of saving from Notepad's "Save as". |
| You want to start over with fresh data | Stop the backend, delete `backend\carpula.db`, then run `init-db` and `seed-demo` again. |

---

## Optional: run everything with Docker

If you have **Docker Desktop**, you can skip steps 3 to 5. Create a file named `.env` in the main `carpula` folder containing:

```
POSTGRES_PASSWORD=any-password-you-like
CARPULA_JWT_SECRET=a-long-random-string
```

Then run:

```powershell
cd C:\carpula; docker compose up --build
```

When it's up, load the demo data from a second window:

```powershell
cd C:\carpula; docker compose exec api python -m app.cli init-db; docker compose exec api python -m app.cli seed-demo
```

The app is then at http://localhost:3000.
