# Mentor AI

A private, single-owner mentor using React, FastAPI, SQLite, Chroma, and LiteLLM.

## Current behavior

The mentor answers directly, listens naturally, and offers relevant coaching. Ordinary answers are concise by instruction, without an application output-token cutoff by default.

Every reply is written for the owner: the mentor reads a living portrait (who they are, values, likes/dislikes, how they talk and want to be spoken to, who they want to become, what has and has not worked) and thinks before answering (REASONING_EFFORT, on models that support it). The portrait is learned in the background after every reply and every thumbs up/down, never delaying an answer, and can be read and edited under Settings → Personalization. To learn from older history once, back up and run `python scripts/build_portrait.py`. The separate analysis call now runs only when a message mentions a reminder, goal or rule. Tracker/goal status is kept out of replies unless ACC_PACKET_IN_PROMPT=true.

Full transcript history is browsable; the AI receives coherent recent turns, relevant older excerpts, attributed memories, and selected goals. Explicit action requests can execute; inferred proposals need approval. Completion comes from owner confirmation. Supported new recurring reminders use commitments and tracked occurrences.

Ordinary chat allows up to 4 minutes to start answer text (longer messages are first read through and the reply planned), then shows Retry. Started replies and research have separate timeouts. Failed partial replies remain available to copy but are not saved as completed answers. Research Retry reuses the approved plan. Stop removes the whole conversation turn; separately saved goals/reminders remain independently manageable.

The mentor never messages first: scheduled check-ins and proactive nudges are off (`ACC_PROACTIVE_ENABLED=false`). It may offer a reminder during a chat; one tap downloads a calendar event for your phone, or "Approve" keeps it in the app.

No password by default (`LOGIN_REQUIRED=false`). The app only answers on this laptop, its private Wi-Fi IP (e.g. `192.168.x.x`), a `.ts.net` (Tailscale) address, or `PUBLIC_ORIGIN`. **Anyone who can reach it can read everything, so never expose it through a public tunnel or Tailscale Funnel** without setting `LOGIN_REQUIRED=true` and running `python scripts/setup_owner_login.py`.

## Voice

Speech-to-text (Whisper large-v3-turbo, on the GPU when available) and the spoken voice (Kokoro-82M) run on this laptop. Install once:

```powershell
.venv\Scripts\python -m pip install -r requirements-voice.txt
.venv\Scripts\python scripts/setup_voice.py
```

The wave button next to the message box starts a hands-free conversation: speak, pause, and it replies aloud; talk over it or tap the circle to interrupt. Turn on "Wait until I’m done" to speak through long pauses and press "I’m done, reply" when finished. Short sounds mark whose turn it is. Until the laptop voice is installed, the browser voice speaks and transcription uses Groq.

The calendar holds your daily tick list and goals. The mentor sees them and may ask about one when a conversation touches it; only you tick items. The reply text still comes from the configured cloud model.

## Local setup

Dependencies were tested on Windows with Python 3.12. Vite 8 needs a supported Node 20.19+ or 22.12+ runtime. Linux installation and hosting have not been tested in this round.

This checkout already has private configuration. **Keep its existing .env; do not overwrite it with the example.** For a fresh checkout, copy .env.example, supply provider credentials, and run:

```powershell
python scripts/setup_owner_login.py
```

The password script is only needed with `LOGIN_REQUIRED=true`; it writes the password to .private/owner-login.txt and its salted hash to .env.

From the project root, using your Python environment:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open the address Vite prints, usually http://127.0.0.1:5173. Its API proxy keeps requests on one origin. Starting the backend runs migrations and schedulers; make a full backup first. Private API documentation endpoints are disabled.

Leave MAX_TOKENS unset for ordinary replies. ANALYZER_MAX_TOKENS=1000 limits structured analysis, not answer length. Provider limits still apply. Context fitting preserves the latest message and removes older complete turns when a known model window requires it.

Model names were preserved. The configured Gemini 2.5 fallback worked in bounded synthetic tests. Historical Gemini 2.0/1.5 defaults are retired. The configured DeepSeek alias was absent from its catalog and was not live-tested. Review availability before hosting; see the implementation notes.

## Checks

Use the disposable-copy runner; importing app.main directly initializes the database.

```powershell
python scripts/check_backend.py -q
python -m pip check
cd frontend
npm test
npm run build
```

Local regression checks mock generation. The authorized live evaluation is finished and its cumulative call allowance is exhausted. Do not rerun it without a new budget decision. Semantic calibration uses a copied index.

## Backup and recovery

For a full SQLite/Chroma/saved-encoder bundle, **stop the backend first**:

```powershell
python scripts/backup_db.py --full
```

Bundles go into .private/backups with checksums. They exclude .env and the owner password; preserve those separately and privately if needed. Default SQLite-only backups use SQLite's online backup API.

Restore into a new folder; existing folders are rejected and checksums are verified before extraction:

```powershell
python scripts/backup_db.py --restore PATH_TO_ARCHIVE.zip --output NEW_RECOVERY_FOLDER
```

Recovery supplies app/db and the saved encoder, not source, dependencies, or secrets. Pair it with this application version and privately configured credentials. Personalization also lets you preview and explicitly restore structured-memory versions; that restores facts, not the entire profile/transcript.

## Hosting later and known limits

Hosting selection and deployment are deferred. Later hosting needs persistent private storage, HTTPS, PUBLIC_ORIGIN set to the exact public origin, SESSION_COOKIE_SECURE=true, and frontend/API served on the same origin. Keep one worker: scheduler ownership and cancellation locks assume one application process. Old VPS scripts are historical and need review for the chosen host.

Cloud generation receives selected conversation context. Login protects app access; it does not prevent the configured provider from receiving generation context. Voice services and push notifications depend on their own configured services/subscriptions.

Synthetic quality checks do not replace personal feedback, and no live before/after latency baseline was captured. Legacy memories/index entries have incomplete provenance; new entries are attributed and chunked. Research uses bounded search snippets rather than verified full-page reading. The frontend bundle warning, React test scheduling warnings, and embedding-wrapper deprecation remain; checks/build pass. A push accepted immediately before a crash can leave an ambiguous receipt; persisted claims limit retries but cannot guarantee exactly-once external delivery.

