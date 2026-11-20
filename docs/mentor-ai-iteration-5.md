# Mentor AI — iteration 5: startup deadline and safe Retry

Implemented October 7, 2026, following the user's choice of a 30-second ordinary-chat startup deadline with visible Retry. This follows the full-history/selected-context work in [iteration 4](mentor-ai-iteration-4.md).

## In simple terms

Ordinary chat gets up to 30 seconds to start producing answer text. Preparation, provider selection, and fallback waiting share that allowance. If it expires, the app shows a clear error and **Retry**, keeping your question available. The browser also limits waiting when the API cannot be reached.

Once meaningful answer text arrives, this startup deadline is disabled. It does not cut an answer short at 30 seconds. Deep research keeps its separate service/provider allowances.

Retry reuses the original conversation turn. It preserves an unsent draft and avoids inserting your question or an already-created reminder again. If the server is still finishing cancellation, Retry remains available. A late confirmed saved reply clears the stale startup failure notice.

## Brief technical summary

- Add a validated `CHAT_STARTUP_TIMEOUT_SECONDS=30` setting and an `asyncio.timeout` preparation boundary. Carry the remaining allowance into the response iterator, then disable that timer on the first non-whitespace answer chunk.
- Return HTTP 504 for preparation expiry. Use a structured error frame when expiry occurs after streaming headers; empty/failed provider startup also produces a visible retryable failure rather than a successful empty reply. Protocol/thought markers do not count as answer text.
- Add a browser startup timer and cancellation guard for unreachable or stalled connections. Ignore late responses from the abandoned attempt. Keep already-started streams outside this deadline.
- Reuse turn IDs on Retry. Resume only an active turn with the same question and no saved assistant reply; completed, undone, conflicting, or wrong-session turns cannot be replayed. Make the shared user-message insert idempotent within its transaction.
- Reuse reminder action keys and existing goal deduplication. Deduplicate the same explicit rule on the same IST day. When a reminder retry returns an existing ID, load its actual saved date/time before describing it; a newly inferred relative date cannot misrepresent the existing reminder.
- Keep startup failures as app status rather than AI replies. Preserve original questions across delayed initial history loads, keep Retry after a cancellation race, and dismiss a stale notice when history confirms the reply. Preserve all action-bridge metadata when parsing stream proposals.

No production dependency, orchestration framework, or model switch was added.

## Checks

- **170 backend tests passed**, including preparation expiry and lease release, whitespace not ending startup waiting, a started answer continuing past the startup allowance, deep-research exemption, original-turn/user/reminder retry deduplication, truthful saved reminder time, rejected changed/completed turns, and same-day directive deduplication.
- **109 frontend tests passed**, including HTTP/stream startup errors, visible original-turn Retry, unsent draft preservation, browser expiry against an unreachable API, ignored late responses, Retry during server cancellation, and deep-research exemption. The full suite used four workers to avoid oversubscribing the local test machine.
- TypeScript and production build passed. Existing deprecation, React test, and bundle-size warnings remain.
- A disposable database migration copy preserved **862 messages, 130 goals, and 5 reminders**, returned integrity `ok`, and all 81 application/test Python files parsed. Original database SHA-256 stayed `2c836029c830547ea7099a4c03931cbd6d9bb7d17749446350294315666dcc7f`.
- Model integration was mocked and accidental live calls blocked. No live answer-quality, provider-cancellation/billing, or warm/cold latency benchmark was performed.

Repeat with `python scripts/check_backend.py -q`, and in `frontend`, `npm test -- --maxWorkers=4` / `npm run build`.

## Limits and next work

This bounds startup waiting; it does not make a healthy provider respond faster. Existing provider/read timeouts still apply after text starts. Server cancellation is cooperative, and a running background thread may finish its read after cancellation. Live cancellation still assumes one API worker. A Retry offered only in browser memory does not survive a full page reload; the saved question does.

Actual latency work remains: profile preparation, overlap independent reads, reduce unnecessary analysis, recover failed indexing off the reply completion path, and evaluate provider fallback timing. Broader memory validation, summary-race protection, semantic calibration, recurring accountability integration, and private login also remain pending. Hosting and a model change remain deferred.
