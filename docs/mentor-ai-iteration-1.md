# Mentor AI — iteration 1

Implemented October 7, 2026. This completes the first response-quality/context/display increment, not the whole repair plan.

## What changed

- **Natural mentoring:** the active prompt asks for brief conversational replies, direct factual/technical answers, relevant proactive questions, and respectful challenges. Coaching modes and queued questions are suggestions instead of commands. Declining coaching and correcting an old personal claim take priority over stored interpretations.
- **Complete answers:** the ordinary reply cap defaults to unset. All three provider wrappers omit `max_tokens` when unset, for both streaming and nonstreaming calls. An explicit cap still works. The structured analyzer independently uses its existing 400-token setting and 0.1 temperature. Provider defaults and context limits still apply; removing the app cap does not guarantee unlimited output.
- **Current context:** active-project memories now accompany the accountability packet. Stable identity and patterns appear once. Empty dynamic memory no longer falsely describes an existing user as new.
- **Long-message intent:** analysis sees the full latest message. Invalid/uncertain analysis falls back to adaptive judgment instead of routing by question-mark punctuation or forcing a clarification question.
- **Reflection:** escaped template braces repair the broken model call. Validated output can update coaching suggestions and observations; inferred goals and personal-fact overwrites are disabled. Empty question lists can clear stale questions, and partial profile updates preserve stored style fields.
- **Display speed:** received text displays immediately. The fixed 90-character/second animation and repeated per-frame Markdown parsing are removed. Completion is guarded against duplicate callbacks and retains proposal metadata.
- **Measurements:** logs now distinguish preparation, first answer content, and stream closure. Providers log completion reasons when supplied, so a length cutoff can be distinguished from a normal stop. Stream closure includes persistence/indexing and is not proof of a successful answer.

## Concrete before/after checks

- A current-project note previously disappeared whenever a tracker packet was present; the regression check now finds the note and packet together, with identity included once.
- A request placed after 7,000+ characters previously disappeared from analysis; the check now verifies that the entire request reaches analysis.
- A received response over 9,000 characters previously needed roughly 100 seconds to reveal at 90 characters/second; the UI check now sees its final sentence immediately, without advancing a timer. This demonstrates removal of display delay, not a measured improvement in provider speed.
- Reflection previously failed before contacting the model; a mocked call now updates the intended suggestions while rejecting malformed output and refusing an unapproved goal or invented mindset.

## Validation

- Backend: **137 passed**, through the disposable-copy runner with unmocked model calls blocked.
- Frontend: **92 passed** across 22 test files; TypeScript and production build passed.
- Syntax: 78 Python files parsed successfully.
- Saved database: read-only integrity check returned `ok`; file SHA-256 is unchanged from the pre-change snapshot. Counts remain 862 chat messages, 130 goals, and zero commitments. No historical cleanup, archive, or index rebuild was applied.
- Original baseline: 121 backend tests passed and two failed. One test patched the wrong router reference after another test replaced modules; the other used fixed August dates outside the current 30-day window. Both test defects are corrected. The frontend baseline passed all 92 tests.
- During baseline verification, the incorrect router mock allowed one provider completion with synthetic test text. Subsequent checks block such calls. There has been no deliberate live comparison of old/new mentor quality or server latency.
- Existing warnings remain: React test `act` warnings, a calendar test's NaN SVG value, and a production bundle-size warning. They are separate from this increment.

## Repeat the checks

From the project root, using an environment with the existing backend and test dependencies:

```powershell
python scripts/check_backend.py -q
```

The runner copies code/tests to a disposable directory, excludes the saved database and `.env`, removes credential environment variables, and prevents imports from falling through to this checkout. Do not use direct root-level pytest against this backup: module imports initialize database managers before per-test fixtures.

From `frontend`:

```powershell
npm test
npm run build
```

No new production dependency was added. The local `.venv-check`, `.checks`, frontend dependencies/build, private `.env`, and database folder are ignored by Git. The original backend source snapshot and database copy for this session are under `.checks/baseline`; they are local recovery material, not a version-controlled release.

## Next checkpoint

Review actual new replies before claiming improved model quality. Further server-speed work, action/cancellation reliability, memory-retrieval repair, minimal private login, and hosting are still pending. The analyzer still runs for most substantive messages; vector indexing still happens before stream closure. Login must precede internet hosting.

The next action/cancellation decision is how Stop should preserve the conversation. Recommended: keep the user message and partial answer, mark it stopped, and cancel only that request. Alternatives are keeping only the user message, or an explicit undo of the turn. This increment does not choose or change Stop behavior.
