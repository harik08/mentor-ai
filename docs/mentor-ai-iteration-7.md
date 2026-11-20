# Iteration 7: remaining agreed implementation

Completed October 8, 2026. This closes the implementation scope chosen in the audit discussions. Hosting and model replacement remain separate decisions.

## Simple summary

The mentor now has clearer instructions for concise, useful answers and relevant coaching. It still analyzes every message before answering, as you requested. It can browse your complete history while sending only selected context to the AI. Actions and completion reports must match saved records.

The remaining work adds private login, recoverable memory/background jobs, recurring reminders and completion tracking, goal review at login, calibrated retrieval, reliable streaming/errors, and tested backup restoration. Your original backup has not been migrated in place or rewritten during development.

## What changed technically

**Reply quality and speed.** The analyzer receives the complete current request and shared temporal context. The answer prompt treats analysis as advisory and prioritizes the actual request. Ordinary answer output is uncapped by the application by default; concise wording is a prompt rule. Independent preparation runs concurrently, blocking database work is offloaded, and embedding work runs outside the response path. Provider wrappers share LiteLLM parameter, override, timeout, and history handling. Known context windows reserve answer room and remove older whole turns instead of clipping the latest request.

**Honest streams and recovery.** Typed JSON stream events separate text, action results, errors, and completion. Empty streams, provider truncation, silent EOF, and interrupted replies produce visible errors. Fallback can happen before answer text, but cannot silently combine two models' partial answers. Completed replies and durable vector jobs commit atomically in SQLite. Failed indexing retries with backoff. Research validates bounded plans/search results, limits concurrency, discloses snippet evidence, and reports missing sources. Research Retry retains the approved plan and turn.

**Memory you can inspect.** New structured facts record dates and owner/AI/legacy provenance; AI interpretations are labeled as such. Captured-source checks and compare-and-swap guards prevent stale background results from overwriting newer edits. Summaries archive only their captured message-ID range. Extraction/reflection stages have durable retry jobs and stage completion flags. Personalization offers version previews and explicit fact restoration with stale-version protection. Late Stop invalidates dependent summaries, derived facts/reflections, vector work, and pending jobs.

**Preserved semantic index.** Calibration ran on a copy of the existing 361-document squared-L2 index. All 12 known query/document pairs ranked first; the old 0.65 cutoff retained 10/12, while a 1.18 candidate separated these positives from six unrelated controls. The saved encoder accepts 256 tokens; new entries use 192-token chunks with overlap and source IDs, preserving important details at the end of long messages. Retrieval excludes new assistant-only chunks, recent duplicates, and invalid/deleted source records. A real copied-index smoke check saved eight chunks, retrieved a tail detail, removed the chunks on Stop, and verified the five original index files stayed unchanged.

Calibration queries used text from indexed user messages, so this is an initial calibration, not proof of broad paraphrase quality. Legacy entries retain incomplete provenance and are not retroactively rebuilt.

**Trustworthy actions and accountability.** Supported new recurring requests use the existing commitment schedule DSL and tracked occurrences. Retries reuse the canonical saved schedule. One-time reminder messages and delivery claims survive push failures; notification success requires an actual accepted push. Completion buttons write directly to the owner endpoint. Postpone asks for a future India time, clears prior delivery state, and creates a new occurrence message when due. Streaks are recomputed chronologically in transactions, including older corrections and late rollover. Nudges use the shared 02:00 India accountability rollover; missed schedule windows can recover after restart.

The central sender enforces opt-out, quiet hours, proactive quota, Pause, and persisted deduplication. Routines no longer create an extra unsolicited AI greeting on a timer. An accepted push followed immediately by a crash can still leave an ambiguous external receipt; the provider cannot supply an absolute exactly-once guarantee through the current API.

**Goal backlog review.** All old goals stay saved. Next login offers the full searchable list and optional AI suggestions with reasons. Confirming a chosen set archives unselected items reversibly; Keep Everything changes no goal records. A version guard rejects stale reviews. Chat context receives up to five relevant/recent active priorities, including new goals, without sending all 130 in every prompt.

**Minimal private access.** Server-enforced single-owner login uses a salted scrypt hash, opaque HttpOnly/SameSite session cookies, 30-day expiry, rotation/logout invalidation, and failed-login throttling. API ownership checks reject spoofed identities and foreign records. Mutations require the app header and matching origin. Inputs/history/uploads are bounded, private responses are not cached, and private reasoning/provider errors are not exposed as answers. The generated password is local in .private/owner-login.txt; only its hash is in .env. Neither belongs in source sharing.

**Repeatable setup and recovery.** Python dependency constraints capture the tested Windows Python 3.12 runtime; the npm lockfile captures frontend dependencies. Unused settings and the unused umbrella LangChain dependency were removed. The full backup tool uses SQLite's backup API, includes the original semantic index and encoder, excludes secrets, verifies SHA256 checksums, and refuses an in-place restore. README now documents login, local startup, checks, recovery, and future one-worker HTTPS hosting.

## Verification

- Backend: **215 passed**, run in a disposable copy with model generation mocked.
- Frontend: **121 passed across 30 files**; TypeScript/production build passed.
- Dependency consistency: pip check passed.
- Copied database migrations: original 862 messages, 130 goals, and five reminders preserved; SQLite integrity check passed.
- Actual full backup/restore: all original records matched and every bundled file checksum verified. Secrets were excluded.
- Original SQLite SHA256: 2c836029c830547ea7099a4c03931cbd6d9bb7d17749446350294315666dcc7f.
- Real encoder/index smoke: eight safe new chunks, tail retrieval and Stop deletion passed; original index unchanged.

Repeatable local commands are in [README](../README.md). Do not run bare backend tests against the backup checkout.

## Bounded live evaluation

Eleven synthetic end-to-end case executions used 24 generation calls, within the authorized 12-case allowance and estimated US$1 ceiling. Conservative reserved spend was approximately **US$0.29**, not an invoice total. Eight executions completed; three failed during initial connection/restricted-network attempts. No owner backup conversation text was sent. Successful first-answer text arrived in **3.49–5.23 seconds**, including the retained analyzer.

The final explicit-reminder case started in 3.72 seconds and saved the correct future reminder. The final technical case started in 3.80 seconds and completed in about 5.12 seconds. The first technical answer was still too verbose, so the prompt was tightened and retested; the later answer used one correct example and dropped the forced closing question. Other checks covered natural greetings/support, a current career correction overriding older context, respectful mentoring, and declining coaching.

These are available Gemini-fallback timings in an isolated synthetic database with semantic retrieval stubbed. They are **not** deployed primary-model timings or evidence of measured before/after improvement. Personal response quality still needs your feedback.

Pricing was checked against Google's [official pricing](https://ai.google.dev/gemini-api/docs/pricing). The evaluation is finished; do not make additional paid calls under its exhausted cumulative call allowance.

## Model availability and practical limits

All configured names remain unchanged, as requested. Gemini 2.5 Flash/Lite were listed and worked in the live checks. Historical Gemini 2.0 and 1.5 names in default fallback settings are retired; see Google's [official deprecations](https://ai.google.dev/gemini-api/docs/deprecations). The configured deepseek-chat alias was absent from DeepSeek's catalog and its current [pricing page](https://api-docs.deepseek.com/quick_start/pricing/). That is insufficient to prove the alias fails, so its actual access/quality remains unverified. It was excluded from paid tests because current pricing for that alias could not be verified. OpenRouter and Ollama paths have mocked parity checks, not live evaluation.

The original backup cannot prove old inferred memories or repair earlier lost summary detail. Structured-memory restoration does not roll back the entire cognitive profile or separately saved actions. Web research reads snippets. Scheduler/cancellation coordination assumes one process; do not deploy multiple workers. Real push delivery, cloud hosting, and Linux dependency installation remain untested.

Existing embedding-wrapper deprecation, React test scheduling warnings, and a 713 kB uncompressed frontend chunk warning remain. They did not fail checks. Replacing the embedding framework or splitting the frontend bundle is deferred until measurements justify it.

## Next use

The app has not been started against the owner's original data or deployed. A complete local backup is in .private/backups/mentor_data_20261008_035116_335375.zip and a verified recovery copy is in .checks/verified-backup-restore. Follow README when ready to run locally. Later, choose hosting and review model availability without silently changing the names you asked to preserve.

