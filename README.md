# 🧠 Mentor AI — Autonomous AI Mentor & Accountability Engine

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19.x-61DAFB.svg?logo=react)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-6.0+-3178C6.svg?logo=typescript)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/Vite-8.0+-646CFF.svg?logo=vite)](https://vitejs.dev/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Mentor AI** is an autonomous, context-aware AI mentoring and daily accountability platform. Unlike passive chatbots, Mentor AI actively partners in your personal and professional growth: tracking commitments with psychological friction protocols, running automated life audits, enforcing daily directives, scheduling proactive routines, synthesizing daily executive briefings, and maintaining a dual-layer cognitive memory architecture.

---

## 🌟 Key Highlights & Capabilities

### 1. 🛡️ Autonomous Accountability & Habit Tracking Engine
- **Commitments & Day Materialization**: Tracks recurring habits, one-time tasks, mentor directives, and scheduled check-ins. Daily instances automatically materialize per user timezone and quiet hours.
- **Skip Intent & Friction Protocol**: Skipping a commitment requires deliberate confirmation and a logged justification to prevent avoidance behaviors.
- **Real-Time State Computation**: Computes completion metrics, 7-day rolling compliance, active streaks, overdue items, repeated failure patterns, and stalled goals.
- **Proactive Intervention Schedulers**: Background workers deliver proactive nudge notifications via Web Push (VAPID) when inactivity or missed deadlines are detected.

### 2. 🧬 Dual-Layer Memory & Cognitive State System
- **Tiered Structured Memory (SQLite)**:
  - **Stable**: Long-term identity, values, location, core principles, background.
  - **Dynamic**: Active quarterly goals, current projects, immediate roadblocks.
  - **Pattern**: Communication preferences, energy rhythms, behavioral tendencies.
- **Semantic Vector Memory (ChromaDB + SentenceTransformers)**: Semantic retrieval-augmented generation (RAG) surfaces historical conversation insights on demand.
- **Memory Consolidation & Idle Summarization**: Automated background schedulers synthesize inactive chat sessions and consolidate long-term memories.

### 3. 🔍 Real-Time Inner Monologue & Reflection
- **Cognitive Analysis Pipeline**: Before formulating replies, an analyzer inspects user intent, psychological state, and selects an interaction mode (`active_listening`, `deep_mentor_synthesis`, or `casual_chat`).
- **Streaming Inner Monologue**: The mentor's internal reasoning process streams in real time as an collapsible accordion in the web client.
- **Reflection Agent**: Periodically inspects user progress, adjusts cognitive trait vectors, and updates behavioral models.

### 4. 📋 Life Audit & Mentor Authority Protocol
- **Life Audit Baseline Assessment**: Interactive onboarding and periodic calibration assessing sleep routines, distraction leakage, time loss, and core friction patterns.
- **Mentor Directives**: The assistant assigns actionable daily directives, validates compliance, and logs verification notes.

### 5. 🎙️ Multimodal & Speech Engine
- **Voice-to-Text (Groq Whisper)**: Ultra-fast voice input transcription powered by `whisper-large-v3-turbo`.
- **Device Speech Synthesis (Web Speech API)**: Instant, zero-latency, on-device neural voice playback using standard browser APIs (`window.speechSynthesis`).
- **Server Voice Fallback (Edge TTS)**: Opt-in server-side neural speech synthesis (`/api/audio/tts`) for browsers without local voice support.

### 6. 🇮🇳 IST Accountability & Timezone System
- **Accountability Day**: All daily tracking, streaks, and check-ins operate in Indian Standard Time (IST, UTC+05:30) with a `02:00` AM day rollover boundary handled by `tracker.accountability_day()`.

### 6. 💻 Premium React 19 Web Client
- **Interactive Calendar & Timeline**: Unified day/week/month views with habit checklists, status toggles, and milestone tracking.
- **Command Palette & Keyboard Navigation**: Quick navigation, instant session switching, and shortcut dialogs (`Cmd/Ctrl + K`).
- **Security Passcode Gate**: Client-side privacy lock protecting your personal mentoring journal.
- **Executive Daily Briefing**: Dedicated morning briefing cards with progress synthesis, focus areas, and motivational directives.

---

## 🏗️ Architecture & Tech Stack

```mermaid
flowchart TB
    subgraph Frontend ["Frontend (React 19 + TypeScript + Vite)"]
        UI[Glassmorphic UI / AppShell]
        Chat[Streaming Chat & Inner Monologue]
        Cal[Interactive Calendar & Accountability Tracker]
        AudioClient[Audio Recorder / Edge TTS Player]
        PushClient[Service Worker & Web Push]
    end

    subgraph Backend ["Backend (FastAPI + Uvicorn)"]
        Router[LLM Router / LiteLLM]
        DynPrompt[Dynamic Prompt & Token Budgeting]
        CogAnalyzer[Cognitive State Analyzer]
        AccEngine[Accountability & State Engine]
        Schedulers[Background Schedulers]
        SearchSvc[DuckDuckGo & Deep Research Service]
        GroqSvc[Groq Whisper STT]
        TtsSvc[Edge TTS Engine]
    end

    subgraph Storage ["Storage Layer"]
        SQLite[(SQLite: Structured Memories, Commitments, Goals, Routines)]
        Chroma[(ChromaDB: Vector Embeddings & RAG)]
    end

    UI <-->|REST & SSE Stream| Backend
    Chat <-->|SSE Stream /api/chat/stream| DynPrompt
    DynPrompt <--> CogAnalyzer
    DynPrompt <--> Router
    AccEngine <--> SQLite
    Schedulers <--> SQLite
    DynPrompt <--> SQLite
    DynPrompt <--> Chroma
```

| Layer | Technologies |
|---|---|
| **Backend Core** | Python 3.10+, FastAPI, Uvicorn, Pydantic v2, Pydantic-Settings |
| **LLM Orchestration** | LiteLLM (Gemini, DeepSeek, OpenRouter, Local Ollama) |
| **Vector Database & RAG** | ChromaDB, LangChain, SentenceTransformers (`all-MiniLM-L6-v2`) |
| **Relational Storage** | SQLite (WAL mode, foreign keys, structured schemas) |
| **Audio & Speech** | Groq Whisper STT (`whisper-large-v3-turbo`), Microsoft Edge TTS |
| **Notifications** | PyWebPush (VAPID standard Web Push protocol) |
| **Search & Research** | DuckDuckGo Search (`ddgs`), Autonomous Deep Research Planner |
| **Frontend Core** | React 19, TypeScript, Vite, React Markdown, Highlight.js, Rehype/Remark |

---

## 📁 Project Structure

```
mentor-ai/
├── app/                                 # FastAPI Backend Application
│   ├── main.py                          # FastAPI app entry point, lifespans & primary REST APIs
│   ├── accountability/                  # Accountability & Commitment Engine
│   │   ├── engine.py                    # Real-time state computation (streaks, overdue, compliance)
│   │   ├── tracker.py                   # Day materialization, instance status & skip friction
│   │   ├── store.py                     # SQLite CRUD for commitments & instances
│   │   ├── context_packet.py            # Token-budgeted state packet generation for system prompts
│   │   ├── profile_metrics.py           # Historical completion rate metrics & summaries
│   │   └── models.py                    # Data classes & schemas for accountability entities
│   ├── config/
│   │   └── settings.py                  # Pydantic BaseSettings & .env configuration
│   ├── db/                              # Data storage directory (SQLite databases & Chroma store)
│   ├── memory/                          # Multi-Tier Memory Subsystem
│   │   ├── memory_manager.py            # Unified SQLite controller (sessions, goals, profiles, audits)
│   │   ├── memory_retriever.py          # Structured memory prompt injection
│   │   ├── memory_extractor.py          # Fact & preference extractor from dialogues
│   │   └── vector_store.py              # ChromaDB vector store interface
│   ├── prompts/
│   │   ├── dynamic_prompt.py            # Token-budgeted context assembler
│   │   └── mentor_prompt.py             # Core mentor persona and system instructions
│   ├── routers/                         # Modular FastAPI Routers
│   │   ├── tracker_router.py            # /api/tracker (Day view, commitments, instances, skip intent)
│   │   ├── mentor_authority_router.py   # /api/mentor (Directives, compliance, authority status)
│   │   ├── life_audit_router.py         # /api/audit (Baseline lifestyle evaluation & reset)
│   │   ├── routine_router.py            # /api/routines (Scheduled & custom routines)
│   │   └── task_router.py               # /api/tasks & /api/tasks/push-subscription
│   ├── scheduler/                       # Background Async Schedulers
│   │   ├── accountability_scheduler.py  # Daily deadline checks & proactive nudge triggers
│   │   ├── routine_scheduler.py         # Automated routine execution worker
│   │   ├── summarization_scheduler.py   # Idle chat session compression & summarization
│   │   ├── memory_consolidator.py       # Long-term memory synthesis scheduler
│   │   └── task_scheduler.py            # Proactive task reminders
│   ├── services/                        # External Integrations & LLM Services
│   │   ├── router.py                    # Multi-provider LLM router & fallback handler
│   │   ├── cognitive_analyzer.py        # Intent, emotion, and internal monologue generation
│   │   ├── daily_briefing_service.py    # Executive morning progress briefing generator
│   │   ├── reflection_agent.py          # Periodic user trait reflection & adaptation
│   │   ├── research_service.py          # Deep web research executor
│   │   ├── search_service.py            # Live DuckDuckGo search integration
│   │   └── groq_service.py              # Groq Whisper audio transcriber
│   └── utils/
│       └── logger.py                    # Structured logging utility
├── frontend/                            # React 19 + TypeScript + Vite Application
│   ├── src/
│   │   ├── components/                  # UI Components
│   │   │   ├── Calendar.tsx             # Interactive Calendar & Habit Tracker
│   │   │   ├── DailyBriefingCard.tsx    # Morning executive briefing component
│   │   │   ├── LifeAuditWizard.tsx      # Life Audit questionnaire wizard
│   │   │   ├── MentorDirectivesBanner.tsx # Daily directives & compliance badge
│   │   │   ├── PasscodeGate.tsx         # Privacy lock overlay
│   │   │   ├── RoutineLauncher.tsx      # Routine action bar
│   │   │   ├── RoutineSettings.tsx      # Routine configuration modal
│   │   │   ├── chat/                    # Chat components (Composer, MessageItem, InnerMonologue)
│   │   │   ├── layout/                  # Shell, Sidebar, ChatHeader, CommandPalette
│   │   │   ├── settings/                # Settings modals (General, Personalization, Speech, Push)
│   │   │   └── ui/                      # Reusable UI primitives
│   │   ├── context/                     # Theme & state providers
│   │   ├── hooks/                       # Custom hooks (speech, audio recording, keyboard shortcuts)
│   │   ├── styles/                      # Modular CSS stylesheets
│   │   └── types/                       # TypeScript interfaces & types
│   ├── index.html                       # Web entry point
│   ├── package.json                     # Frontend scripts & dependencies
│   └── vite.config.ts                   # Vite configuration & dev proxy
├── tests/                               # Backend Pytest Test Suite
│   ├── conftest.py                      # Test fixtures & test DB setup
│   ├── test_accountability_scheduler.py # Tests for accountability cron & nudges
│   ├── test_backend.py                  # Integration tests for core endpoints
│   ├── test_context_packet.py           # Context packet formatting tests
│   ├── test_engine.py                   # Accountability engine rule tests
│   ├── test_tracker.py                  # Instance status & skip friction tests
│   └── test_tracker_router.py           # HTTP router tests for /api/tracker
├── scripts/                             # Utility & Database Maintenance Scripts
│   ├── backup_db.py                     # SQLite automated backup utility
│   ├── dedupe_goals.py                  # Goal deduplication script
│   └── test.sh                          # Unified test runner script
├── requirements.txt                     # Production Python dependencies
└── requirements-dev.txt                 # Developer / testing Python dependencies
```

---

## 🚀 Getting Started

### Prerequisites
- **Python**: `3.10` or higher
- **Node.js**: `18.0` or higher (with `npm`)
- **API Keys** (one or more):
  - [Google Gemini API Key](https://aistudio.google.com/) *(recommended)*
  - [DeepSeek API Key](https://platform.deepseek.com/)
  - [OpenRouter API Key](https://openrouter.ai/)
  - [Groq API Key](https://console.groq.com/) *(for Whisper voice transcription)*

---

### 1. Backend Setup

1. **Clone the repository and enter the directory:**
   ```bash
   git clone https://github.com/your-org/mentor-ai.git
   cd mentor-ai
   ```

2. **Create and activate a virtual environment:**
   - **Linux / macOS:**
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```
   - **Windows (PowerShell):**
     ```powershell
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   pip install -r requirements-dev.txt
   ```

4. **Configure Environment Variables:**
   Copy the example configuration file:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` with your API credentials and preferred model provider:
   ```env
   # LLM Provider Configuration ('deepseek', 'gemini', 'openrouter', or 'ollama')
   MODEL_PROVIDER=gemini
   DEFAULT_MODEL=gemini/gemini-2.5-flash
   GEMINI_API_KEY=your_gemini_api_key_here

   # Speech-to-Text via Groq Whisper
   GROQ_API_KEY=your_groq_api_key_here
   GROQ_AUDIO_MODEL=whisper-large-v3-turbo

   # Web Push Notifications (Optional - VAPID keys)
   VAPID_PUBLIC_KEY=your_vapid_public_key_here
   VAPID_PRIVATE_KEY=your_vapid_private_key_here
   VAPID_SUBJECT=mailto:admin@example.com
   ```

5. **Start the FastAPI Backend Server:**
   ```bash
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
   - Interactive Swagger API docs: `http://127.0.0.1:8000/docs`
   - Health check: `http://127.0.0.1:8000/health`

---

### 2. Frontend Setup

1. **Navigate into the frontend directory:**
   ```bash
   cd frontend
   ```

2. **Install Node dependencies:**
   ```bash
   npm install
   ```

3. **Run the Vite Development Server:**
   ```bash
   npm run dev
   ```
   The client will be running at `http://localhost:5173`.

---

### 3. 🌐 Production Deployment & Platform Notes

- **Backend Location Independence**: Database paths are anchored automatically via `app/config/paths.py`. Starting `uvicorn` from any directory cleanly resolves `app/db/memories.db` and ChromaDB embeddings.
- **Speech Engine**: Spoken responses synthesize directly on the client via `window.speechSynthesis` (Web Speech API). On iOS/Safari, enhanced neural voices can be downloaded in *Settings → Accessibility → Spoken Content → Voices*. Note that spoken audio plays while the app is active in the foreground; background/closed reminders arrive as Web Push notifications.
- **Production Server Topology**: Run `uvicorn` behind Apache 2.4 reverse proxy with `--workers 1` (single process keeps all 7 background schedulers synchronized and avoids duplicate pushes/locks).
- **HTTPS & Web Push / PWA**: HTTPS (e.g. via Certbot) is mandatory for persistent microphone access (`getUserMedia`), Web Push, and PWA installation. On iOS 16.4+, Web Push requires the PWA to be added to the Home Screen (`Add to Home Screen`).
- **Automated Deploy Script**: Use `bash scripts/deploy.sh` on the VPS to build the static frontend (`/var/www/mentor`), update dependencies, and restart `mentor-api.service`.

---

## 🦙 Running Local Offline Models (Ollama)

You can run Mentor AI completely locally with Ollama:

1. Install and launch [Ollama](https://ollama.com/).
2. Pull your model of choice:
   ```bash
   ollama pull qwen2.5:7b
   ```
3. Update `.env`:
   ```env
   MODEL_PROVIDER=ollama
   DEFAULT_MODEL=ollama/qwen2.5:7b
   ```
The backend will route all reasoning, cognitive state analysis, and dynamic responses to your local Ollama instance.

---

## 📡 REST API Reference

| Endpoint | Method | Description |
|---|---|---|
| **Chat & Streaming** | | |
| `/api/chat/stream` | `POST` | Streams assistant responses with cognitive inner monologue (SSE) |
| `/api/chat/research_execute` | `POST` | Executes multi-step deep research and compiles findings |
| `/api/feedback` | `POST` | Logs user thumbs up / thumbs down feedback on assistant responses |
| **Accountability & Habits** | | |
| `/api/tracker/day` | `GET` | Retrieves materialized habits and commitments for a given date |
| `/api/tracker/week` | `GET` | Returns 7-day completion heatmap data |
| `/api/tracker/instances/{id}/skip-intent` | `POST` | Returns psychological friction prompt before allowing habit skips |
| `/api/tracker/instances/{id}/status` | `POST` | Updates instance state (`done`, `skipped`, `missed`, `pending`) |
| `/api/tracker/commitments` | `GET` / `POST` | Lists or creates recurring habits, check-ins, or directives |
| `/api/tracker/commitments/{id}` | `PUT` / `DELETE`| Updates or deactivates a commitment |
| `/api/tracker/state` | `GET` | Computes full accountability metrics (streaks, overdue, compliance) |
| **Mentor Authority & Directives**| | |
| `/api/mentor/status` | `GET` | Retrieves mentor authority level, compliance score, and directives |
| `/api/mentor/directives` | `POST` | Assigns a new daily directive |
| `/api/mentor/directives/{id}/verify`| `POST` | Updates directive status (`verified` or `failed`) with notes |
| **Life Audit Assessment** | | |
| `/api/audit/status` | `GET` | Checks if the user completed the baseline Life Audit |
| `/api/audit/submit` | `POST` | Submits baseline audit; seeds cognitive traits & starting goals |
| `/api/audit/reset` | `POST` | Resets life audit profile for recalibration |
| **Daily Executive Briefing** | | |
| `/api/briefing/today` | `GET` | Retrieves today's cached executive briefing |
| `/api/briefing/generate` | `POST` | On-demand generation/refresh of today's progress briefing |
| **Routines** | | |
| `/api/routines` | `GET` / `POST` | Lists or creates scheduled / manual user routines |
| `/api/routines/{id}/trigger` | `POST` | Manually triggers a routine session |
| **Audio & Speech** | | |
| `/api/audio/transcribe` | `POST` | Transcribes uploaded voice recordings via Groq Whisper |
| `/api/audio/voices` | `GET` | Lists available Edge TTS neural voices |
| `/api/audio/tts` | `GET` | Streams synthesized MP3 audio for given text |
| **Memories & Profile** | | |
| `/api/memories` | `GET` / `POST` | Retrieves or creates structured memories (`stable`, `dynamic`, `pattern`) |
| `/api/memories/{id}` | `PUT` / `DELETE`| Updates or removes a structured memory item |
| `/api/profile/cognitive` | `GET` | Returns psychological and behavioral trait profile |

---

## 🧪 Testing & Code Quality

### Backend Unit & Integration Tests
Run the complete backend test suite using `pytest`:
```bash
# Run all tests
pytest

# Run tests with output logs
pytest -v -s

# Run specific test modules
pytest tests/test_tracker.py
pytest tests/test_engine.py
pytest tests/test_accountability_scheduler.py
```

### Frontend Tests & Type Checking
```bash
cd frontend

# Run TypeScript type checker
npm run typecheck

# Run Vitest test suite
npm run test

# Run ESLint linter
npm run lint
```

---

## 🔒 Security & Data Privacy
- **Local-First Storage**: All conversation transcripts, structured memories, and vector embeddings reside in local SQLite and ChromaDB databases under `app/db/`.
- **Passcode Gate**: Sensitive personal mentoring transcripts can be locked behind a client-side passcode.
- **Configurable LLM Routing**: Full flexibility to run 100% locally with Ollama for zero data leakage.

---

## 📄 License
This project is open-source software licensed under the **MIT License**.
