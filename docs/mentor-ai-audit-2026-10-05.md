# Mentor AI: response quality, latency, and repository audit

Audit date: October 5, 2026. Scope: this local backup, its configuration, SQLite/Chroma databases, backend request flow, frontend streaming/actions, schedulers, memory maintenance, tests, and deployment scripts. Application code, configuration, and database records were not changed. Added this report, a supplemental canvas source, and a read-only reproduction script.

## Assessment

The main problem is that the application repeatedly overrides your intent with mentoring behavior, supplies incomplete or unreliable context, and makes you wait for extra processing and animated text. The 900-token output ceiling is a real restriction, but removing it alone will not repair those problems. There is no evidence here of a cumulative token-spend quota; the restrictions are per-response output limits, history selection, prompt instructions, and character truncation.

My recommendation: fix response behavior and memory correctness first, remove the arbitrary answer ceiling in the same small iteration, then measure and simplify the latency path. Keep React, FastAPI, SQLite, and the existing provider integration. A rewrite is unnecessary.

## Audit approach and evidence limits

1. Trace user input through storage, memory retrieval, intent analysis, prompt construction, provider streaming, display, persistence, and summarization.
2. Read the active non-secret configuration and compare settings with actual callers.
3. Inspect stored conversations and negative feedback, and query aggregate database metadata using read-only SQLite connections.
4. Reproduce deterministic defects without external APIs or app startup.
5. Review adjacent reliability, security, scheduling, dependency, and deployment concerns; rank changes by benefit and risk.

This is a repository-wide source/configuration review with the deepest inspection on the response pipeline, not a claim that every UI component was exhaustively exercised. No paid model requests, server startup, database migrations, package installations, or deployments were performed. The local environment lacks backend dependencies and frontend node_modules, so full pytest, Vitest, typecheck, and build results remain unverified. All 76 Python application/test files parse successfully; syntax validity does not establish runtime correctness.

The supplied log is only 35 lines and contains no chat-stage timing records. The database is historical, with messages through October 2 and the last stored user message on September 27. Historical replies cannot be attributed conclusively to today's local source or model settings. The current code already contains some fixes for older failures.

## What your existing conversations show

- 862 messages: 125 user messages and 737 AI messages. Of the AI messages, 585 are labeled proactive, approximately 79% of AI output. 555 are `goal_stalled` messages.
- 557 proactive messages share the stored date September 12, 2026. This confirms a historical notification/chat flood. Newer source has handled-event deduplication, daily quotas, and a cooldown; the old flood does not prove those safeguards currently fail.
- All 130 goals are marked active. Three normalized title groups contain 12 excess duplicate rows. A normalized-title check exists in current goal creation, but it neither repairs old duplicates nor prevents semantically equivalent goals.
- 26 structured memories include seven dynamic memories. There are zero commitments and zero commitment instances. The five legacy scheduled tasks are all completed. The data model contains substantial goals/history but no current commitment tracking.
- 702 messages are archived. They remain in SQLite but are excluded from both ordinary history display and model history.
- Feedback contains 23 thumbs-down and 33 thumbs-up records. These are selected ratings, not a representative satisfaction survey.

Examples inspected:

1. An August 11 thumbs-down question asked what a proposed project would include technically. The reply talked about paralysis and asked motivational questions instead of describing the technical work. This is a clear failure to answer the request.
2. A September 9 thumbs-down greeting was redirected into a personal interrogation about being awake and what was going on in the user's head. Ordinary conversation was forced into coaching.
3. On September 12, the user asked the mentor to stop sending many messages. The reply promised to stop, but the code has no conversational action that persists a pause of proactive interventions. A reply should never claim a settings change that did not happen.
4. A September 15 reply made unsupported assumptions about age and confidently projected personal outcomes. The user immediately corrected the age. The subsequent reply retained a harsh interpretation instead of plainly incorporating the correction.
5. September 24 replies kept demanding an estimate of work hours even as the user corrected the meeting context. This shows a repetitive response strategy taking priority over understanding the new information.

There are also useful replies in the sample that acknowledge overload. Preserve that responsiveness while removing the blanket demand for a commitment or probing question. The objective is a mentor that listens, answers, and remembers accurately, with accountability when appropriate.

## Highest-priority findings

### 1. Answer restrictions and mentoring overrides compound each other

Evidence: `app/config/settings.py:37`, `app/prompts/dynamic_prompt.py:33`, `:57`, `:160`, `:244`, `app/services/cognitive_analyzer.py:165` and `:188`.

- `MAX_TOKENS` defaults to 900; the checked local .env has no override. Chat, analysis, summaries, extraction, consolidation, and research commonly inherit this same limit.
- The base prompt defaults to 3–6 sentences. It permits depth, but also mandates aggressive accountability, references to failures, and commitments. A stored strategy, queued question, protocol, and analyzer mode add further steering.
- Several modes explicitly withhold solutions. Low analyzer confidence switches the model into clarification. On analysis failure, a request without a question mark becomes `reflective_exploration`, even for “Give me a detailed implementation plan.”
- The analyzer sees only the first 1,000 characters of the latest message. The final answer model still receives the full message, but its assigned strategy may have missed the actual request at the end.

Recommendation: make answering the explicit current request the highest priority. Coaching, reflective questions, and accountability should follow the user's chosen purpose and consent. Remove the arbitrary 900-token answer ceiling and rigid default sentence guidance. Keep a distinct, structured extraction budget where useful. Do not blindly increase every background model call.

No provider `finish_reason` or usage is recorded, so it is not possible to establish which historical replies actually hit the output ceiling. Some bad replies are long enough to show that token count alone is not the explanation.

### 2. Dynamic memories disappear when accountability is enabled

Evidence: `app/prompts/dynamic_prompt.py:233`, `app/memory/memory_retriever.py:21` and `:84`.

The prompt includes `state_packet` OR `memory_context`. The identity section preserves stable and pattern memories, but dynamic memories are only in `memory_context`. A nonempty packet therefore drops ongoing projects and current circumstances. Even a packet saying 0/0 done triggers the omission. This is reproduced in `docs/audit_checks.py`.

Recommendation: include relevant dynamic memories independently of the state packet. Avoid repeating stable/pattern memories in both sections. A compact tracker is not a replacement for the user's ongoing story.

### 3. Semantic retrieval uses the wrong distance assumption

Evidence: `app/memory/vector_store.py:15`, `:41`, `:98`, `:113`; read-only inspection of `app/db/chroma/chroma.sqlite3`.

The filter describes its 0.65 threshold as cosine distance. The stored collection configuration explicitly says `space: l2`. Those distances are not interchangeable; the filter can reject relevant memories. Actual recall must still be measured.

Additionally, queries are cut at 400 characters. Entire user/AI exchanges are embedded as one document, without recency or current-session deduplication. The embedding model is designed for short text and normally truncates beyond 256 word pieces, so the ends of long exchanges may not contribute to retrieval. See the [model's official card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and [Chroma collection documentation](https://cookbook.chromadb.dev/core/collections/).

Recommendation: first calibrate retrieval against the existing metric using actual known memories. If moving to cosine, create/rebuild an index safely rather than changing only a comment or threshold. Then chunk long interactions, attach date/source metadata, exclude duplicate current-session context, and prioritize confirmed facts over old assistant interpretations.

### 4. Background reflection currently fails before the model call

Evidence: `app/services/reflection_agent.py:10` and `:68`.

The JSON example in `REFLECTION_PROMPT` has literal braces but is processed with `.format(conversation_block=...)`. It raises `KeyError`. The broad exception handler logs the error and returns, so reflection/profile updates silently fail. The isolated check reproduces this exact failure. Existing reflection rows demonstrate past operation, not that current code works.

Recommendation: escape the literal braces or insert the conversation without formatting the JSON example. Add one direct check for prompt construction. When restored, keep inferred goals as proposals rather than automatically adding them to the active goal list.

### 5. Accountability is not a consistent source of truth

Evidence: `app/accountability/engine.py:65`, `app/accountability/context_packet.py:49`, `app/main.py:441`, `app/routers/mentor_authority_router.py:35`, `app/services/task_service.py:28`.

- Every pending commitment today is labeled `DUE NOW`, without checking whether its time has arrived. The system prompt then instructs the mentor to challenge excuses for those items.
- Chat-extracted reminders go to `scheduled_tasks`; chat-extracted directives call MemoryManager directly. The separate directive endpoint also creates a commitment, so the two callers produce different state.
- The packet lacks a normal list of active goals and never renders the engine's `overdue` collection. Its budget-degradation parameters include unused knobs; its final fallback can exceed the requested budget.
- Protocol selection advertised as rule-first is tested in isolation, but the chat flow takes the analyzer's protocol instead of calling `select_protocol` with computed compliance.

Recommendation: use one shared write path for each action across chat and API callers. Distinguish due later, due now, overdue, completed, and unverified. Include the small set of user-confirmed active goals relevant to the question. Retain explicit confirmation for completion.

## Why it feels slow

### 6. Response startup waits for serial preparation and an extra model call

Evidence: `app/main.py:354–519`, `app/services/cognitive_analyzer.py:169–178`.

Before returning the stream, the request saves the message, loads structured memory, retrieves vectors, loads history, computes accountability, performs cognitive analysis, optionally searches, executes extracted actions, constructs the prompt, and counts tokens. Analysis can take up to its outer eight-second deadline; it is skipped only for a narrow set of short acknowledgments. Some SQLite work runs synchronously inside async request/scheduler functions. Vector initialization is lazy, so the first persistent chat also pays model-loading/index startup cost.

Recommendation: let the response model interpret ordinary messages itself. Run separate structured extraction only when the message actually requests an action, or after answering when appropriate. Start status streaming early. Parallelize only independent reads/searches, move blocking work off the event loop, and warm embeddings outside the first request if retrieval remains enabled.

### 7. The frontend imposes additional display time

Evidence: `frontend/src/components/chat/StreamingMessage.tsx:7`, `:74`, `:79`.

Text is revealed at about 90 characters/second, and completion waits until the animation catches up. A 1,800-character reply needs roughly 20 seconds of reveal time if received at once; a 2,700-character backlog needs roughly 30 seconds. This is a code-derived illustration, not a measured extra delay for every request. Provider streaming and animation overlap.

Recommendation: display received chunks immediately, optionally batching screen updates per animation frame. At minimum, flush all remaining text when the network finishes. Reparse/highlight markdown less frequently during streaming.

### 8. Fallbacks and completion work are poorly observable

Evidence: `app/services/gemini_service.py:33–69`, `:91–145`, `app/main.py:552–603`.

DeepSeek and Gemini fallbacks are attempted serially with a configured 45-second request timeout per attempt. Timeout/retry semantics depend on LiteLLM/provider versions; there is no explicit overall end-to-end deadline. Vector indexing is awaited before `[STREAM_END]`, after answer generation. Exceptions can still save partial answers as ordinary successful chat content.

Recommendation: use an overall deadline, intentional retry policy, and clear completed/interrupted/failed states. Keep durable reply storage reliable, but move derived vector indexing out of the completion path with a retriable pending-work marker. Record model, stage timings, time to first content, total time, usage, finish reason, and whether a fallback occurred. Existing LiteLLM supports observability; a new monitoring platform is not necessary. See [LiteLLM documentation](https://docs.litellm.ai/docs/) and [retry/fallback documentation](https://docs.litellm.ai/docs/routing).

Historical timing proxy: 115 paired user/reply insert intervals under ten minutes have a median of 11 seconds, an empirical p90 of 23 seconds, and a maximum of 99 seconds. These are database save intervals, not measured provider latency or time to first token. Recent pairs include 27- and 29-second waits for relatively short replies. They support the complaint but cannot allocate the delay between stages.

## Other improvements worth making

### Reliability and data preservation

- **Broken action routes:** goal approval posts to `/api/profile/goals`, while the backend implements `/api/goals`; Stop calls `/api/sessions/{hash}/revert`, which has no backend route. Source: `frontend/src/App.tsx:819`, `:996`, `app/main.py:854`. Correct the shared API contract and report failed actions visibly. The single global AbortController also does not track separate concurrent session streams reliably.
- **False success:** TaskService catches an insert error and returns -1; the router returns `status: ok` and the chat path can mark it auto-executed. The reproduction script confirms the -1 result. Propagate errors or explicitly reject failure IDs before telling the user an action succeeded.
- **Memory replacement risk:** extraction/consolidation accepts model JSON and `save_memories` deletes all previous memories before inserting the returned categories. A valid but incomplete response can commit a loss of omitted memories. Validate schema/completeness and preserve a recoverable prior version before replacing state. Do not treat assistant guesses as confirmed user facts.
- **Aggressive history compression:** summarization at 30 active messages keeps just ten. Both model history and UI history exclude archived messages. Provide full paginated transcript access independently of the context policy; retain enough recent detailed history and a summary. Archive only the successfully processed message range. Add a per-session summarization lock so overlapping active/idle summarizers cannot race and overwrite newer work.
- **Time inconsistencies:** SQLite `CURRENT_TIMESTAMP` is UTC, while several consumers subtract its naive value from naive IST. This introduces a 5.5-hour offset. The current user message is saved before querying the “last” message, also hiding the actual return gap. Preserve the previous timestamp before insertion and convert stored times consistently. History passed to analysis omits `created_at`. The engine's nominal seven-day inclusive range spans eight dates. Check-ins and tracker use different day boundaries.
- **Notification controls:** saved `push_enabled`, `max_per_day`, and `checkin_deadline` settings are not consumed consistently by their delivery/scheduling paths. The central dispatcher does not enforce the saved opt-out, and some callers omit the manager needed for per-user quiet hours. A failed push can be counted as sent because the helper returns the same value for success and nonfatal failure. Enforce preferences centrally and distinguish suppressed, failed, and delivered states.

### Security

The browser gate has a hardcoded PIN and trusts a localStorage boolean. The application backend has no authentication or ownership authorization around chat, memories, goals, deletions, or model-consuming endpoints. CORS does not establish API authentication. This is a confirmed application-level gap; exposure depends on whether the deployment proxy provides independent protection, which was not available to inspect.

Recommendation: for a personal deployment, use one simple server-side authenticated session or access layer protecting the whole API; authorize record ownership at that boundary. Add request/action schema validation, input/upload bounds, and protections against arbitrary unbounded research subqueries. Treat retrieved web content and remembered assistant text as untrusted context rather than instructions. Keep operational credentials and private database content out of public artifacts and logs. No credentials are included in this report.

### Simplification and maintenance

- DeepSeek/Gemini use `GeminiService`, while OpenRouter and Ollama duplicate much of the LiteLLM message/parameter handling. OpenRouter/Ollama ignore model overrides and omit the configured timeout. Consolidate the shared completion path rather than adding another orchestration layer.
- `ANALYZER_TEMPERATURE`, `ANALYZER_MAX_TOKENS`, `REASONING_EFFORT`, `SEMANTIC_MEMORY_TOKEN_BUDGET`, `ACC_PACKET_IN_PROMPT`, and `ACC_LEGACY_CONTEXT_FALLBACK` are declared but not wired into the relevant behavior. The analyzer currently inherits the .env temperature 0.9 and output limit 900 instead of its intended 0.1/400. Wire necessary settings and remove misleading ones.
- `mentor_prompt.py` is not the active chat prompt. README points readers at it, creating an easy way to edit the wrong behavior. Remove or label obsolete code and update documentation.
- Keep task scheduling, accountability, and proactive interventions behind consistent persistent deduplication and action semantics. Seven startup loops and process-local guards complicate multiple-worker operation. Do not increase Uvicorn worker count without giving one process ownership of scheduled work or introducing durable claims.
- Backend requirements are unpinned; deploy installs them each time and does not run tests before restarting. Add a reproducible dependency lock and a pre-deploy validation step. Preserve the existing safe SQLite backup approach, but verify restoration and include an explicit recovery/rebuild plan for vector storage.
- LangChain is used as a thin vector/embedding wrapper here. Consider native Chroma plus SentenceTransformers only after retrieval is correct and dependency/startup profiling supports removal. Replacing wrappers is lower priority than fixing answer quality.
- The monolithic App/main/MemoryManager files are large, but do not split everything merely for style. Extract the shared action and streaming boundaries when fixing the concrete defects above.

## Proposed iterations for discussion

### Iteration 1: get useful answers

Remove the ordinary-answer ceiling; prioritize explicit questions; remove compulsory coaching/questions; stop dropping dynamic memories; fix reflection prompt construction; make action outcomes honest; remove artificial reveal delay. Add a small evaluation set using existing negatively rated questions and anonymized scenarios.

Success checks: the technical project question gets a technical answer; an ordinary greeting stays ordinary; direct requests without `?` still get answers; corrections replace stale facts; long requests keep their important ending; deep answers finish naturally; failed task creation never reports success.

### Iteration 2: make memory and accountability trustworthy

Calibrate retrieval against the existing L2 index; then improve chunking and metadata if needed. Separate confirmed facts from inference. Align reminders/directives with commitment tracking. Review the 130 active goals with the user before archiving or merging anything. Preserve all transcripts and avoid reimporting historical reminder storms into conversational context. Persist “pause reminders” through an explicit, verifiable setting.

Success checks: retrieve a known relevant memory, honor a newer correction over an older assistant statement, show upcoming tasks without treating them as overdue, and keep quiet after an acknowledged pause.

### Iteration 3: measure speed and harden operations

Capture time to first content, generation time, retrieval/analysis/indexing time, fallback behavior, and truncation reasons. Compare normal chat with/without the analyzer and retrieval using the same representative inputs. Then reduce sequential work and unnecessary model calls. Verify authentication at the deployed boundary, data recovery, dependency locking, scheduler ownership, and frontend/backend action contracts.

Starting performance goals to negotiate: ordinary warm chats begin content within about three seconds, no added post-network typing delay, and optional analysis cannot hold every answer for eight seconds. These are proposed targets, not measurements or guarantees.

## Token policy I recommend

Remove the application's arbitrary chat-output limit by omitting the output-cap parameter when no explicit user/application cap is requested. Do not set it to zero or an enormous number. Provider defaults, model maximum output, and context-window limits still apply. If a provider's default is too low, select a supported explicit output allowance for that model and purpose.

Replace the fixed 6,000-token history target with model-aware context allocation: preserve the latest message, enough recent exchanges, relevant verified memory, a summary, and room for the answer. The current minimum of eight turns can already exceed 6,000 tokens; it is not a hard context-window safety check. Retain actual model context limits, action validation, authentication, and user notification controls. More irrelevant old context would increase latency without improving replies.

Avoid a model purchase or migration decision until the simpler pipeline is evaluated. The local config prefers DeepSeek for both analysis and chat, with Gemini fallbacks; that alone does not prove the primary model is the quality bottleneck. Test a small anonymized comparison only if the corrected pipeline still underperforms.

## Reproduction and next decision

Run `python docs/audit_checks.py` with any available Python interpreter. It reads the database in `mode=ro`, makes no provider calls, and executes isolated source functions with external services replaced. The audit run reproduced: reflection KeyError, missing dynamic context, future-task “DUE NOW” labeling, packet-budget overflow, incorrect imperative fallback mode, and task insert failure returning -1. This is not a substitute for the unrun integration suites.

The best next decision is whether to adopt answer-first mentoring and implement Iteration 1. My recommendation is yes: it addresses your actual complaints with a small set of targeted changes, while leaving model switching and broader cleanup for measured follow-ups. No application fixes or token-setting changes were applied during this audit.
