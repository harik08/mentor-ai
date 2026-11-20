# Mentor AI — iteration 2: Stop undoes the turn

Implemented October 7, 2026, following the user's choice to remove the message and partial reply instead of keeping a stopped reply.

## Behavior

Pressing Stop cancels the selected session's request, removes that request's user message and reply from the conversation, and restores the question to the input for editing. Other sessions, older messages, and independent proactive messages remain intact. A failed undo displays an error and leaves Stop available to retry; it does not falsely claim success.

Research planning and execution share the original question's turn ID. Canceling a pending plan or stopping its research undoes that conversation turn. Exiting a temporary chat also cancels an unfinished temporary turn so a hidden request cannot keep generating or block the next temporary chat.

## Brief technical summary

- Replace the single browser AbortController with a map of requests by session. Check request identity and its abort signal after asynchronous reads; late chunks cannot recreate cleared state or finish the wrong request.
- Add a `turn_id` to new messages and a small SQLite `chat_turns` table. Undo atomically deletes only that turn and retains an `undone` marker. The marker blocks a send arriving after Stop and any late reply insert. Repeated undo requests are safe.
- Implement the previously missing `/api/sessions/{session_hash}/revert` endpoint with an explicit turn ID. Track live producer tasks by session/turn, cancel only the matching task, and make old cleanup unable to release a newer request's slot.
- Tag semantic vectors with the turn ID and delete only that turn's vectors. Serialize indexing and deletion with an existing-process lock so an embedding thread finishing late cannot restore deleted vectors. Indexing also checks the persisted undo marker before writing.
- Keep unfinished turns out of background summary/reflection input. Return turn IDs with history, and reject outdated history loads that could restore a removed turn or overwrite another session's conversation.
- Remove the unused “delete the last user message and everything after it” helper. That approach could also delete independent messages or a newer turn.
- Explicitly close connections in the new turn operations and schema initialization. Python's SQLite transaction context alone does not close the connection.

No new production dependencies, stream protocol, queue service, or authentication framework were added.

## Checks

- **143 backend tests passed**, including early Stop, repeated undo, wrong-session rejection, blocked late writes, independent proactive-message preservation, live chat/research cancellation, and indexing/deletion races.
- **97 frontend tests passed**, including actual App interactions for switching between simultaneous streams, delayed chunks, undo failure/retry, temporary chat, research-plan cancellation, and stopping research execution.
- TypeScript checks and production build passed. Existing React test and bundle-size warnings remain.
- Migrated a disposable copy of the real backup: all **862 message IDs, roles, and contents were preserved**, and SQLite integrity returned `ok`. The original database SHA-256 remains unchanged. The original database will receive the additive schema migration when the updated app is first run; tests did not migrate it in place.
- Checks used mocked model/vector integrations. No live model-quality, provider-cancellation, or full Chroma integration benchmark was performed in this increment.

Repeat checks with `python scripts/check_backend.py -q` from the project root, and `npm test` / `npm run build` from `frontend`.

## Limits and next decision

This implements undo of the conversation turn. It does not reverse separately created reminders/goals, delivered notifications, or provider charges already incurred. The subsequent [iteration 3](mentor-ai-iteration-3.md) implements the user's choice to execute explicit requests and approve inferred proposals, including honest write-success handling and action validation.

Live cancellation and the vector write lock currently assume one API worker, matching the private single-user scope. Multi-worker hosting requires shared cancellation coordination before enabling it. A browser disconnect alone is not a confirmed undo; Stop sends an explicit persisted undo request.

Later memory work still needs to address broader summarization races and database-connection cleanup in older paths. Private login, retrieval calibration, measured server-speed work, and hosting remain pending.
