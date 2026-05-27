# AI Mentor System

A clean, modular, and feature-rich asynchronous backend for a personal AI mentor assistant that communicates via a React Web Client. It integrates dual-layer memory storage (SQLite + ChromaDB), real-time cognitive state analysis (internal monologue), background session summarization, and audio voice transcription.

---

## Architecture & Tech Stack

### Backend
- **Core Engine**: Python 3, FastAPI, Uvicorn
- **LLM Interface**: `LiteLLM` (unifying APIs for OpenRouter, Google Gemini, Ollama, etc.)
- **Semantic Vector Storage**: `ChromaDB` (via `langchain-chroma` and `SentenceTransformers` embeddings)
- **Structured Database**: `SQLite` (managing session histories, profile states, and memories)
- **Audio Transcription**: `httpx` (sending recordings to Groq Whisper Speech-to-Text API)
- **Configuration & Validation**: `Pydantic Settings` and `python-dotenv`

### Frontend
- **Framework**: React 19, TypeScript, Vite
- **Styling**: Vanilla CSS with modern layout and components (custom glassmorphism, responsive styles)

---

## Key Features

1. **Dual-Layer Memory Management (SQLite + ChromaDB)**:
   - **Structured Memory (SQLite)**: Tracks user contexts across three distinct tiers:
     - *Stable*: Long-term facts, background, location, preferences, and identity.
     - *Dynamic*: Active goals, current projects, challenges, and immediate focuses.
     - *Pattern*: Communication preferences, energy matching, and behavioral tendencies.
   - **Semantic Memory (ChromaDB)**: Stores past conversation turns and uses semantic vector similarity search (RAG) to dynamically fetch context on the fly during a chat session.
   
2. **Cognitive Analysis (Inner Monologue)**:
   - Before generating a reply, the backend uses a dedicated LLM call to perform cognitive state analysis. It determines:
     - The user's underlying state and intent.
     - The optimal conversation mode (`active_listening`, `deep_mentor_synthesis`, or `casual_chat`).
     - An internal thought process (monologue) that is streamed to the frontend before the final response.

3. **Asynchronous Streaming REST API**:
   - Streams response tokens chunks in real time using FastAPI `StreamingResponse` (`text/event-stream`).
   - Supports creating, renaming (marking manually named to bypass auto-naming), switching, and deleting chat sessions.

4. **Background Summarization Scheduler**:
   - A background task tracks inactive sessions. When a session is idle for longer than the cooldown period (default: 30 minutes), it automatically generates a high-quality conversation summary, records it, and deletes older messages to optimize storage.

5. **Audio Voice Transcription**:
   - Audio files are accepted and transcribed using Groq's Whisper API (`whisper-large-v3-turbo`).

---

## Project Structure

```yaml
.
├── app/                        # FastAPI Backend Application
│   ├── main.py                 # FastAPI application & REST APIs (sessions, streaming chat, transcription)
│   ├── config/
│   │   └── settings.py         # Configuration loader (Pydantic / .env)
│   ├── db/
│   │   ├── memories.db         # SQLite database storing session history, profiles, and structured memory
│   │   └── chroma/             # ChromaDB directory for semantic vector storage
│   ├── memory/
│   │   ├── memory_manager.py   # SQLite database controller (profiles, sessions, messages, summaries)
│   │   ├── memory_retriever.py # Prompt formatter for structured memories
│   │   ├── memory_extractor.py # Fact extraction helper
│   │   ├── memory_models.py    # Pydantic schemas for memory objects
│   │   └── vector_store.py     # ChromaDB interface (RAG / interaction history)
│   ├── prompts/
│   │   ├── dynamic_prompt.py   # Context-aware dynamic prompt assembler
│   │   └── mentor_prompt.py    # Base AI mentor personality prompt
│   ├── scheduler/
│   │   └── summarization_scheduler.py # Cooldown-based idle session summaries processor
│   ├── services/
│   │   ├── llm_service.py      # Abstract LLM Service
│   │   ├── openrouter_service.py # OpenRouter provider implementation
│   │   ├── ollama_service.py   # Ollama provider implementation
│   │   ├── router.py           # Core LLM provider routing logic
│   │   ├── cognitive_analyzer.py # State and intent analysis agent
│   │   └── groq_service.py     # Groq Whisper API audio transcriber
│   └── utils/
│       └── logger.py           # Application logging utility
├── frontend/                   # React Web Client App
│   ├── src/                    # Source files (components, styles, api, hooks)
│   ├── index.html              # Entry point HTML
│   ├── package.json            # Scripts and dependencies
│   └── vite.config.ts          # Vite configuration
├── scratch/                    # Utility scripts (testing, seeding)
└── requirements.txt            # Python dependencies
```

---

## Setup & Running Instructions

### Backend Setup

1. **Create and Activate a Virtual Environment**
   ```bash
   python -m venv venv
   ```
   - **Windows**:
     ```bash
     venv\Scripts\activate
     ```
   - **macOS / Linux**:
     ```bash
     source venv/bin/activate
     ```

2. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure Environment Variables**
   Create a `.env` file in the project root directory:
   ```env
   OPENROUTER_API_KEY="your_openrouter_api_key"
   GEMINI_API_KEY="your_gemini_api_key"
   GROQ_API_KEY="your_groq_api_key"

   MODEL_PROVIDER="gemini" # gemini, openrouter, or ollama
   DEFAULT_MODEL="gemini/gemini-3.5-flash"
   RESPONSE_FALLBACK_MODELS="gemini/gemini-2.5-flash,gemini/gemini-3-flash,gemini/gemini-3.5-flash"
   GROQ_AUDIO_MODEL="whisper-large-v3-turbo"
   ```

4. **Running the Backend Server**
   Start the Uvicorn FastAPI server:
   ```bash
   uvicorn app.main:app --reload
   ```
   The REST API docs will be accessible at `http://127.0.0.1:8000/docs`.

### Seeding User Profile Memory
If you want to pre-populate the assistant's memory database with your background, interests, career aspirations, fitness goals, and interaction preferences from Day 1 rather than starting from scratch, run the seeding script:
```bash
python scratch/seed_user_memories.py
```
This utility loads your custom context directly into `app/db/memories.db` for the local Web Client profile (`12345`).

---

### Frontend Setup

1. **Navigate to the frontend folder**
   ```bash
   cd frontend
   ```

2. **Install node dependencies**
   ```bash
   npm install
   ```

3. **Start the local Vite development server**
   ```bash
   npm run dev
   ```
   The React web application will be available at `http://localhost:5173`.

---

## Running Local Models (Ollama)

If you switch to `MODEL_PROVIDER=ollama`:
1. Ensure Ollama is installed and running on your system (`http://localhost:11434`).
2. Run your model locally first to pull and test it:
   ```bash
   ollama run qwen2.5:7b
   ```
3. Update `DEFAULT_MODEL` in `.env` (e.g., `ollama/qwen2.5:7b`). The backend will automatically route your chat and cognitive analysis queries to Ollama.
