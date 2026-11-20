# Mentor AI — iteration 3: explicit actions and approved proposals

Implemented October 7, 2026, following the user's choice: execute clear requests; require approval for inferred proposals.

## In simple terms

“Remind me to stretch tomorrow at 9” can create a reminder immediately. “I keep forgetting to stretch at 9” can produce a proposal, which stays pending until you approve it. A passing wish does not automatically become an assigned goal or rule. Missing reminder time requires clarification.

An action is labeled saved only after the database returns a valid ID. If the write fails, the mentor receives the failure result and the UI keeps the proposal pending with an error. The approval button for goals now calls the working endpoint. Repeated reminder approval uses the same database key, so a retry cannot insert the same reminder twice.

## Brief technical summary

- Add an action preparation boundary before chat writes. Accept supported string fields, discard model-supplied success flags/IDs, and distinguish `auto_execute` (intent) from `auto_executed` (verified result).
- Require the analyzer's explicit-request classification, a verbatim quote beginning the latest user message, and a conservative English creation-request check before automatic execution. Ambiguous wording and vague “yes” use proposal approval. This is a bounded request check, not a complete natural-language intent engine; complex clear requests may still require approval.
- Let the analyzer suggest occasional relevant goals or commitments without assigning them. Inferred commitments use the existing goal proposal card. Chat directives are written only for validated explicit rule/directive requests.
- Validate reminder title and full date/time in the shared writer, normalize offset timestamps to IST, and propagate database errors instead of returning `-1`. Use the existing absolute database path.
- Add a nullable reminder `action_key` with a SQLite unique index and transactional retry lookup. The chat writer and approval button use the same turn key. Legacy reminders remain intact.
- Reject blank goals and serialize existing normalized-title deduplication. Pass the proposed category and timeline through the working `/api/goals` endpoint.
- Pass actual action results into the reply prompt. Persist “scheduled” only for a successful write; show pending/added states from actual results.
- Share the two approval handlers, block overlapping clicks, display request failures, validate returned IDs, and capture the original chat/message before awaiting requests. Resolve new-message status by its turn ID when its database message ID has not yet reached the browser.

No production dependency or general agent/tool framework was added.

## Checks

- **160 backend tests passed**, including grounded requests versus wishes/negation/quoted examples, malformed model actions, invented reminder times, concurrent retries, database write failure, actual chat metadata/prompt results, and stable turn status updates.
- **101 frontend tests passed**, including the actual App goal route/payload, failed reminder retry, negative-ID rejection, double clicks, and approval finishing after switching chats. After final selector/stream-label edits, the nine affected approval/stream tests passed again.
- TypeScript and production build passed. Existing backend deprecation, React test, and large-bundle warnings remain.
- On a disposable copy of the real database, the migration preserved **862 messages, 130 goals, and 5 reminders** and returned SQLite integrity `ok`. All 79 application/test Python files parsed successfully. Original database SHA-256 stayed `2c836029c830547ea7099a4c03931cbd6d9bb7d17749446350294315666dcc7f`.
- Model calls were mocked and guarded against accidental live use. These checks verify application behavior, not live provider interpretation, answer quality, reminder delivery, or response latency.

Repeat with `python scripts/check_backend.py -q` from the project root and `npm test` / `npm run build` in `frontend`.

## Limits and next work

The old reminder path stores cron strings without activating a recurring schedule. It now rejects new recurring reminder writes with a clear explanation instead of announcing an active habit. Existing recurring data is preserved; integrating recurring commitments with the actual scheduler belongs to the accountability increment.

Stop still undoes the conversation turn, not separately saved actions or delivered notifications. Goal cleanup, confirmed completion, schedule delivery, reminder preferences, broader memory accuracy/retrieval, measured server speed, and private login remain pending. This local increment is not a deployment.

The next decision is how older conversations should enter model context: recommend full transcript browsing with recent messages and selected relevant older memories; the alternative is a much larger recent-history prompt with higher input cost and latency. Keep data cleanup and any index replacement separately reviewable.
