# QueryStudio — MySQL & MongoDB Compiler, Optimizer & Converter

A unified full-stack query engineering studio combining:

1. **MySQL Optimizer (SQL Query Doctor)** — Syntax validation, bad-practice detection (`SELECT *`, missing `WHERE`, large `IN`, leading wildcard `LIKE`, non-SARGable predicates, missing aliases), complexity metrics, `CREATE INDEX` recommendations, and automated query rewrites with before/after comparison.
2. **MySQL Compiler** — Interactive 5-stage visual pipeline: Query Input → Lexical Analysis → Interactive AST Graph → Schema Semantic Analyzer → Relational Algebra Tree & Unicode Expression.
3. **MongoDB Compiler** — Full 5-stage MQL compiler pipeline for `find()`, `findOne()`, `aggregate([...])`, `countDocuments()`, and `distinct()`, including MQL tokenization, AST tree, collection/field/type semantics, and Relational Algebra plans.
4. **MySQL ⇄ MongoDB Converter** — Bidirectional query translation between MySQL SQL and MongoDB MQL (`find`, `aggregate`, `INSERT`, `UPDATE`, `DELETE`) with transformation logs and compatibility warnings.
5. **Dark & Light Theme** — Single-click theme toggle in the top bar (and landing page), persisted across all views and React Flow graphs.

## Setup & Running Locally

### Backend (FastAPI + Python)
```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -v                   # runs 54 unit & API tests
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend (React + Vite + Tailwind + TypeScript)
```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173
npm run build               # type-check + production build
```

## Key API Endpoints
- `POST /api/optimize` (alias `/api/analyze-query`) — MySQL Query Doctor optimization & complexity analysis
- `POST /api/compile` — 5-stage compiler pipeline (`dialect: "mysql" | "mongodb"`)
- `POST /api/lex`, `/api/parse`, `/api/semantic`, `/api/relational-algebra` — Individual compiler stages
- `POST /api/transpile` — Bidirectional MySQL ⇄ MongoDB conversion
- `GET /api/schema/default` — Shared 8-table sample schema catalog
- `GET /api/health` — Health check

## Deployment (Vercel Backend + Cloudflare Pages Frontend)
- **Backend (Vercel)**: Set Root Directory to `backend` and Framework Preset to `FastAPI` (or leave default zero-config). Vercel automatically detects `backend/app/main.py` (`app`) and `backend/requirements.txt`, while `backend/.vercelignore` excludes local `.venv/` and caches. `*.pages.dev` is allowed by default; set `CORS_ORIGINS` env var for custom domains.
- **Frontend (Cloudflare Pages)**: Set Root Directory to `frontend`, Build command `npm run build`, Build output directory `dist`, and Environment Variable `VITE_API_URL=https://<your-vercel-backend>.vercel.app`.
