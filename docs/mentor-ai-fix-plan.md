# Mentor AI agreed repair plan and status

Updated October 8, 2026. The owner authorized implementation and answered the remaining decisions together. Hosting is deferred.

## Accepted decisions

1. Adaptive, proactive mentoring: answer actual requests, listen naturally, ask purposeful questions and challenge respectfully when relevant.
2. Concise ordinary answers with no artificial output cutoff by default; expand when needed or requested. Background structured calls retain separate budgets.
3. Keep the extra analysis before every answer, including greetings.
4. Stop removes the entire conversation turn. Separately saved actions remain independently manageable.
5. Execute explicit requests; approve inferred proposals. Only owner confirmation marks completion.
6. Full history browsing, with recent coherent turns and relevant memories sent to the AI.
7. Thirty-second ordinary startup deadline and visible Retry. Research uses separate allowances and Retry retains its approved plan.
8. At most one useful proactive notification/day, quiet hours 22:00–08:00 India time. Pause stops proactive check-ins while scheduled reminders remain.
9. Preserve all 130 active goals. Next login offers review, optional mentor suggestions/reasons, and explicit confirmation before reversible archiving.
10. New supported recurring requests use commitments, scheduled reminders, and completion tracking. Preserve old reminders.
11. Preserve the original encoder/index; calibrate a copy and improve new entries.
12. Generated local owner password, salted hash in .env, and 30-day server sessions.
13. Up to 12 anonymized live cases with estimated US$1 ceiling using existing keys, no backup conversation text. Keep all configured model names unchanged and report unavailable ones. Evaluation is finished.

## Implemented increments

- [Iteration 1](mentor-ai-iteration-1.md): adaptive prompt, concise replies, dynamic context, reflection merge, immediate display.
- [Iteration 2](mentor-ai-iteration-2.md): exact-turn Stop and guarded cancellation.
- [Iteration 3](mentor-ai-iteration-3.md): explicit actions, approved proposals, real writes, deduplication.
- [Iteration 4](mentor-ai-iteration-4.md): full archived history browsing and selected context.
- [Iteration 5](mentor-ai-iteration-5.md): ordinary startup deadline and safe Retry.
- [Iteration 6](mentor-ai-iteration-6.md): validated/recoverable memories, race-safe summaries, central notification policy and Pause.
- [Iteration 7](mentor-ai-iteration-7.md): remaining memory recovery/provenance, durable background work, real encoder calibration, provider/stream/search reliability, recurring accountability and delivery recovery, goal review, private login, dependency constraints, backup restoration, and bounded live checks.

Earlier notes describe their checkpoint at that time. Iteration 7 supersedes their pending-work lists; the original audit remains historical evidence.

## Brief technical summary

The response prompt guides concise, direct mentoring while retaining mandatory analysis. Independent preparation runs concurrently. Completed replies and pending index work commit together in SQLite. Embeddings and derived-memory stages run through durable background jobs. Typed stream events distinguish text, actions, failures, and completion; interrupted output cannot silently become a complete saved answer.

Context combines coherent recent turns, selected goals, attributed facts, transcript matches, and calibrated semantic candidates. Known model windows reserve answer room and drop older whole turns when necessary. Memory writes validate schema and captured sources, protect newer owner edits, and retain reviewable snapshots. Stop invalidates dependent summaries, derived facts/reflections, and pending work.

Task/tracker writes are transaction-backed and idempotent. Recurring schedules use the existing commitment DSL. Due-time labels and streak updates share India-time accountability rules. Owner controls now save reminder completion/postponement directly.

The API enforces server sessions, ownership, mutation-origin checks, failed-login throttling, bounded inputs/uploads, and private response headers. Secrets stay local. Python constraints and the npm lockfile capture tested dependencies. Full recovery verifies checksums and refuses in-place overwrites.

## Remaining decisions

Implementation evidence and practical limits are in iteration 7. No hosting target was chosen or deployed; no model name was changed. Later choices are selecting a host and, if desired, selecting supported replacement models after reviewing availability, quality, speed, cost, and privacy. Personal feedback should guide further tone adjustments.

Automatic goal cleanup, an in-place index rebuild, multi-user accounts, queue servers, framework rewrites, and multiple-worker deployment remain outside the agreed scope.

