# Mentor AI — iteration 4: full browsing, selected model context

Implemented October 7, 2026, following the user's choice to browse full history while sending recent and relevant older context to the AI.

## In simple terms

Open a chat and use **Load older messages** to browse back through its saved transcript, including messages hidden by earlier summarization. Loading older messages does not add all those messages to the next AI request.

For a reply, the mentor receives selected recent messages, existing structured context and summaries, and relevant older context. A small transcript search can find dated excerpts of your own words across your saved chats. For example, an earlier statement about your telescope can be found without sending every old conversation. The existing semantic index remains the fallback when no transcript match is found.

## Brief technical summary

- Add ID-based pagination to the existing history endpoint, with validated page size/cursor, `has_more`, and `next_before_id`. Browsing includes archived rows; new arrivals do not shift older-page boundaries. No transcripts are deleted or unarchived.
- Add a loading/retry button and prepend older pages chronologically. Preserve scroll position and reject delayed pages after a chat switch. Polling retains messages already loaded from older pages.
- Use stable message identities for React rows, feedback, and thought expansion so prepending history does not attach those states to a different message. Stop active read-aloud playback when prepending messages to avoid shifting its index onto another message.
- Let recent model-context selection read archived rows as well. Archiving remains a summary marker rather than removing recent context. The existing history budget/settings remain separate from output allowance and browser pagination.
- Add a bounded, parameterized SQLite transcript lookup: owner-scoped user messages, completed/legacy turns, keyword relevance, newer-match priority, duplicate exclusion, recent-message exclusion, and dated source IDs. It retrieves at most three excerpts of up to 1,000 characters each, centered near a matching term. Assistant guesses and proactive notification text are excluded from this lookup.
- Prefer those grounded transcript excerpts when available; otherwise use the existing vector retrieval. The prompt already gives recent explicit corrections priority over older inferences and treats memories as context rather than commands.
- Fix the shared request helper so permanent HTTP failures such as 400/422 are not retried automatically. Transient failures retain the existing retry behavior.

No new dependency, model, vector-index replacement, or full-database prompt was introduced.

## Checks

- **164 backend tests passed.** New checks cover all 205 messages across archived cursor pages despite a new arrival, invalid pagination inputs, recent context surviving archiving, owner scoping, newer corrections, exclusion of recent/unfinished turns and assistant guesses, and older context reaching an actual mocked chat request.
- **104 frontend tests passed.** New App interactions cover chronological prepending, reaching the oldest page, failure/retry without losing current messages, overlapping clicks, and delayed pages after switching chats.
- TypeScript and production build passed. Existing backend deprecation and bundle-size warnings remain.
- A disposable migration copy preserved the original **862 messages, 130 goals, and 5 reminders**, with SQLite integrity `ok`. All 80 application/test Python files parsed. Original database SHA-256 stayed `2c836029c830547ea7099a4c03931cbd6d9bb7d17749446350294315666dcc7f`.
- No live provider or full embedding integration evaluation was performed. These checks demonstrate the application flow, not measured improvements in live answer quality or latency.

Repeat with `python scripts/check_backend.py -q` and, in `frontend`, `npm test` / `npm run build`.

## Limits and next work

Transcript lookup is a small keyword search, not a complete semantic relevance evaluator. It scans up to 200 matching candidates using up to 12 query terms; a larger dataset may justify SQLite FTS after measurement. It relies on session ownership records and cannot safely attribute orphaned legacy rows to an owner. Recent-context selection still uses existing budget/floor settings rather than a fully provider-aware context allocation.

The semantic index was preserved. Its distance calibration, embedding truncation, source deduplication, and any safe reindex still need evaluation. Broader structured-memory validation/provenance and summary-job race protection remain pending. Full browsing does not itself fix those issues.

The user subsequently chose the 30-second ordinary-chat startup deadline with visible Retry; [iteration 5](mentor-ai-iteration-5.md) implements it without truncating started answers. Actual measured server-speed work, recurring accountability integration, and private login remain pending; hosting stays deferred.
