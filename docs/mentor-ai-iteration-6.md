# Mentor AI — iteration 6: safe memory updates and restrained notifications

Implemented October 8, 2026. Continues the approved improvement plan using the existing SQLite database and dependencies. No hosting, model change, paid evaluation, or modification of the original backup was performed.

## In simple terms

A malformed AI memory update can no longer erase your saved facts. Background work must still match the memory state it originally read; a manual edit made while the AI is thinking wins. When a valid update changes facts, the database retains the previous memory state for recovery. Unchanged memories keep their IDs and dates.

A failed summary leaves the conversation pending. Summary jobs cannot overlap for the same chat, cannot silently skip an unfinished turn, and cannot archive messages that arrived while the model was working. A late Stop also invalidates a summary containing the removed turn so it can be rebuilt from surviving history.

The approved notification policy is now wired through the shared sender: at most one useful proactive check-in per India calendar day, quiet hours defaulting to 10 pm–8 am, and a persistent **Pause Proactive Check-ins** switch. Pause leaves explicitly scheduled reminders enabled. Turning off Web Push applies to every sender. One-time reminders that become due during quiet hours remain pending until quiet hours end.

Proactive jobs check eligibility before generating messages. A suppressed or failed push does not append unsolicited coaching into chat. Silence prompts no longer assume avoidance or demand explanations; legacy intervention checks require an actual pending directive. Existing proactive conversation behavior during ordinary chat remains available.

## Brief technical summary

- Validate all three memory categories, nonempty string contents, finite confidence in [0, 1], duplicate entries, and style-note types at the shared write boundary. Reject automatic clearing of the entire memory bank.
- Compare the captured memory state inside `BEGIN IMMEDIATE` before applying generated changes. Validate captured transcript sources when extracting facts; condition style-note writes on the profile value that was originally read. Store the prior memory JSON in `memory_snapshots`; update matching entries in place rather than deleting every row.
- Reject non-JSON, missing, mistyped, empty, and failed summary results. Never use raw failed model output or an error sentence as a successful summary. Prompts distinguish user facts/corrections from assistant suggestions and treat source text as data.
- Add `conversation_summaries.last_message_id`. Commit the summary, its ID boundary, conditional automatic title, and archive range in one transaction after checking its source prefix and expected previous summary. Preserve a user rename made while the job was running. Use a per-session in-process job claim and release it in `finally`.
- Trigger active summarization from the **unsummarized** message count. Previously, once total history reached the threshold, every additional turn could trigger summary, extraction, and reflection again. Already-processed history no longer keeps triggering those model calls.
- Add `proactive_paused` to saved notification settings, validate times and the zero-or-one daily limit, and accept partial preference updates. Read existing higher limits as one without changing backup rows in place.
- Replace process-only push deduplication with SQLite `push_deliveries` claims. Atomic claims enforce a shared proactive quota across both schedulers and record accepted-device counts, sent/failed status, and the India delivery day. A failed send is not success and does not consume the quota. Remove expired subscriptions. Normalize quiet-hour comparisons to IST and treat the end boundary as outside quiet hours.
- Use the shared preferences in task, routine, accountability, and legacy intervention dispatch. Honor opt-out even for test pushes; an explicit test may bypass quiet hours but does not bypass opt-out.
- Load the saved opt-out/Pause state in the settings UI, check HTTP save results, restore saved state after errors, and avoid success messages for a zero-device test push. Remove the nonfunctional daily close-out time control and the larger proactive quota control; retain their legacy database fields for compatibility.

## Validation

- **182 backend tests passed**, including malformed memory/schema rejection, recovery snapshots, stable IDs, manual edits winning over stale work, failed summaries, overlapping jobs, same-second/new arrivals, manual titles, incomplete-turn boundaries, deleted sources, and late Stop invalidation.
- Notification checks cover persisted Pause, explicit reminders while paused, global opt-out, shared concurrent daily claims, restart deduplication, transport failures, expired subscriptions, IST quiet-hour boundaries, and an ambiguous claim reserving the current day while allowing the following day.
- **112 frontend tests passed**, including saved Pause/opt-out, partial updates, failed preference saves, and truthful zero-device test push status. TypeScript and production build pass. Existing deprecation, React test, and bundle-size warnings remain.
- A migration on a disposable copy preserved **862 messages, 130 goals, and 5 reminders** and returned database integrity `ok`. All 83 application/test Python files parse. Original database SHA-256 remains `2c836029c830547ea7099a4c03931cbd6d9bb7d17749446350294315666dcc7f`.
- AI and push transports were mocked. No notification was sent and no live model quality or response-latency claim is made.

Repeat with `python scripts/check_backend.py -q`; in `frontend`, run `npm test -- --maxWorkers=4` and `npm run build`.

## Limits and remaining work

The app still assumes one API worker for cancellation and background summary ownership. Database comparisons prevent a stale summary/memory commit, but durable job ownership is needed before enabling multiple workers.

Legacy summaries recorded second-level timestamp cutoffs. Their old cutoff is preserved until the next successful ID-based summary; this does not reconstruct information already lost by earlier summary jobs. An unfinished failed/research turn intentionally blocks the summary cursor until it is retried, completed, or undone.

Recovery snapshots contain prior facts and dates, not a complete profile rollback. They are available in SQLite; a user-facing memory history/restore screen is not added yet. JSON validation cannot prove a model's factual accuracy. Fact provenance, memory review, provider-aware context allocation, and semantic retrieval calibration remain pending. Extraction/reflection failures after a successful transcript summary are logged; durable retry for these derived stages remains separate work. Conversation undo does not undo separately saved actions or previously applied fact/profile changes.

Push services acknowledge acceptance, not that a person saw a notification. A process crash after provider acceptance is ambiguous. Unknown proactive claims reserve the rest of that day to avoid duplicate nudges; canceled ordinary reminder claims expire after five minutes. Failed ordinary pushes and routine missed-window recovery still need a durable delivery retry policy. A one-time reminder saved in chat can remain available there even when no push subscription exists. Scheduled routines retain their existing minute-based trigger behavior. Quiet-hour/accountability event expiration and recurring commitment integration remain separate from this dispatch-policy fix.

Remaining priority: measure and optimize preparation/indexing, calibrate retrieval, unify recurring accountability, review the old goal backlog with approval before archiving, and implement private login before deployment. Hosting and a provider change remain deferred.
