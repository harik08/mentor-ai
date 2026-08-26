# Mentor AI — Repair & Accountability Implementation Plan

**Status:** Plan only. No code has been changed.
**Date:** 2026-08-26
**Scope:** Fix the broken dialogs, fix the streaming failure, restructure the chat header, redesign the Focus Profile UI, and build a true daily accountability engine ("Life Ticker") so the AI becomes responsible for the user's growth.

---

## 0. Executive Summary

I ran the full test suites and traced every issue you reported to a concrete root cause. Nothing you described is a "mystery" — there are **two single points of failure** behind almost all of it:

| # | Your report | Root cause found | Severity |
|---|---|---|---|
| 1 | "Settings & Memory won't open" | `Modal.tsx` renders CSS classes that **do not exist anywhere in the stylesheets** | 🔴 Critical |
| 2 | "Scheduled Check-ins won't open" | Same as #1 (`CalendarDialog` wraps `Modal`) | 🔴 Critical |
| 3 | "Lock App / Password won't open" | Same as #1 (routes into Settings → `Modal`) | 🔴 Critical |
| 4 | "Calendar button near the Mentor AI logo won't open" | Same as #1 | 🔴 Critical |
| 5 | "Focus Profile opens but the UI is bad" | 9 CSS classes used by the wizard are undefined | 🟠 High |
| 6 | "Message streams for ~2s then says sorry / error" | **`re` module is used but never imported** in `app/main.py` | 🔴 Critical |
| 7 | "Remove the 3-dots in chat, make it a Temporary Chat button" | Design change (no bug) | 🟡 Feature |
| 8 | "Daily ticker / forced check-in / AI responsibility" | Backend engine exists but is unreachable and passive | 🟡 Feature |

**Test results:**
- Backend: `103 collected → 100 passed, 3 failed` (all 3 are date-fragile tracker tests)
- Frontend: `17 files → 76 passed, 0 failed`
- TypeScript: clean
- ESLint: `4 errors`

The reason your tests are green while the app is broken is that **no test ever asserts that a rendered CSS class actually resolves to a rule**, and **no test exercises the real `/api/chat/stream` generator end-to-end**. Fixing those two test gaps is part of this plan.

---

## 1. Root Cause Analysis (Evidence)

### 🔴 BUG-01 — Chat streaming dies mid-response (`NameError: re`)

**This is your "sorry, cannot be generated" bug.**

[app/main.py](app/main.py#L521) uses `re.findall(...)` and [app/main.py](app/main.py#L529) uses `re.sub(...)` inside the streaming generator, but `import re` **is not present anywhere in the file**. The imports at the top are only `uuid`, `json`, `datetime`, etc.

Execution sequence today:

```
1. yield "[THOUGHT] Analyzing context..."     ✅ works
2. yield "[CONTENT] "                          ✅ works
3. yield <LLM tokens>                          ✅ works — this is the ~2s you see
4. re.findall(...)   →  NameError: name 're' is not defined
5. async generator raises → StreamingResponse aborts the chunked HTTP body
6. Frontend reader.read() throws a network error
7. catch block in App.tsx fires:
   "Sorry, I lost my connection. Please check if the backend is running."
8. streamApi.clear() wipes the partially typed text
9. memory_manager.add_chat_message(...) NEVER RUNS → the reply is never saved
```

That last point explains why the answer is gone even after a page reload. Note it only affects **non-temporary** chats (the block is guarded by `if full_reply and not is_temporary`), which is why a Temporary Chat may appear to work.

**Related weaknesses in the same block:**

- **BUG-01a** — The whole post-stream persistence block ([app/main.py](app/main.py#L516-L553)) is **unguarded**. Any exception there (DB lock, Chroma failure, JSON error) silently kills the connection and loses the reply. It must be wrapped in `try/except` so a save failure never destroys a delivered response.
- **BUG-01b** — `memory_manager.add_chat_message()` and `vector_memory.add_interaction()` are **blocking synchronous calls** made inside an `async` generator. `add_interaction` runs a sentence-transformer embedding, which stalls the entire FastAPI event loop for hundreds of ms → every other user request freezes.
- **BUG-01c** — `suggested_bridge` is reassigned inside the `[CONFIRM_DONE]` loop ([app/main.py](app/main.py#L526)), overwriting the action-bridge object that was already streamed to the client. The DB then stores a different shape than the UI received.

### 🔴 BUG-02 — Every `Modal`-based dialog is invisible

[frontend/src/components/ui/Modal.tsx](frontend/src/components/ui/Modal.tsx#L48) renders:

```tsx
<div className="modal-backdrop-scrim">
  <div className={`modal-container modal--${size}`}>
```

A workspace-wide search for `modal-backdrop-scrim`, `modal-container`, `modal--lg`, `modal--md`, `modal--sm`, `modal--full` returns **zero matches in any `.css` file**. The stylesheets define `.modal-overlay`, `.memory-panel-overlay`, `.modal-backdrop`, and `.goal-modal-container` — none of which the component uses.

Consequence: the dialog mounts as an **unstyled block-level `<div>`** with no `position: fixed`, no `z-index`, no background. It is a sibling of `<AppShell>`, and [frontend/src/styles/layout.css](frontend/src/styles/layout.css#L4-L13) pins `.app-shell` to `height: 100vh; overflow: hidden`. The modal is therefore laid out **below the fold**, on a page that cannot scroll. It is technically in the DOM (which is why the tests pass) but is completely unreachable.

Everything routed through `Modal` is affected:
- `SettingsDialog` → **Settings & Memory, Personalization, Security/Lock App, Notifications, Speech, Routines, Insights**
- `CalendarDialog` → **Scheduled Check-ins** (both the sidebar calendar icon and the 3-dots entry)

`LifeAuditWizard` (Focus Profile) does **not** use `Modal` — it uses `.life-audit-overlay`, which *is* defined. That is exactly why it is the one thing that opens for you.

`CommandPalette` and `ShortcutsDialog` also do not use `Modal`, so `Ctrl+K` still works.

**BUG-02a** — `Modal` is not rendered through a React portal. Even once styled, it will be trapped by any future ancestor that creates a containing block (`transform`, `filter`, `contain`). It should portal to `document.body`.

**BUG-02b** — `Modal` has no focus trap. `dialogRef` is declared but never used to scope Tab. Accessibility + usability gap on a dialog marked `aria-modal="true"`.

**BUG-02c** — `Modal` sets `document.body.style.overflow = 'hidden'` and restores it to `''` unconditionally. `AppShell` does the same for the mobile drawer. Opening a modal while the drawer is open and closing them in the wrong order leaves the body permanently scroll-locked.

### 🟠 BUG-03 — Focus Profile Setup has 9 undefined CSS classes

[frontend/src/components/LifeAuditWizard.tsx](frontend/src/components/LifeAuditWizard.tsx) uses these classes; none exist in any stylesheet:

| Class | Step | Visual symptom |
|---|---|---|
| `.audit-time-row` | 1 | Bedtime/wake time stack vertically instead of side-by-side |
| `.time-field` | 1 | Labels collide with inputs, no spacing |
| `.hours-lost-slider` | 2 | Bare browser range input, label unaligned |
| `.goals-inputs` | 3 | No vertical rhythm between the 3 goal fields |
| `.goal-input-field` | 3 | "Priority 1/2/3" labels sit inline against the input |
| `.friction-options-list` | 4 | Radio list has no gaps |
| `.friction-option-item` | 4 | No card, no hover, no selected state |
| `.friction-radio-dot` | 4 | Renders as a zero-size invisible span |
| `.audit-footer-left` / `.audit-footer-right` | all | Footer buttons not split left/right |
| `.tab-label` | header | Step chip labels never hide on narrow screens |

**BUG-03a** — `.custom-input-group` is declared **twice** in [frontend/src/styles/forms.css](frontend/src/styles/forms.css#L265) and again at line 294. Duplicate/conflicting rule.

**BUG-03b** — Step 4's friction options are `<div onClick>` with no `role`, `tabIndex`, or keyboard handler → not selectable by keyboard, invisible to screen readers. Same for the Step 5 coaching-style cards.

**BUG-03c** — `handleSubmit` only calls `onComplete()` when `res.ok`. On a network error the wizard silently swallows the failure and the user sees nothing.

### 🟡 BUG-04 — `ChatHeader` has a dead prop

`ChatHeaderProps.onOpenPasscodeModal` is declared and consumed, but [frontend/src/App.tsx](frontend/src/App.tsx#L1013) never passes it. The "Lock App / Passcode" entry in the 3-dots menu is therefore never rendered. (Moot once the 3-dots is removed — see Workstream C.)

### 🟡 BUG-05 — 3 backend test failures (date-fragile)

```
FAILED tests/test_tracker.py::test_materialize_day_idempotent   - assert 0 == 1
FAILED tests/test_tracker.py::test_get_day_view                 - assert 1 == 2
FAILED tests/test_tracker_router.py::test_day_and_week_endpoints - assert 0 == 1
```

Root cause: [app/accountability/store.py](app/accountability/store.py#L48-L49) defaults `start_date` to `date.today()`. [app/accountability/schedule.py](app/accountability/schedule.py#L20-L21) returns `False` when `day < start_date`. The tests hard-code `"2026-08-25"`, but today is `2026-08-26` — so nothing materialises. **These tests will fail on every day except the one they were written on.** This is a test bug, not a product bug, but it is hiding real regressions in exactly the subsystem you want to build on.

### 🟡 BUG-06 — 4 ESLint errors

| File | Rule |
|---|---|
| [frontend/src/components/Calendar.tsx](frontend/src/components/Calendar.tsx#L151) | `react-hooks/set-state-in-effect` |
| [frontend/src/components/settings/SettingsDialog.tsx](frontend/src/components/settings/SettingsDialog.tsx#L40) | `react-hooks/set-state-in-effect` |
| [frontend/src/components/settings/sections/PersonalizationSection.tsx](frontend/src/components/settings/sections/PersonalizationSection.tsx#L43) | `react-hooks/set-state-in-effect` |
| [frontend/src/__tests__/calendar.test.tsx](frontend/src/__tests__/calendar.test.tsx#L11) | `no-unused-vars` |

### 🟡 BUG-07 — LLM stream fallback replays from scratch

[app/services/gemini_service.py](app/services/gemini_service.py#L51-L86): the `try` block wraps the *entire* `async for` yield loop. If model A streams 300 characters and then errors, the loop moves to model B and streams a **complete second answer** — the client sees two concatenated replies. The fallback must only apply before the first token is emitted.

Also: `RESPONSE_FALLBACK_MODELS` defaults to `gemini/gemini-2.5-flash,gemini/gemini-3-flash,gemini/gemini-3.5-flash,gemini/gemini-3.1-flash-lite`. Three of those four model IDs do not exist, so every fallback attempt burns a full round-trip failure before giving up.

### 🟡 BUG-08 — Non-idempotent POST is retried

[frontend/src/App.tsx](frontend/src/App.tsx#L505) calls `fetchWithRetry(... '/api/chat/stream' ..., { retries: 1 })`. `/api/chat/stream` **writes the user message to the DB and calls the LLM before streaming**. A 500/503 on the first attempt therefore produces a duplicated user message and a double LLM charge. Streaming POSTs must never be auto-retried.

### 🔒 BUG-09 — Passcode security

[frontend/src/components/PasscodeGate.tsx](frontend/src/components/PasscodeGate.tsx#L16) hard-codes `const CORRECT_PIN = '0808'`. The PIN and the `mentor_authenticated` flag live entirely in `localStorage`; there is **no backend auth at all**. Every API route (`/api/memories`, `/api/goals`, `/api/chat/stream`, …) is unauthenticated and takes `user_id` as a plain query parameter — anyone who can reach the host can read and write another user's memories (OWASP A01: Broken Access Control). CORS config in [app/main.py](app/main.py) must also be reviewed.

### 🟢 Minor findings

- `window.confirm` used for destructive session deletion in [frontend/src/App.tsx](frontend/src/App.tsx#L445) while a styled `ConfirmDialog` component already exists.
- `aria-hidden` is set on the collapsed `sidebar-rail` while its buttons remain focusable — a known a11y violation.
- `vector_store.retrieve_relevant_context` is another blocking call on the request path.
- `pytest --collect-only` takes **61 seconds** because [app/memory/vector_store.py](app/memory/vector_store.py#L23) instantiates HuggingFace embeddings at import time.
- Deprecation warnings: `langchain-community` sunset, `HuggingFaceEmbeddings` moved to `langchain-huggingface`, Starlette `HTTP_422_UNPROCESSABLE_ENTITY`.

---

## 2. Workstream A — Make the dialogs open (🔴 P0)

**Goal:** Settings & Memory, Scheduled Check-ins, Lock App / Passcode, and the sidebar calendar icon all open correctly on desktop and mobile.

### A1. Add the missing modal stylesheet
Add a `/* ── Unified Modal Primitive ── */` block to [frontend/src/styles/modal.css](frontend/src/styles/modal.css):

- `.modal-backdrop-scrim` — `position: fixed; inset: 0; z-index: var(--z-modal); display: flex; align-items: center; justify-content: center; padding: var(--space-4); background: var(--bg-overlay); backdrop-filter: blur(8px); animation: overlay-appear`
- `.modal-container` — `background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-xl); box-shadow: var(--shadow-xl); display: flex; flex-direction: column; width: 100%; max-height: 88dvh; overflow: hidden; animation: scale-in`
- Size modifiers: `.modal--sm { max-width: 420px }`, `.modal--md { max-width: 560px }`, `.modal--lg { max-width: 900px }`, `.modal--full { max-width: 1200px; height: 88dvh }`
- Mobile override in [frontend/src/styles/responsive.css](frontend/src/styles/responsive.css): below 768px, `.modal-backdrop-scrim { padding: 0; align-items: flex-end }` and `.modal-container { max-width: 100%; height: 100dvh; border-radius: 0 }` — full-screen sheet.
- Respect `prefers-reduced-motion` for both animations.

### A2. Portal the modal
Wrap the return of [frontend/src/components/ui/Modal.tsx](frontend/src/components/ui/Modal.tsx) in `createPortal(..., document.body)` so it can never be clipped by an ancestor.

### A3. Add a focus trap + scroll-lock refcount
- Move initial focus into `dialogRef` on open; cycle Tab/Shift+Tab within it; restore focus on close.
- Replace the raw `document.body.style.overflow` writes with a tiny shared `useScrollLock()` hook that keeps a reference count, so `Modal` + `AppShell` can nest safely (fixes BUG-02c).

### A4. Wire the passcode entry properly
Since the 3-dots menu is being removed (Workstream C), delete `onOpenPasscodeModal` from `ChatHeaderProps`. The sidebar account menu already routes it to `openSettings('security')` — verify end-to-end after A1.

### A5. Fix the three `set-state-in-effect` lint errors
- `SettingsDialog`: derive the section with the `key`-reset pattern or a `useMemo`, instead of syncing state in an effect.
- `Calendar` / `PersonalizationSection`: keep the fetch effect, but move the `setState` into the async callback with an `AbortController` and an `ignore` flag for unmount safety.

### A6. Guardrail test — *"every className used in TSX resolves to a CSS rule"*
This is the test that would have caught BUG-02. Add `frontend/src/__tests__/css-contract.test.ts`:
1. Glob all `src/**/*.tsx`, extract every static string in `className="…"` and in template literals.
2. Glob all `src/styles/**/*.css` + `src/index.css`, extract every class selector.
3. Assert the difference is empty (with a small explicit allow-list for third-party classes such as `hljs`).
4. Also assert that `.modal-backdrop-scrim` specifically resolves to a rule containing `position: fixed` and `z-index`.

### A7. Behavioural tests
Extend [frontend/src/__tests__/settings.test.tsx](frontend/src/__tests__/settings.test.tsx) and add `dialogs.test.tsx`:
- Rendering `<App/>` and clicking the sidebar account row → "Settings & Memory" mounts a node with `role="dialog"` **and** `aria-modal="true"` **and** a computed `position: fixed` ancestor.
- Sidebar calendar icon → Calendar dialog with `aria-label="Calendar and Daily Task Tracker"` appears.
- "Lock App / Passcode" → Settings opens on the `security` section.
- Escape closes; backdrop click closes; focus returns to the trigger.

**Acceptance:** all four entry points visibly open; `css-contract` test green; 0 ESLint errors.

---

## 3. Workstream B — Redesign the Focus Profile Setup (🟠 P1)

**Goal:** the wizard should look and behave like the rest of the app, and be keyboard/screen-reader usable.

### B1. Add the missing wizard styles
Append to [frontend/src/styles/modal.css](frontend/src/styles/modal.css):

- `.audit-time-row` — `display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-4)` → single column below 480px.
- `.time-field` — `display: flex; flex-direction: column; gap: 6px`; label styled with `--text-xs`, uppercase, `--text-secondary`.
- `.hours-lost-slider` — card container with padding, border, `--radius-lg`; label row uses `display: flex; justify-content: space-between`; the `<strong>` value rendered as an accent pill.
- `.audit-slider` — restyle the range track/thumb (`::-webkit-slider-runnable-track`, `::-moz-range-track`, `::-webkit-slider-thumb`) with accent gradient fill and a visible focus ring.
- `.goals-inputs` — `display: flex; flex-direction: column; gap: var(--space-4)`.
- `.goal-input-field` — same label/field stack as `.time-field`, with a numbered `::before` badge (1/2/3).
- `.friction-options-list` — `display: flex; flex-direction: column; gap: 10px`.
- `.friction-option-item` — full-width card: border, `--radius-lg`, padding, `cursor: pointer`, hover elevation, `.selected` → accent border + tinted background.
- `.friction-radio-dot` — 16px circle, 2px border, accent-filled inner dot when `.selected`.
- `.audit-footer-left` / `.audit-footer-right` — flex groups with `gap: 10px`, footer becomes `justify-content: space-between`.
- `.tab-label` — hidden below 560px so only the emoji chip shows.

### B2. Remove the duplicate `.custom-input-group`
Delete the second declaration in [frontend/src/styles/forms.css](frontend/src/styles/forms.css#L294) and merge any unique properties into the first.

### B3. Accessibility & semantics
- Step 4: convert to a real radio group — container `role="radiogroup"` + `aria-labelledby`, items `role="radio"` with `aria-checked`, `tabIndex`, and Arrow/Space/Enter handling. Same treatment for the Step 5 coaching cards.
- Step tabs: `role="tablist"` / `role="tab"` with `aria-selected` and `aria-controls`.
- Progress bar: `role="progressbar"` with `aria-valuenow/min/max`.
- Add `htmlFor`/`id` to every label-input pair.
- The overlay should trap focus and close on Escape, matching `Modal`.

### B4. UX polish
- Sticky header + sticky footer with a scrollable body so the Continue button is always reachable on mobile.
- Inline validation: warn (don't block) if bedtime == wake time, or if all 3 goals are empty on Step 3.
- Surface save failures: on `!res.ok` or a throw, show an inline error banner and keep the wizard open (fixes BUG-03c).
- "Saving…" spinner state on the submit button.
- Show a "last updated" line when re-entering an already completed profile.

### B5. Tests
New `frontend/src/__tests__/lifeAudit.test.tsx`:
- Renders all 5 steps; step chips navigate.
- Friction options selectable with keyboard only.
- Failed submit shows the error banner and does **not** call `onComplete`.
- Successful submit posts the exact payload shape `/api/audit/submit` expects.

---

## 4. Workstream C — Chat header: kill the 3-dots, add Temporary Chat (🟡 P1)

**Goal:** the chat header's top-right becomes a single Temporary Chat toggle; the sidebar's Temporary Chat button is removed.

### C1. `ChatHeader` changes
In [frontend/src/components/layout/ChatHeader.tsx](frontend/src/components/layout/ChatHeader.tsx):
- Delete the entire `.chat-header-overflow-container` block (lines ~182–290), the `isOverflowMenuOpen` state, `overflowMenuRef`, and its outside-click branch.
- Remove props `onOpenSettings`, `onOpenCalendar`, `onOpenPasscodeModal` (all four destinations remain reachable from the sidebar account menu and the Command Palette).
- Replace with a single toggle button:
  ```
  className="chat-header-icon-btn temp-chat-toggle-btn"
  aria-pressed={isTemporary}
  aria-label={isTemporary ? 'Exit temporary chat' : 'Start temporary chat'}
  title="Temporary chat — nothing is remembered"
  onClick={onToggleTemporary}
  ```
  Use the same clock/ghost icon as the current sidebar button so it stays recognisable.
- Keep the existing `Temporary Mode` badge; when `isTemporary` is true the toggle gets an `.is-active` accent state.
- Keep "Switch to temporary chat" inside the **title dropdown** as a secondary path (harmless, and useful on mobile).

### C2. `Sidebar` changes
In [frontend/src/components/layout/Sidebar.tsx](frontend/src/components/layout/Sidebar.tsx#L140-L160):
- Remove the `.temp-chat-btn` element.
- Let `.new-chat-btn` occupy the full width of `.sidebar-action-buttons`.
- Keep the `onNewTemporarySession` prop (still used by the header + Command Palette) — do **not** delete it from the interface, only from the rendered markup, to avoid breaking `sidebar.test.tsx`.

### C3. Styles
Add `.temp-chat-toggle-btn` and `.temp-chat-toggle-btn.is-active` to [frontend/src/styles/header.css](frontend/src/styles/header.css). Remove the now-dead `.temp-chat-btn` rules from [frontend/src/styles/sidebar.css](frontend/src/styles/sidebar.css) (the css-contract test from A6 will flag any orphan).

### C4. Tests
- Update [frontend/src/__tests__/shell.test.tsx](frontend/src/__tests__/shell.test.tsx) and [frontend/src/__tests__/sidebar.test.tsx](frontend/src/__tests__/sidebar.test.tsx) for the removed elements.
- New assertions: header has **no** `aria-label="More actions"` button; header has a button with `aria-pressed` that flips on click; sidebar has no "Temporary Chat" text.

---

## 5. Workstream D — Streaming reliability (🔴 P0)

**Goal:** a reply is never lost, never truncated, and never replaced by an error after it has already been delivered.

### D1. Fix the crash
Add `import re` to the top of [app/main.py](app/main.py). *(One line. This alone fixes your reported symptom.)*

### D2. Make persistence non-fatal
Wrap the whole post-stream block in [app/main.py](app/main.py#L516-L553) in `try/except Exception`. Log and continue. **A failure to save must never break an already-delivered stream.**

### D3. Stop blocking the event loop
Move `memory_manager.add_chat_message`, `vector_memory.add_interaction`, and `vector_memory.retrieve_relevant_context` off the loop with `await asyncio.to_thread(...)` (or `run_in_executor`). Same treatment in `research_execute`.

### D4. Emit a terminal sentinel
Have `event_generator` finish with an explicit `\n[STREAM_END]` marker (or switch to real SSE `event:`/`data:` framing). The frontend then distinguishes:
- **clean end** → commit the message,
- **abrupt end without sentinel** → keep the partial text, append a small "⚠ Connection interrupted — Retry" affordance instead of deleting everything.

### D5. Never delete delivered text on error
Rework the `catch` in [frontend/src/App.tsx](frontend/src/App.tsx#L590-L600):
- If `stream.rawContent.length > 0`, **persist the partial reply** into history and attach a retry chip.
- Only show the "lost connection" bubble when zero bytes arrived.
- Distinguish `AbortError` (user pressed stop) / `TypeError` (network) / `ApiError` (HTTP status) with distinct copy.

### D6. Don't retry the stream endpoint
Change `/api/chat/stream` and `/api/chat/research_execute` calls to `retries: 0`, or add an `idempotent` flag to `fetchWithRetry` that refuses to retry non-GET requests by default (fixes BUG-08).

### D7. Fix LLM fallback replay
In [app/services/gemini_service.py](app/services/gemini_service.py) (and the OpenRouter/Ollama equivalents):
- Track `emitted_any = False`; set it on the first yielded chunk.
- On exception, only fall through to the next model if `emitted_any` is `False`; otherwise re-raise so D4/D5 handle it as a partial.
- Add a per-model connect timeout so a dead model ID fails fast.
- Prune `RESPONSE_FALLBACK_MODELS` / `REASONING_FALLBACK_MODELS` in [app/config/settings.py](app/config/settings.py) to model IDs that actually exist, and log a warning at startup for any unresolvable ID.

### D8. Fix the action-bridge overwrite
Use a separate local (e.g. `confirm_done_payload`) inside the `[CONFIRM_DONE]` parser so `suggested_bridge` keeps the object that was streamed to the client (fixes BUG-01c).

### D9. Tests
New `tests/test_chat_stream.py` using `fastapi.testclient`:
- `test_stream_emits_thought_content_and_end_sentinel` — patch `llm_router.get_response_stream` to a fixed generator; assert the full byte sequence.
- `test_stream_survives_persistence_failure` — patch `memory_manager.add_chat_message` to raise; assert the client still receives the complete body **and** the sentinel.
- `test_confirm_done_is_stripped_from_saved_reply` — the regression test for BUG-01.
- `test_stream_does_not_fallback_after_first_token` — model A yields 2 chunks then raises; assert no second full answer.
- `test_temporary_session_is_not_persisted`.

Frontend, in [frontend/src/__tests__/streaming.test.tsx](frontend/src/__tests__/streaming.test.tsx):
- Mid-stream network failure preserves the partial text and renders a Retry chip.
- Stop button aborts without producing an error bubble.

**Acceptance:** send 20 consecutive messages on a persistent session — 20 replies rendered, 20 rows in `chat_messages`, 0 error bubbles.

---

## 6. Workstream E — The Daily Accountability Engine ("Life Ticker") (🟡 P2, the big one)

> *"The calendar should show the time ticking and let me mark my daily tasks done; if I don't do it, the AI should push me. The AI should be responsible for my growth."*

### E0. What already exists (reuse, don't rebuild)

You already have a strong backend that is simply **unreachable and passive**:

| Layer | Exists | Gap |
|---|---|---|
| `commitments` + `commitment_instances` tables | ✅ | — |
| `tracker.materialize_day` / `record_status` / streaks / 02:00 rollover | ✅ | — |
| `schedule.py` DSL (once/daily/weekdays/weekly/monthly/n_per_week) | ✅ | — |
| `engine.compute_state()` — 11 accountability sections | ✅ | — |
| `events.py` — `no_checkin`, `repeated_miss`, `streak_broken`, … | ✅ | — |
| `context_packet.py` — 450-token state summary injected into every prompt | ✅ | — |
| `accountability_scheduler` — 5-min tick, quiet hours, push | ✅ | Passive; capped at 3/day |
| `CalendarView` UI — date strip, day view, check buttons, streaks | ✅ | **Invisible (BUG-02)** |
| **Live ticking clock / countdown** | ❌ | New |
| **Mandatory nightly close-out ritual** | ❌ | New |
| **Escalating unanswered-check-in loop** | ❌ | New |
| **Blocking in-chat check-in card** | ❌ | New |

**The single highest-leverage action is Workstream A** — it makes the whole existing tracker visible again. Everything below is layered on top.

### E1. Data model additions

Add to [app/memory/memory_manager.py](app/memory/memory_manager.py) `_init_db()` (all `CREATE TABLE IF NOT EXISTS`, additive, zero migration risk):

```sql
CREATE TABLE IF NOT EXISTS daily_checkins (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  checkin_date TEXT NOT NULL,          -- accountability day, YYYY-MM-DD
  status TEXT DEFAULT 'pending',       -- pending | partial | complete | missed
  opened_at TEXT,
  completed_at TEXT,
  energy_score INTEGER,                -- 1..5
  mood_score INTEGER,                  -- 1..5
  focus_hours REAL,
  wins TEXT,
  blockers TEXT,
  tomorrow_intent TEXT,
  items_total INTEGER DEFAULT 0,
  items_done INTEGER DEFAULT 0,
  completion_rate REAL DEFAULT 0,
  nudge_count INTEGER DEFAULT 0,
  last_nudge_at TEXT,
  source TEXT DEFAULT 'user',          -- user | chat | auto_closed
  UNIQUE(user_id, checkin_date)
);

CREATE TABLE IF NOT EXISTS checkin_nudges (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  checkin_date TEXT NOT NULL,
  tier INTEGER NOT NULL,               -- 1=gentle 2=firm 3=confrontational 4=auto-close
  channel TEXT NOT NULL,               -- push | chat | banner
  sent_at TEXT NOT NULL,
  acknowledged_at TEXT,
  dedupe_key TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS accountability_streaks (
  user_id INTEGER PRIMARY KEY,
  current_checkin_streak INTEGER DEFAULT 0,
  longest_checkin_streak INTEGER DEFAULT 0,
  last_checkin_date TEXT,
  total_checkins INTEGER DEFAULT 0,
  missed_checkins_30d INTEGER DEFAULT 0,
  reliability_score REAL DEFAULT 0     -- 0..100 rolling 30-day
);
```

Add settings to [app/config/settings.py](app/config/settings.py):
`CHECKIN_ENABLED=True`, `CHECKIN_WINDOW_START="20:00"`, `CHECKIN_HARD_DEADLINE="23:59"`, `CHECKIN_NUDGE_TIERS="20:00,21:30,22:45"`, `CHECKIN_AUTO_CLOSE_AT="02:00"`, `CHECKIN_BYPASS_QUIET_HOURS=True`, `TICKER_ENABLED=True`.

### E2. Backend — new `app/routers/checkin_router.py` (`/api/checkin`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/today?user_id=` | Current check-in row + day view + open items + `is_due`, `is_overdue`, `seconds_to_deadline`, `nudge_tier` |
| `POST` | `/open` | Marks `opened_at`, creates the row if absent |
| `POST` | `/submit` | Full close-out: per-item statuses, energy, mood, focus hours, wins, blockers, tomorrow's intent |
| `POST` | `/quick-complete` | One-tap "all done" |
| `GET` | `/streak?user_id=` | Streak + reliability score |
| `GET` | `/history?user_id=&days=30` | Heat-map data for the weekly review |

New service `app/services/checkin_service.py` holding the domain logic (open / submit / auto-close / streak recompute / reliability), so the router stays thin and the logic is unit-testable — mirroring the existing `tracker.py` style.

### E3. Backend — new `app/scheduler/checkin_scheduler.py` (60-second tick)

Escalation ladder, per user, per accountability day:

| Tier | Trigger | Channel | Tone |
|---|---|---|---|
| 0 | Any item due within 30 min | push | *"'Morning Run' is up in 30 minutes."* |
| 1 | `CHECKIN_WINDOW_START` and status = `pending` | push + in-app banner | *"Time to close out the day — 3 items still open."* |
| 2 | +90 min, still pending | push + **message written into the main chat** | LLM, direct, references the specific open items |
| 3 | +75 min, still pending | push (**bypasses quiet hours** if `CHECKIN_BYPASS_QUIET_HOURS`) + chat | LLM, confrontational, names the streak at risk |
| 4 | `CHECKIN_AUTO_CLOSE_AT` (02:00 rollover) | none | Auto-close: open items → `missed`, check-in → `missed`, streak reset, `no_checkin` event emitted |

Rules:
- Idempotent via `checkin_nudges.dedupe_key = "{tier}:{user_id}:{date}"`.
- Tier 1–3 are **exempt** from `ACC_MAX_PROACTIVE_PER_DAY` (this is the mandatory ritual, not an optional nudge) — but hard-capped at 3 total per day so it can never spam.
- Any user activity (opening the check-in, marking an item, sending a chat message) sets `acknowledged_at` and cancels the remaining tiers for that day.
- Add a per-user "pause accountability for N days" escape hatch in Settings → Notifications, so this is firm but never abusive.

### E4. Frontend — Calendar becomes the Accountability Hub

Restructure [frontend/src/components/Calendar.tsx](frontend/src/components/Calendar.tsx) into three tabs: **Today** (new) · **Daily Tasks & Habits** (existing) · **Scheduled Reminders** (existing).

**The "Today" tab — your ticker:**

1. **Live clock header** — new `useTicker()` hook driving a 1-second `setInterval` (paused via the Page Visibility API when the tab is hidden):
   - Current time, large, monospace.
   - `Day closes in 04:12:33` countdown to `CHECKIN_HARD_DEADLINE`, turning amber under 2h and red under 30 min.
   - Next-item countdown: `Next: Evening Read in 01:20`.
2. **Progress ring** — SVG circle showing `items_done / items_total`, with the completion % in the centre and a streak flame badge.
3. **Open items list** — large tap-friendly rows, one-tap complete with optimistic update + haptic-style micro-animation; swipe/long-press for Skip (which already routes through the existing `skip-intent` friction flow that demands a reason).
4. **Close-out card** — appears after `CHECKIN_WINDOW_START`, or any time via a "Close out my day" button:
   - Energy 1–5, Mood 1–5 (segmented controls, already in the design system).
   - Focus hours (slider).
   - "Biggest win today" / "What blocked you" (short textareas).
   - "One thing for tomorrow" → optionally auto-creates a commitment for tomorrow.
   - Submit → confetti-free, honest feedback: streak count, reliability delta, one AI line.
5. **7-day strip** already exists — extend each pill with a small completion bar so the week is readable at a glance.

**Blocking check-in card in chat:** when `GET /api/checkin/today` returns `is_overdue`, render a `DailyCheckinCard` at the bottom of the message list (reusing the existing `DailyBriefingCard` pattern) with "Close out my day" / "Snooze 30 min" / "I'm skipping today (tell the mentor why)". Snooze is limited to twice.

**Notification hardening:**
- Re-verify VAPID setup via the existing `GET /api/tasks/push-debug`.
- Add a "Test notification" button in Settings → Notifications.
- Show subscription state (granted / denied / unsupported) with a fix-it hint.
- Extend [frontend/public/sw.js](frontend/public/sw.js) with notification **actions** (`Mark done`, `Open check-in`) so a habit can be completed straight from the notification via a `fetch` in the `notificationclick` handler.
- Register a Periodic Background Sync fallback for browsers where push is unreliable.

### E5. Making the AI genuinely responsible

This is the part that turns tracking into mentorship. Four concrete mechanisms:

**1. Richer state packet.** Extend [app/accountability/context_packet.py](app/accountability/context_packet.py) to include (still within the 450-token budget):
```
CHECK-IN: last=2026-08-25 complete | streak=6d | reliability=78%
TODAY: 4 due, 1 done, 3 open (Morning Run 07:00 OVERDUE, Deep Work 14:00, Read 21:00)
TREND: energy 3.2/5 (7d avg, ↓0.4) | completion 71% (7d) vs 84% (prev 7d)
PATTERN: evening items missed 5 of last 7 days
BLOCKER (self-reported, 2026-08-25): "too tired after work"
```

**2. Mandatory acknowledgement rule in the system prompt.** Add to [app/prompts/mentor_prompt.py](app/prompts/mentor_prompt.py):
> Before answering anything else, if there are overdue items or an unclosed check-in, acknowledge it in **one sentence** — specific, factual, no lecture. Never open with generic encouragement while a commitment is overdue. If the user reports a blocker, propose exactly one smaller next action.

**3. Pattern-detection pass.** Extend [app/services/reflection_agent.py](app/services/reflection_agent.py) to run a weekly analysis over `daily_checkins` and write pattern memories such as *"user's evening commitments fail 70% of the time; morning slots succeed 90%"* into `user_memories` (category `pattern`). The next time the user schedules an evening task, the mentor can say *"Your evening slot has a 30% hit rate — want to move this to the morning?"*

**4. Weekly Review ritual.** New `app/services/weekly_review_service.py` + a Sunday-evening trigger in `checkin_scheduler`:
- Completion %, streak movement, best/worst day, energy trend.
- One thing that worked, one thing that didn't, one adjustment proposed for next week.
- Delivered as a chat message plus a card in Settings → Insights.

### E6. Ripple-effect changes (do not miss these)

- `tracker_router` `/day` must include the check-in status so the UI can render the ticker state in one round trip.
- `engine.compute_state()` gains a `checkin` section; `test_engine.py` and `test_context_packet.py` need updating for the new field.
- `token_baseline.json` in [docs/token_baseline.json](docs/token_baseline.json) must be re-baselined after the packet grows — [tests/test_token_budget.py](tests/test_token_budget.py) has a `test_soft_regression_alarm` that will fire otherwise.
- `main.py` lifespan must start (and cleanly cancel) `checkin_scheduler`.
- `CommandPalette` gains "Close out my day" and "Open today's tracker".

### E7. Tests for E

Backend `tests/test_checkin.py` + `tests/test_checkin_scheduler.py`:
- Open → submit → streak increments once; re-submit is idempotent.
- Auto-close at 02:00 marks open items `missed`, resets the streak, emits `no_checkin`.
- Nudge tiers fire in order and are deduped by `dedupe_key`.
- Acknowledgement cancels remaining tiers for the day.
- Quiet-hours bypass only applies to tier ≥ 3 and only when the flag is on.
- Reliability score maths over a synthetic 30-day history.
- **All date-sensitive tests take an injected `now`/`today` — never `date.today()`.**

Frontend `frontend/src/__tests__/checkin.test.tsx`:
- Ticker counts down with fake timers and stops when the document is hidden.
- One-tap complete does an optimistic update and rolls back on a failed request.
- Overdue state renders the blocking card in chat; Snooze is capped at 2.
- Progress ring reflects `items_done / items_total`.

---

## 7. Workstream F — Test & QA hardening (🟡 P1)

### F1. Fix the 3 failing tracker tests
Refactor [tests/test_tracker.py](tests/test_tracker.py) and [tests/test_tracker_router.py](tests/test_tracker_router.py) to pass an explicit `start_date` when creating commitments (or freeze `date.today()` with a fixture). Add a shared `frozen_today` fixture in [tests/conftest.py](tests/conftest.py) alongside the existing `frozen_now`. **Ban bare `date.today()` in tests** via a lint rule or a grep-based meta-test.

### F2. Speed up collection
`pytest --collect-only` currently takes 61s because [app/memory/vector_store.py](app/memory/vector_store.py#L23) builds the embedding model at import. Make `VectorMemoryManager` lazy (`@property` / `functools.cached_property` on `embeddings` and `vector_store`) so importing `app.main` is cheap. This also speeds up real server startup.

### F3. New test files (summary)

| File | Covers |
|---|---|
| `frontend/src/__tests__/css-contract.test.ts` | **BUG-02** — every className resolves to a rule |
| `frontend/src/__tests__/dialogs.test.tsx` | All 4 dialog entry points open |
| `frontend/src/__tests__/lifeAudit.test.tsx` | Focus Profile wizard |
| `frontend/src/__tests__/checkin.test.tsx` | Ticker + check-in card |
| `tests/test_chat_stream.py` | **BUG-01** — streaming contract |
| `tests/test_checkin.py` | Check-in service |
| `tests/test_checkin_scheduler.py` | Escalation ladder |
| `tests/test_imports.py` | Meta-test: `importlib` every module under `app/`, catching missing imports like `re` |

`tests/test_imports.py` is cheap insurance — it would have caught BUG-01 instantly.

### F4. CI
Add `.github/workflows/ci.yml`: `pytest`, `npm run test`, `npx tsc -b --noEmit`, `npm run lint` — all four must be green. Fail the build on any new ESLint error.

### F5. Manual smoke checklist
1. Fresh load → Passcode → chat renders.
2. Send message → full reply, no error bubble, persists after reload.
3. Sidebar calendar icon → Calendar opens.
4. Account menu → Settings & Memory / Focus Profile / Scheduled Check-ins / Lock App — all four open.
5. Chat header top-right → single Temporary Chat toggle, no 3-dots.
6. Sidebar has no Temporary Chat button.
7. Focus Profile → all 5 steps render correctly, keyboard-navigable.
8. Create a habit → appears in Today → complete it → streak increments.
9. Force `CHECKIN_WINDOW_START` to a near time → nudge push arrives.
10. Mobile viewport (375px) → dialogs are full-screen sheets.

---

## 8. Workstream G — Security hardening (🔒 P2)

The app currently has **no server-side authentication**. Before this is exposed beyond localhost:

1. **Real auth** — replace the hard-coded `'0808'` PIN with a server-verified credential: store a `bcrypt`/`argon2` hash server-side, issue a short-lived signed session token (httpOnly cookie), and add rate limiting + lockout on failed attempts.
2. **Derive `user_id` from the session**, never from a query parameter. Every route currently trusts `user_id=12345` from the client — this is OWASP A01 Broken Access Control.
3. **Lock down CORS** in [app/main.py](app/main.py) to an explicit origin allow-list; no wildcard with credentials.
4. **Validate & rate-limit** `/api/chat/stream` (message length cap, per-user request budget) to prevent cost-drain abuse.
5. **Secrets** — confirm `.env` is gitignored (it is) and that no API key is ever logged. Audit the `logger.info` calls that echo prompt content.
6. **Web Push** — validate subscription payload shape before storing; prune subscriptions that return `410 Gone`.
7. **Dependency audit** — `npm audit` flagged an outdated transitive `glob@10.5.0`; run `npm audit fix` and `pip-audit`.
8. Replace `window.confirm` with the existing `ConfirmDialog` so destructive actions are consistent and testable.

---

## 9. Sequencing

| Phase | Workstream | Outcome |
|---|---|---|
| **1 — Unblock** | D1, D2, A1 | Chat works. All dialogs open. *(Smallest possible change set with the biggest effect — `import re` + one CSS block.)* |
| **2 — Stabilise** | A2–A7, D3–D9, F1, F2 | Portal + focus trap, streaming contract tests, green suite |
| **3 — Polish** | B (all), C (all), F3, F4 | Focus Profile redesigned, header restructured, CI green |
| **4 — Build** | E1, E2, E3 | Check-in data model, API, escalation scheduler |
| **5 — Surface** | E4, E7 | Ticker UI, close-out ritual, notification actions |
| **6 — Intelligence** | E5, E6 | Richer state packet, prompt rules, pattern detection, weekly review |
| **7 — Harden** | G | Real auth, CORS, rate limiting |

Phase 1 is small enough to ship on its own and immediately resolves 6 of your 8 complaints.

---

## 10. Acceptance Criteria

- [ ] Sending a message returns a complete reply; the reply survives a page reload; zero "Sorry, I lost my connection" bubbles across 20 consecutive sends.
- [ ] A mid-stream failure preserves the partial text and offers Retry — it never deletes what was already shown.
- [ ] Settings & Memory, Focus Profile Setup, Scheduled Check-ins, Lock App / Passcode, and the sidebar calendar icon all open on desktop **and** mobile.
- [ ] Escape closes every dialog; focus returns to the trigger; Tab is trapped inside.
- [ ] Focus Profile Setup renders correctly on all 5 steps and is fully keyboard operable.
- [ ] The chat header shows a single Temporary Chat toggle; the 3-dots menu is gone; the sidebar has no Temporary Chat button.
- [ ] The Today tab shows a live clock, a countdown to the day's close, and a progress ring.
- [ ] Marking an item done updates optimistically and increments the streak exactly once.
- [ ] Missing the check-in produces tiered nudges and, at 02:00, an auto-close that resets the streak.
- [ ] The mentor's first sentence acknowledges any overdue item before anything else.
- [ ] A Sunday weekly review is generated with a concrete adjustment for the coming week.
- [ ] `pytest` → 0 failed. `npm run test` → 0 failed. `tsc -b --noEmit` → clean. `npm run lint` → 0 errors.
- [ ] The `css-contract` test proves no component references an undefined CSS class.

---

## 11. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Nudges feel like nagging | Hard cap 3/day; acknowledgement cancels the ladder; "pause accountability" toggle in Settings; tone rules in the prompt |
| Quiet-hours bypass wakes the user | Only tier ≥ 3, only when explicitly enabled, never after `CHECKIN_HARD_DEADLINE` |
| Larger state packet blows the token budget | `test_token_budget.py` already guards this; re-baseline `docs/token_baseline.json` deliberately, not accidentally |
| Web Push unreliable on iOS Safari | In-app blocking card is the primary channel; push is an enhancement, not a dependency |
| SQLite write contention from a 60s scheduler + chat writes | Enable WAL mode; keep scheduler transactions short; move blocking writes to `asyncio.to_thread` |
| New tables break existing installs | All additive `CREATE TABLE IF NOT EXISTS`; no column drops; back up via the existing [scripts/backup_db.py](scripts/backup_db.py) before Phase 4 |
| Removing the 3-dots orphans a feature | Audit first: Settings, Settings & Memory, Cognitive Mirror, Scheduled Check-ins all remain reachable from the sidebar account menu and `Ctrl+K` |

---

## Appendix A — File Change Map

### Backend

| File | Change |
|---|---|
| [app/main.py](app/main.py) | 🔴 `import re`; guard the post-stream block; `to_thread` the blocking calls; `[STREAM_END]` sentinel; fix `suggested_bridge` overwrite; register `checkin_router` + `checkin_scheduler`; tighten CORS |
| [app/services/gemini_service.py](app/services/gemini_service.py) | No-replay fallback (`emitted_any`), per-model timeout |
| [app/services/openrouter_service.py](app/services/openrouter_service.py) · [app/services/ollama_service.py](app/services/ollama_service.py) | Same fallback fix |
| [app/config/settings.py](app/config/settings.py) | Prune fake model IDs; add `CHECKIN_*` / `TICKER_*` settings |
| [app/memory/memory_manager.py](app/memory/memory_manager.py) | 3 new tables + accessors; WAL mode |
| [app/memory/vector_store.py](app/memory/vector_store.py) | Lazy embedding init; migrate to `langchain-huggingface` |
| `app/routers/checkin_router.py` | **NEW** — `/api/checkin/*` |
| `app/services/checkin_service.py` | **NEW** — check-in domain logic |
| `app/scheduler/checkin_scheduler.py` | **NEW** — 60s escalation ladder |
| `app/services/weekly_review_service.py` | **NEW** — Sunday review |
| [app/accountability/context_packet.py](app/accountability/context_packet.py) | Add check-in / trend / blocker lines |
| [app/accountability/engine.py](app/accountability/engine.py) | Add `checkin` section to `AccountabilityState` |
| [app/prompts/mentor_prompt.py](app/prompts/mentor_prompt.py) | Mandatory-acknowledgement rule |
| [app/services/reflection_agent.py](app/services/reflection_agent.py) | Weekly pattern extraction into `user_memories` |
| [app/routers/tracker_router.py](app/routers/tracker_router.py) | Include check-in status in `/day` |

### Frontend

| File | Change |
|---|---|
| [frontend/src/styles/modal.css](frontend/src/styles/modal.css) | 🔴 Add `.modal-backdrop-scrim` / `.modal-container` / `.modal--*`; add the 10 missing `audit-*` wizard classes |
| [frontend/src/styles/forms.css](frontend/src/styles/forms.css) | Remove duplicate `.custom-input-group` |
| [frontend/src/styles/responsive.css](frontend/src/styles/responsive.css) | Mobile full-screen sheet for `.modal-container` |
| [frontend/src/styles/header.css](frontend/src/styles/header.css) | `.temp-chat-toggle-btn` states |
| [frontend/src/styles/sidebar.css](frontend/src/styles/sidebar.css) | Remove `.temp-chat-btn`; full-width `.new-chat-btn` |
| [frontend/src/styles/calendar.css](frontend/src/styles/calendar.css) | Ticker, progress ring, close-out card, tab styles |
| [frontend/src/components/ui/Modal.tsx](frontend/src/components/ui/Modal.tsx) | Portal, focus trap, refcounted scroll lock |
| [frontend/src/components/layout/ChatHeader.tsx](frontend/src/components/layout/ChatHeader.tsx) | 🟡 Remove overflow menu; add Temporary Chat toggle |
| [frontend/src/components/layout/Sidebar.tsx](frontend/src/components/layout/Sidebar.tsx) | Remove Temporary Chat button |
| [frontend/src/components/LifeAuditWizard.tsx](frontend/src/components/LifeAuditWizard.tsx) | a11y roles, sticky header/footer, error banner, validation |
| [frontend/src/components/Calendar.tsx](frontend/src/components/Calendar.tsx) | Today tab, ticker, ring, close-out card; fix lint |
| [frontend/src/components/settings/SettingsDialog.tsx](frontend/src/components/settings/SettingsDialog.tsx) | Fix `set-state-in-effect` |
| [frontend/src/components/settings/sections/PersonalizationSection.tsx](frontend/src/components/settings/sections/PersonalizationSection.tsx) | Fix `set-state-in-effect` |
| [frontend/src/components/settings/sections/NotificationsSection.tsx](frontend/src/components/settings/sections/NotificationsSection.tsx) | Permission state, Test notification, pause-accountability toggle |
| [frontend/src/App.tsx](frontend/src/App.tsx) | Partial-reply preservation; `retries: 0` on stream; `DailyCheckinCard`; drop `onOpenPasscodeModal` |
| [frontend/src/utils/apiClient.ts](frontend/src/utils/apiClient.ts) | Refuse to retry non-idempotent methods |
| `frontend/src/hooks/useTicker.ts` | **NEW** — 1s tick, visibility-aware |
| `frontend/src/hooks/useScrollLock.ts` | **NEW** — refcounted body scroll lock |
| `frontend/src/components/DailyCheckinCard.tsx` | **NEW** — blocking in-chat check-in |
| [frontend/public/sw.js](frontend/public/sw.js) | Notification actions (`Mark done`, `Open check-in`) |

---

## Appendix B — Verified Baseline (2026-08-26)

```
Backend   : 103 collected → 100 passed, 3 failed, 4 warnings (76.5s)
            (collection alone: 61.3s — see F2)
Frontend  : 17 files → 76 passed, 0 failed (128.5s)
TypeScript: tsc -b --noEmit → clean
ESLint    : 4 errors, 0 warnings
```

Failing backend tests:
```
tests/test_tracker.py::test_materialize_day_idempotent    assert 0 == 1
tests/test_tracker.py::test_get_day_view                  assert 1 == 2
tests/test_tracker_router.py::test_day_and_week_endpoints assert 0 == 1
```
