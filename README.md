# STACKPILOT

> **AI-Powered Software Development Assistant**
> StackPilot indexes code locally, maps dependencies and computes potential impact. Optional model-assisted chat and guided edits use verified project context.

## Phase 2 release candidate

Start with the [handover and migration runbook](docs/PHASE_2_HANDOVER.md) and [test evidence](docs/PHASE_2_TEST_REPORT.md). Existing SQLite databases require a verified backup and an explicit upgrade to revision `0005` before startup. The developer database is awaiting separate approval. Never overwrite an existing environment file during setup.

Open a real project, select **Dependency Graph → Reindex project**, then select a symbol in **Impact Analysis**. Static analysis works offline. Model requests and project execution are disabled by default. Generated changes require explicit approval. The sample workspace is illustrative.

See the [graph and ranking contract](docs/PHASE_2_RETRIEVAL_CONTRACT.md) and [impact contract](docs/PHASE_2_IMPACT_CONTRACT.md).
---

## 🛠️ Architecture & Tech Stack

| Component | Technology |
|:---|:---|
| **Frontend** | Next.js 14+ / React, TypeScript, Tailwind CSS |
| **Code Editor** | Monaco Editor |
| **Backend API** | Python 3.13 + FastAPI, Pydantic, SQLAlchemy Async |
| **Database** | SQLite and Alembic 0005 verified locally |
| **AI Layer** | OpenAI, Groq or Gemini with explicit consent. Mock mode is offline |
| **Code Parser** | Tree-sitter for Python, TypeScript, JavaScript and Go |
| **Retrieval** | Function-level lexical scoring and disk fallback |
| **Future work** | Semantic ranking, agent tools, sandboxing and Git automation |

---

## 📂 Repository Structure

```
stackpilot/
├── backend/
│   ├── app/
│   │   ├── api/             # FastAPI REST & WebSocket routers
│   │   ├── agents/          # Reserved for future orchestration
│   │   ├── rag/             # Reserved for semantic retrieval
│   │   ├── code_parser/     # Tree-sitter visitors and logical identities
│   │   ├── tools/           # Future tool integration
│   │   ├── database/        # Async DB connection & session managers
│   │   ├── models/          # SQLAlchemy relational models
│   │   ├── services/        # Business logic & services
│   │   ├── config.py        # Pydantic settings
│   │   └── main.py          # FastAPI application entrypoint
│   ├── tests/               # Pytest suite
│   ├── Dockerfile           # Backend container
│   └── requirements.txt     # Python dependencies
├── frontend/
│   ├── app/                 # Next.js App Router (Layouts & Pages)
│   ├── components/          # Reusable UI elements (Navbar, Badges, Cards)
│   ├── editor/              # Monaco Editor integration
│   ├── chat/                # AI Chat & Citation components
│   ├── project/             # File Explorer & Project Manager
│   ├── services/            # API client service
│   ├── hooks/               # Custom React hooks
│   ├── lib/                 # Utility helpers
│   ├── Dockerfile           # Frontend container
│   └── package.json         # Frontend dependencies
├── docker-compose.yml       # Multi-service stack (DB, Backend, Frontend)
├── PROGRESS.md              # Phased build progression tracking
└── README.md                # Project documentation
```

---

## 🚀 Quickstart

### Prerequisites
- Node.js v18+ (Node 24 recommended)
- Python 3.11+ (Python 3.13 recommended)
- Docker & Docker Compose (optional for local SQLite mode)

### 1. Clone & Configure
```bash
[ -f .env ] || cp .env.example .env
```

### 2. Run Backend
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Backend runs at `http://localhost:8000`. API docs available at `http://localhost:8000/docs`.

### 3. Run Frontend
```bash
cd frontend
npm install
npm run dev
```
Frontend runs at `http://localhost:3000`.

### 4. Run via Docker Compose
```bash
docker-compose up --build
```

---

## 📜 Documentation Reference
- [PROGRESS.md](PROGRESS.md) — Phased Roadmap & Progress
- [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) — Architectural Design & Data Flow
- [PROJECT_REQUIREMENTS.md](PROJECT_REQUIREMENTS.md) — Functional Specifications
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — REST & WebSocket Endpoints
- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) — Relational Models & pgvector Schemas
- [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md) — Agent Loops, AST Parser, RAG Specs
- [SECURITY.md](SECURITY.md) — Sandboxing, Isolation, and Secret Controls
- [TESTING.md](TESTING.md) — Unit, Integration, and E2E Testing Strategy
- [DEPLOYMENT.md](DEPLOYMENT.md) — Production Deployment Guides
- [USER_GUIDE.md](USER_GUIDE.md) — End-User Handbook
