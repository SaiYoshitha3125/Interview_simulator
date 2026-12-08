# Adaptive Technical Interview Simulator

A full-stack web app (FastAPI + React) where each coding question is chosen from the candidate's earlier answers.
Everything an interviewer cares about, such as questions, tests, difficulty, role profiles, invites and engine settings,
is stored in the database and editable from the admin console while the app is running.

## What you get

**Students**
- Create an account (or take an exam as a guest with an invite link) and choose a **course**: Data Structures & Algorithms, Python Programming, SQL & Databases, plus any course you add.
- Browser IDE (Monaco, bundled so it works offline) with *Run tests* and *Submit*. Hidden tests never reveal inputs or expected values. SQL questions show the schema and run against a real SQLite database.
- Partial credit: tests passed, approach (AST analysis) and efficiency all count, with a hint such as "edge cases failed".
- Live skill panel with confidence ranges and a "why this question?" explanation (both can be switched off by the admin).
- **Book a live meeting with a mentor**: pick a mentor, pick a free time slot, get a meeting link that unlocks 10 minutes before the start. Cancel from *My meetings*.
- *My results*: score, grade, marks and a full report for every exam taken.

**Admin console (`/admin`)**
- **Reports**: every student's exam score, ability estimate, grade, marks, time and date, with filters by course, search, sortable columns, grade distribution, per-course and per-subject averages, top and lowest scores, a list of registered students who have **not** taken an exam, **CSV download** and a printable view.
- **Students**: all accounts with exam counts, best and last score, and mentor sessions.
- **Courses / Subjects / Questions**: create new technical courses and edit problems, tests, difficulty and SQL fixtures live. JSON import/export.
- **Mentors / Bookings**: add mentors, generate availability slots by date range, see and complete bookings. Each booking gets a private Jitsi Meet room unless the mentor has a fixed Zoom/Meet/Teams link.
- **Invites**: one-time links per candidate with course, role label, question limit and subject weights.
- **Settings**: stopping rules, scoring and grading scale, pass mark, marks per question, attempt limits, booking rules, engine tuning, what candidates can see.
- **Sessions**: watch an interview live and **verify the ledger**. **Calibration** flags questions whose real difficulty differs from the assigned one.

Changes apply to *new* interviews immediately. A running interview keeps the settings it started with, so its record stays replayable.

## Scores, marks and grades

Every finished exam is saved to the database (`ExamResult`) and shown in the reports:

| Field | Meaning |
|---|---|
| **Marks** | Credit earned per answered question (0 to 1) x *marks per question* (default 10). Example: 45 / 60. |
| **Score (0-100)** | Credit earned, with harder questions counting more (weight 1 to 2.5). This is the headline number and drives the grade. |
| **Ability estimate (0-100)** | The adaptive model's cautious estimate of the student's level. It stays below the score after few questions. Switch the headline to it with the `score_method` setting. |
| **Grade** | A / B / C / D / F from the score (defaults 80 / 65 / 50 / 35, editable). Pass mark default 50. |

## Colours

Dark theme: `#0E1C21` background, `#18241C` panels, `#4B5E68` borders, `#838F94` muted text, `#F2F4F5` text, `#E5A91A` primary buttons, `#5B5237` tags.
Light theme: `#C9DFEA` background, `#0E3C52` text, `#5B142F` headings, `#8F1D48` primary buttons, `#C84376` accents, `#2F7B9E` links, `#3C5E14` success, `#A66D1A` warnings.
The amber you gave as `#A66D1` is only five digits, so `#A66D1A` is assumed. Change `--warn` in `frontend/src/styles.css` if you meant another digit. The palettes have no error colour, so errors use tints of the burgundy/pink (light) and a soft rose (dark). The theme follows the system setting and the toggle in the top bar remembers your choice.

## Run it

Requirements: Python 3.10+, Node 18+ (Linux/macOS/WSL recommended).

```bash
# 1. backend  (http://localhost:8000, API docs at /docs)
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export ADMIN_PASSWORD='choose-a-password'                  # Windows: set ADMIN_PASSWORD=...
uvicorn app.main:app --reload --port 8000

# 2. frontend, development mode  (http://localhost:5173, proxies /api to :8000)
cd ../frontend
npm install
npm run dev
```

Single-server mode: run `npm run build` in `frontend/`, then start only the backend. It serves `frontend/dist` at
http://localhost:8000. A pre-built `dist/` is included in this zip.

On first start the database is created and seeded with **3 courses, 8 subjects and 28 questions** (each with tests and a verified
reference solution) and two **sample mentors with slots for the next 5 days**. Replace the sample mentors under Admin > Mentors.
Set `AUTO_SEED=0` to start empty. **Upgrading from the earlier version:** just start the new code on your old database. Missing columns
are added, existing subjects move into a DSA course, and finished interviews are back-filled into the exam records.

Default admin login is `admin` / `admin123`. **Change it** with `ADMIN_USER` / `ADMIN_PASSWORD`.

| Variable | Default | Purpose |
|---|---|---|
| `ADMIN_USER`, `ADMIN_PASSWORD` | `admin`, `admin123` | Admin login |
| `JWT_SECRET` | generated in `data/` | Signs admin tokens |
| `DATABASE_URL` | `sqlite:///backend/data/app.db` | Any SQLAlchemy URL (for Postgres, also `pip install "psycopg[binary]"`) |
| `SANDBOX_MODE` | `subprocess` | `subprocess` (development) or `docker` |
| `SANDBOX_IMAGE` | `python:3.11-slim` | Image used in docker mode |
| `CORS_ORIGINS` | `http://localhost:5173` | Allowed origins in dev mode |
| `DATA_DIR` | `backend/data` | DB, signing key, JWT secret |

## Writing questions

A question is a function the candidate must define, plus tests. Test cases are JSON:

```json
{"args": [[2, 7, 11, 15], 9], "expected": [0, 1], "edge": false, "hidden": false, "weight": null}
```

- `edge: true` marks edge cases (default weight 2) and drives the "edge case" fault hint.
- `hidden: true` tests count towards the score but never show inputs or expected output.
- `compare: "sorted"` ignores list order (permutations, subsets).
- `difficulty` (b, −4…+4) and `discrimination` (a) place the question on the ability scale.
- `approach_patterns`: `{"recursion": true, "max_loop_depth": 1, "uses_any": ["deque"], "forbid_any": ["sorted"]}`.
- `reference_loop_depth`: deeper loop nesting than this lowers the efficiency score.
- `secondary`: `[{"subject_id": 1, "lambda": 0.2}]` gives weak evidence for another subject.

Use **Save & validate reference** after editing: it runs your reference solution through the sandbox against all tests.

## How the engine works

For each submission the server (1) parses the code and computes a risk score, (2) runs it in the sandbox, (3) builds a graded
response `r = 0.7·tests + 0.2·approach + 0.1·efficiency` plus a fault list, (4) updates a per-subject Gaussian belief with
a Kalman-style filter whose noise is `R₀/ω` (ω = evidence reliability, lowered for suspicious paste behaviour and thin
test coverage), (5) picks the next question by expected variance reduction on the subject with the largest
weight × uncertainty, and (6) appends every step to a SHA-256 hash chain whose final hash is signed with Ed25519.
The code lives in `backend/app/engine.py`, `evidence.py` and `ledger.py`.

## API overview

Candidate: `POST /api/sessions`, `GET /api/sessions/{id}`, `POST …/run`, `POST …/submit`, `GET …/report` (header `X-Session-Token`).
Admin (Bearer token from `POST /api/admin/login`): `/api/admin/{stats,subjects,questions,invites,settings,sessions,calibration,export,import}`.
Interactive docs: http://localhost:8000/docs

## Tests

```bash
cd backend && pytest
```
Covers: all 28 seeded reference solutions, SQL hard-coding protection, student accounts and exams, score/marks/grade, the admin report and CSV, mentor booking (double-booking, notice period, cancel), a full 12-question interview, ledger verification and tamper
detection, hidden-test secrecy, stale-submit protection, blank and syntax-error submissions, risk refusal, append-only
tables, admin CRUD, settings, invites, import/export, and calibration.

## Read before using with real candidates

- **The default sandbox is not a security boundary.** `subprocess` mode only applies CPU/memory limits and a risk gate. Real
  isolation needs `SANDBOX_MODE=docker` (no network, memory/CPU/PID limits, read-only filesystem). Docker mode is
  implemented but was **not tested** in the environment this was built in, so test it on your machine first.
- CPU/memory limits and per-test timeouts rely on Unix features. On Windows use WSL or Docker mode.
- Questions are Python functions or SQL (SQLite) queries. Other languages are not supported yet.
- Put the app behind HTTPS, change the admin password, and add rate limiting at your reverse proxy.
- SQLite is fine for a single server. Use Postgres for several workers.
- Student passwords are hashed (PBKDF2) and logins are rate-limited per process; for several workers add limiting at your reverse proxy.
- Mentor meetings default to public Jitsi Meet rooms. Anyone with the link can join, so use fixed Zoom/Meet/Teams links if you need access control.
- The engine defaults (R₀, σ_min, weights) come from a simulation with assumed evidence noise. Calibrate them on real
  submissions, and audit the telemetry rules for fairness (typing speed, assistive tools) before relying on them for hiring decisions.

## Layout

```
backend/app/   main.py  models.py  services.py  engine.py  evidence.py  sandbox.py  ledger.py  seed.py  routers/
backend/tests/ test_flow.py
frontend/src/  pages/ (Landing, Interview, Report)  student/ (Dashboard, Mentors, Meetings, Results)  admin/ (Reports, Students, Courses, Subjects, Questions, Mentors, Bookings, Invites, Settings, Sessions, Calibration)  theme.jsx
```
