# ChatGPT-Parity Frontend — Implementation Plan

> **Audience:** a small/fast execution agent (Gemini Flash class).
> **Rule for the executing agent:** do **one phase per run**. Never start phase N+1 before phase N's *Acceptance Criteria* pass. After each phase, update the **Progress Tracker** below (tick the box, repaint the bar, set the date) and commit.
> **Scope:** `frontend/` only. **Zero backend changes.** Every existing API call, payload shape and stream delimiter stays byte-identical. If a phase seems to need a backend change, stop and report instead.

---

## 0. Progress Tracker

**Overall:** `[████████████████████]` **14 / 14 phases — 100%**

| # | Phase | Status | Est. files touched | Depends on | Done on |
|---|---|---|---|---|---|
| F0 | Baseline, visual snapshot & test harness | ☑ Done | 5 | — | 2026-08-25 |
| F1 | Design-token system + light/dark/system theme | ☑ Done | 6 | F0 | 2026-08-25 |
| F2 | CSS de-monolith (4 629 lines → partials) | ☑ Done | 24 | F1 | 2026-08-25 |
| F3 | Purge inline `style={{}}` → classes | ☑ Done | 10 | F2 | 2026-08-25 |
| **F4** | **Streaming perf fix — the "smoothness" phase** | ☑ Done | 7 | F0 | 2026-08-25 |
| F5 | App shell: persistent sidebar, header, centered column | ☑ Done | 6 | F3 | 2026-08-25 |
| F6 | Sidebar v2: date groups, row menu, search | ☑ Done | 6 | F5 | 2026-08-25 |
| F7 | Message v2: real markdown, code blocks, hover actions | ☑ Done | 8 | F5 | 2026-08-25 |
| F8 | Composer v2: ChatGPT pill, tools menu, morphing send | ☑ Done | 5 | F5 | 2026-08-25 |
| **F9** | **Unified Settings dialog (all controls consolidated)** | ☑ Done | 15 | F5 | 2026-08-25 |
| F10 | Motion, scroll anchoring, skeletons, empty states | ☑ Done | 6 | F7, F8 | 2026-08-25 |
| F11 | Keyboard shortcuts, command palette, a11y | ☑ Done | 5 | F9 | 2026-08-25 |
| F12 | Responsive / mobile / PWA polish | ☑ Done | 6 | F10 | 2026-08-25 |
| F13 | Dead-CSS sweep, final acceptance, docs | ☑ Done | ~20 | all | 2026-08-25 |

**Status legend:** ☐ Not started · ◐ In progress · ☑ Done · ⚠ Blocked

> **Fast track:** **F4** is independent of the restyle and is the single biggest perceived-quality win (the UI currently re-renders the entire 1 569-line `App` component every 15 ms while streaming). Do **F0 → F4** first, ship it, then return to F1.

**Bar painting rule** (20 cells):

```
 0/14  [░░░░░░░░░░░░░░░░░░░░]   0%
 1/14  [█░░░░░░░░░░░░░░░░░░░]   7%
 2/14  [███░░░░░░░░░░░░░░░░░]  14%
 3/14  [████░░░░░░░░░░░░░░░░]  21%
 4/14  [██████░░░░░░░░░░░░░░]  29%
 5/14  [███████░░░░░░░░░░░░░]  36%
 6/14  [█████████░░░░░░░░░░░]  43%
 7/14  [██████████░░░░░░░░░░]  50%
 8/14  [███████████░░░░░░░░░]  57%
 9/14  [█████████████░░░░░░░]  64%
10/14  [██████████████░░░░░░]  71%
11/14  [████████████████░░░░]  79%
12/14  [█████████████████░░░]  86%
13/14  [███████████████████░]  93%
14/14  [████████████████████] 100%
```

---

## 1. Current Architecture (verified by inspection)

**Stack:** React 19.2.6 + ReactDOM, Vite, TypeScript 6, Vitest. **No UI library, no CSS framework, no state library, no router, no icon package, no markdown package.** Every icon is a hand-written inline `<svg>`. Everything is one page.

**Measured file sizes** (`frontend/src`):

| File | Lines | Note |
|---|---|---|
| [frontend/src/index.css](../frontend/src/index.css) | **4 629** | one monolith, one `:root`, dark-only |
| [frontend/src/App.tsx](../frontend/src/App.tsx) | **1 569** | ~40 `useState` + 14 `useRef` in one component |
| [frontend/src/components/LifeAuditWizard.tsx](../frontend/src/components/LifeAuditWizard.tsx) | 400 | 5-step modal |
| [frontend/src/components/RoutineSettings.tsx](../frontend/src/components/RoutineSettings.tsx) | 291 | routine CRUD |
| [frontend/src/components/chat/MessageItem.tsx](../frontend/src/components/chat/MessageItem.tsx) | 236 | |
| [frontend/src/components/chat/ChatInput.tsx](../frontend/src/components/chat/ChatInput.tsx) | 228 | heavy inline styles |
| [frontend/src/components/layout/Sidebar.tsx](../frontend/src/components/layout/Sidebar.tsx) | 195 | drawer, not a rail |
| [frontend/src/components/MentorDirectivesBanner.tsx](../frontend/src/components/MentorDirectivesBanner.tsx) | 173 | |
| [frontend/src/App.css](../frontend/src/App.css) | 158 | mostly unused Vite boilerplate |
| [frontend/src/components/DailyBriefingCard.tsx](../frontend/src/components/DailyBriefingCard.tsx) | 153 | |
| [frontend/src/components/PasscodeGate.tsx](../frontend/src/components/PasscodeGate.tsx) | 145 | hardcoded PIN `0808` |
| [frontend/src/utils/markdown.tsx](../frontend/src/utils/markdown.tsx) | **61** | hand-rolled, very limited |

**Existing design tokens** — [frontend/src/index.css](../frontend/src/index.css#L3-L19). Already ChatGPT-adjacent, but dark-only and incomplete:

```
--bg-obsidian #212121   --bg-sidebar #171717   --bg-bubble-user #2f2f2f
--text-primary #ececec  --text-secondary #b4b4b4  --text-muted #8e8e8e
--accent-color #10a37f  --sidebar-width 260px  --header-height 60px
```

**Layout today:**

```
.app-container
├── .sidebar (.open)              ← drawer; overlays even on desktop
├── .chat-space
│   ├── .chat-header              ← title, inline double-click rename
│   ├── MentorDirectivesBanner / DailyBriefingCard / LifeAuditPromptBanner
│   ├── .messages-container       ← MessageItem[] + streaming block
│   └── ChatInput
└── .settings-page                ← full-screen overlay, 3 tabs
```

**Streaming today** — [frontend/src/App.tsx](../frontend/src/App.tsx#L52-L56):
`streamingSessionsRef: Map<hash, StreamState>` holds the raw text, and a `setInterval` calls `setStreamTick(t => t+1)` every 15 ms to force a repaint that advances `charIndex` by 1–12 characters.

**Backend contract (do not change):** `POST /api/chat/stream` returns a chunked body using literal markers `[THOUGHT]`, `[TASK_PROPOSAL]`, `[ACTION_BRIDGE]`, `[RESEARCH_PLAN]`, `[CONTENT]`. Sessions come from `/api/sessions`; history from `/api/sessions/{hash}/history`. Full surface is in [frontend/src/utils/apiClient.ts](../frontend/src/utils/apiClient.ts) and `App.tsx`.

---

## 2. Diagnosis — why it does not feel like ChatGPT

Each defect maps to exactly one phase.

| # | Defect | Evidence | Fixed in |
|---|---|---|---|
| **V1** | **The whole app re-renders 66×/second while streaming.** `setStreamTick` lives in `App`, so every tick re-renders `App` (1 569 lines) → `Sidebar` → every `MessageItem` → `ChatInput`. This is *the* reason typing and scrolling feel heavy. ChatGPT mutates one leaf node. | `setInterval(..., 15)` + `setStreamTick` in [frontend/src/App.tsx](../frontend/src/App.tsx#L54-L56); consumed at render time via `streamingSessionsRef.current.get(...)`. | **F4** |
| **V2** | **Settings are scattered across five surfaces** — a full-screen `.settings-page` with 3 tabs, two sidebar-footer buttons, the composer `+` popover, the chat header, and a separate Calendar overlay. ChatGPT has **one modal, one left rail**. | `.settings-page` at [frontend/src/App.tsx](../frontend/src/App.tsx#L1320); footer buttons in [frontend/src/components/layout/Sidebar.tsx](../frontend/src/components/layout/Sidebar.tsx#L180-L195); `+` popover in [frontend/src/components/chat/ChatInput.tsx](../frontend/src/components/chat/ChatInput.tsx#L149-L188). | **F9** |
| **V3** | **~60 inline `style={{}}` literals with hardcoded hex.** They cannot be themed, cannot be overridden by CSS, and allocate a fresh object on every render — which compounds V1. | `#2f2f2f`, `#ececec`, `#10a37f`, `#818cf8` inline in `ChatInput.tsx`; the whole push-notification block in `App.tsx` (~L1371-L1400). | **F3** |
| **V4** | **No light theme and no system-preference following.** One dark `:root`, no `prefers-color-scheme`, no `[data-theme]` hook. | [frontend/src/index.css](../frontend/src/index.css#L3-L19) — a single `:root`. | **F1** |
| **V5** | **Markdown renderer is a 61-line hand roll.** Supports only bold, italic, inline code, fenced code and `- ` lists. **No** headings, tables, blockquotes, links, nested lists, ordered lists, horizontal rules, or syntax highlighting. No copy button on code blocks. | [frontend/src/utils/markdown.tsx](../frontend/src/utils/markdown.tsx) | **F7** |
| **V6** | **No hover action row on messages.** ChatGPT's baseline is copy / regenerate / edit / read-aloud / 👍👎. Today only 👍👎 and speak exist, always visible, no copy, no regenerate, no edit. | [frontend/src/components/chat/MessageItem.tsx](../frontend/src/components/chat/MessageItem.tsx) | **F7** |
| **V7** | **Scroll is manual and jumpy.** `isNearBottomRef` + `showScrollButton` + `scrollIntoView` fight each other during streaming; no CSS `overflow-anchor`, so content jitters as tokens land. | scroll handlers in [frontend/src/App.tsx](../frontend/src/App.tsx) | **F10** |
| **V8** | **The sidebar is a mobile drawer on every breakpoint** (`.sidebar.open` + `.sidebar-overlay`). ChatGPT keeps a persistent 260 px rail on desktop that collapses to a 0 px rail with a floating toggle. No date grouping (Today / Yesterday / Previous 7 Days), no per-row `⋯` menu, no search. | [frontend/src/components/layout/Sidebar.tsx](../frontend/src/components/layout/Sidebar.tsx#L60-L75) | **F5**, **F6** |
| **V9** | **Content is not in a fixed reading column.** ChatGPT pins messages to a `max-width: 768px` centred column with the composer in the same column. Current widths vary per block (`800px` inline in `ChatInput`, others unset). | `maxWidth: '800px'` inline at [frontend/src/components/chat/ChatInput.tsx](../frontend/src/components/chat/ChatInput.tsx#L82) | **F5** |
| **V10** | **4 629-line CSS monolith.** Any restyle risks collateral damage, and there is no way to tell dead rules from live ones. | [frontend/src/index.css](../frontend/src/index.css) | **F2**, **F13** |
| **V11** | **No keyboard shortcuts and weak a11y.** No `Ctrl/Cmd+K`, no `Ctrl+Shift+O` (new chat), no `Esc` to close overlays, no focus trap in modals, no visible focus rings, no `aria-live` on the streaming region. | absence across `frontend/src` | **F11** |
| **V12** | **No loading skeletons or polished empty states.** Session switching shows a blank pane; the welcome screen is bespoke rather than ChatGPT's centred greeting + suggestion chips. | `messages-container` welcome block in `App.tsx` | **F10** |
| **V13** | **No component test harness.** `vitest.config.ts` sets `environment: 'node'` and the only test is [frontend/src/\_\_tests\_\_/smoke.test.ts](../frontend/src/__tests__/smoke.test.ts). A 14-phase UI refactor with no component tests will regress silently. | [frontend/vitest.config.ts](../frontend/vitest.config.ts) | **F0** |

**Verdict:** the colour palette is already 80 % of the way there — the gap is **structure, motion and rendering discipline**, not hue. Do not spend phases picking colours.

---

## 3. What to reuse vs. what to change

### Reuse as-is — do not touch
- All API calls, routes, payloads, and the `[THOUGHT]`/`[CONTENT]` stream-marker parser. **Backend contract is frozen.**
- `fetchWithRetry` / `fetchJsonWithRetry` / `getErrorMessage` in [frontend/src/utils/apiClient.ts](../frontend/src/utils/apiClient.ts).
- `AudioQueuePlayer`, `filterTextForTTS`, `detectSentences` in [frontend/src/utils/audioPlayer.ts](../frontend/src/utils/audioPlayer.ts).
- `subscribeUserToPush` in [frontend/src/utils/push.ts](../frontend/src/utils/push.ts) and [frontend/public/sw.js](../frontend/public/sw.js).
- The existing token *values* (`#212121`, `#171717`, `#10a37f`) — they become the dark theme.
- `ErrorBoundary`, `ToastStack`, and the `localStorage` keys (`mentor_authenticated`, `mentor_auto_speak`, `mentor_voice`).
- Every domain feature: routines, life audit, cognitive mirror, goals, directives, briefings, task proposals, action bridges. **Nothing is deleted — it is relocated.**

### Change
- `index.css` → `src/styles/` partials, one concern per file.
- Inline `style={{}}` → semantic class names.
- `App.tsx` → shell only; state moves into focused hooks/contexts.
- `.settings-page` (3 tabs) → `<SettingsDialog>` (7 sections, left rail).
- `utils/markdown.tsx` → `react-markdown` pipeline (keep the file as a thin re-export for one release).
- `Sidebar` drawer → persistent collapsible rail.

### Do not build
- **No backend changes. No new API endpoints.** If a setting has no persistence today (e.g. theme), persist it in `localStorage`.
- No design system / component library (`shadcn`, MUI, Chakra). Hand-rolled CSS + the existing inline SVGs.
- No global state library. React Context + `useReducer` is sufficient at this size.
- No router. The app stays single-page; overlays are state, not routes.
- No rename of any `localStorage` key (would log the user out / lose voice prefs).
- No CSS-in-JS, no Tailwind. Adding a build-time CSS pipeline is out of scope.

### Approved new dependencies (the **only** ones)

| Package | Why | Phase |
|---|---|---|
| `react-markdown` | replaces the 61-line hand roll (V5) | F7 |
| `remark-gfm` | tables, strikethrough, task lists, autolinks | F7 |
| `rehype-highlight` + `highlight.js` | code syntax highlighting | F7 |
| `@testing-library/react`, `@testing-library/user-event`, `jsdom` (dev) | component tests (V13) | F0 |

Pin exact versions. Nothing else may be added without stopping and asking.

---

## 4. Target Architecture

```mermaid
flowchart TB
    A["App.tsx (shell, ~250 lines)"] --> B["AppProviders"]
    B --> C["SessionProvider<br/>sessions, history, switch"]
    B --> D["StreamProvider<br/>ref-only, no re-render"]
    B --> E["SettingsProvider<br/>theme, voice, push, prefs"]
    A --> F["<SidebarRail/>"]
    A --> G["<ChatView/>"]
    A --> H["<SettingsDialog/>"]
    G --> I["<MessageList/>"]
    I --> J["<MessageItem/> (memo)"]
    I --> K["<StreamingMessage/><br/>subscribes to StreamProvider<br/>ONLY this node repaints"]
    G --> L["<Composer/>"]
    H --> M["7 settings sections"]
```

**Principle:** *one reading column, one settings surface, one node repaints while streaming.*

**Target directory shape:**

```
frontend/src/
├── App.tsx                     # shell only
├── styles/
│   ├── tokens.css              # F1 — the ONLY place colours are defined
│   ├── base.css  reset.css
│   ├── layout.css  sidebar.css  header.css
│   ├── message.css  markdown.css  composer.css
│   ├── settings.css  modal.css  forms.css
│   ├── banners.css  animations.css  utilities.css
│   └── index.css               # @import manifest
├── context/
│   ├── ThemeContext.tsx  SettingsContext.tsx
│   ├── SessionContext.tsx  StreamContext.tsx
├── hooks/
│   ├── useStreamSubscription.ts  useAutoScroll.ts
│   ├── useHotkeys.ts  useMediaQuery.ts  useFocusTrap.ts
├── components/
│   ├── layout/    AppShell SidebarRail ChatHeader
│   ├── chat/      MessageList MessageItem StreamingMessage
│   │              MessageActions Composer ComposerTools WelcomeScreen
│   ├── settings/  SettingsDialog SettingsNav + 7 section files
│   └── ui/        Modal Dialog Switch Select Button Tooltip Menu Skeleton
```

---

## 5. Settings Consolidation Map

**This is the core of the request: every control that exists anywhere in the UI today gets a home in one ChatGPT-style dialog.** Nothing is dropped. `←` marks where it lives today.

The dialog is a centred modal, `680×560`, with a left rail of 7 sections. Exactly ChatGPT's shape.

### 5.1 `General`
| Control | Type | Source | Persistence |
|---|---|---|---|
| Theme | segmented `System / Light / Dark` | **new** (V4) | `localStorage: mentor_theme` |
| Accent colour | 6 swatches | **new** | `localStorage: mentor_accent` |
| Message density | segmented `Comfortable / Compact` | **new** | `localStorage: mentor_density` |
| Send with Enter | switch (off ⇒ Ctrl+Enter) | **new** | `localStorage: mentor_send_on_enter` |
| Show internal monologue by default | switch | ← `openThoughtIds` default in `App.tsx` | `localStorage: mentor_show_thoughts` |
| Archive all chats | button + confirm | **new** (client-side hide only — **no** backend call) | `localStorage: mentor_archived_sessions` |
| Delete all chats | danger button + typed confirm | ← loops existing `DELETE /api/sessions/{hash}` | server |

### 5.2 `Notifications`
| Control | Type | Source |
|---|---|---|
| Push notifications | switch + live permission chip | ← Memory tab, `App.tsx` ~L1371-L1400 |
| Re-sync subscription | secondary button | ← same block |
| Permission-denied hint (iOS copy) | inline callout | ← same block, currently an inline-styled `div` |
| Scheduled check-ins | read-only list + count | ← `CalendarView` overlay ([frontend/src/components/Calendar.tsx](../frontend/src/components/Calendar.tsx)) |

### 5.3 `Personalization`
| Control | Type | Source |
|---|---|---|
| Custom instructions ("Adaptive Style Notes") | textarea + Save → `PUT /api/profile/meta` | ← Memory tab |
| Memory — Core Context | list, inline edit, delete | ← `renderMemorySection('stable')` |
| Memory — Current Situation | list, inline edit, delete | ← `renderMemorySection('dynamic')` |
| Memory — Communication Patterns | list, inline edit, delete | ← `renderMemorySection('pattern')` |
| Interaction count | stat chip | ← Memory tab footer |
| Focus Profile Setup | button → opens `LifeAuditWizard` | ← Sidebar footer button |
| Re-run profile analysis | button → `POST /api/profile/cognitive/seed` | ← Cognitive Mirror header |

### 5.4 `Speech`
| Control | Type | Source |
|---|---|---|
| Voice | `<Select>` from `GET /api/audio/voices` | ← Memory tab |
| Play preview | icon button | ← Memory tab |
| Auto-speak responses | switch | ← Memory tab |
| Auto-speak only for proactive messages | switch | **new**, `localStorage` |

### 5.5 `Routines` *(the app's "Custom Features" — ChatGPT's Builder-profile slot)*
| Control | Source |
|---|---|
| Full routine CRUD + enable/disable | ← [frontend/src/components/RoutineSettings.tsx](../frontend/src/components/RoutineSettings.tsx), embedded **unchanged** as the section body |

### 5.6 `Insights` *(Cognitive Mirror — ChatGPT has no analogue; keep it, ChatGPT-styled)*
| Control | Source |
|---|---|
| Today / Growth / Reflections sub-tabs | ← `renderCognitiveMirror()` in `App.tsx` |
| Goals: create, checklist toggle, status toggle, delete | ← Cognitive Mirror tab |
| Mentor directives + compliance score | ← [frontend/src/components/MentorDirectivesBanner.tsx](../frontend/src/components/MentorDirectivesBanner.tsx) (banner stays in chat; the full view moves here) |

### 5.7 `Security`
| Control | Type | Source |
|---|---|---|
| App lock (passcode) | switch | ← [frontend/src/components/PasscodeGate.tsx](../frontend/src/components/PasscodeGate.tsx), `localStorage: mentor_authenticated` |
| Change passcode | 4-digit flow | ← currently hardcoded `0808`; move to `localStorage: mentor_passcode` with `0808` as the fallback default |
| Lock now | button | **new** |
| Log out of this device | button (clears the `mentor_*` keys) | **new** |

> **Security note for the executing agent:** this passcode is a *local convenience lock only* — it is not authentication and must never be described as such in UI copy. Store it as-is in `localStorage`; do **not** invent a hash, a backend check, or a "secure" claim.

### 5.8 What stays **out** of the dialog (stays in the chat surface)
- Web Search / Deep Research toggles → they are per-message tools; they belong in the composer `+` menu (ChatGPT does the same).
- Session rename / delete → per-row `⋯` menu in the sidebar (F6).
- Daily briefing card, directives banner, life-audit prompt banner → in-chat cards.

---

# PHASES

> Each phase is self-contained. Read *Do → Contract → Acceptance → Test → Rollback*, implement, stop, update §0.
> **Universal rule:** after every phase run `npm run lint && npx tsc -b --noEmit && npm test && npm run build` inside `frontend/`. All four must pass. A phase is not done until they do.

---

## ☐ F0 — Baseline, visual snapshot & test harness

**Why:** 14 phases of UI surgery with one `node`-environment smoke test is a guaranteed silent regression. Build the net first.

**Do**
1. `git checkout -b feat/chatgpt-ui` and commit the untouched tree as the rollback point.
2. Capture a **visual baseline**. Run `npm run dev`, and save PNGs to `docs/ui-baseline/` for: empty chat, chat with 5+ messages, mid-stream, settings page (all 3 tabs), sidebar open on mobile width (390 px), Life Audit wizard, Calendar overlay, Passcode gate. These are the "did I break it" reference for every later phase.
3. Install dev deps, pinned:
   `npm i -D @testing-library/react @testing-library/user-event @testing-library/jest-dom jsdom`
4. Rewrite [frontend/vitest.config.ts](../frontend/vitest.config.ts): `environment: 'jsdom'`, `setupFiles: ['./src/__tests__/setup.ts']`, `globals: true`, and widen `include` to `src/**/*.test.{ts,tsx}`.
5. Create `src/__tests__/setup.ts`: import `@testing-library/jest-dom/vitest`; stub `matchMedia`, `ResizeObserver`, `scrollIntoView`, `HTMLMediaElement.prototype.play`, and `navigator.mediaDevices` — jsdom implements none of them and every one of them is used by this app.
6. Create `src/__tests__/utils/renderWithProviders.tsx` — a `render()` wrapper. It is a pass-through today; F1/F4/F9 will add providers to it, so every later test keeps working unchanged.
7. Add `src/__tests__/App.smoke.test.tsx`: mock `fetch` globally (return `[]` for `/api/sessions`, `{}` elsewhere), render `<App/>` past the passcode gate by pre-seeding `localStorage.mentor_authenticated = 'true'`, and assert the composer textarea and the sidebar "New Chat" button are present.
8. Add `"typecheck": "tsc -b --noEmit"` to `frontend/package.json` scripts.
9. Record the CSS baseline: `docs/ui-baseline/css-metrics.json` = `{"index_css_lines": 4629, "app_tsx_lines": 1569, "inline_style_count": <count of "style={{" across src>, "recorded": "2026-08-25"}`.

**Contract:** zero changes to any `src/*.tsx` render output. This phase adds files and config only.

**Acceptance**
- `npm test` passes with **≥ 2** test files.
- `npm run typecheck`, `npm run lint`, `npm run build` all pass.
- 8 baseline PNGs exist under `docs/ui-baseline/`.
- `docs/ui-baseline/css-metrics.json` exists with non-zero values.
- The app still runs and looks **pixel-identical** to the baseline.

**Test:** `src/__tests__/App.smoke.test.tsx::renders composer and new chat button`.

**Rollback:** `git checkout -- frontend/vitest.config.ts && rm -r frontend/src/__tests__/setup.ts`.

---

## ☐ F4 — Streaming performance fix *(do this immediately after F0)*

> Placed out of numeric order deliberately. It depends only on F0, it is the single largest perceived-quality win, and doing it before the restyle means every later phase is developed against the *fast* app.

**Why:** [frontend/src/App.tsx](../frontend/src/App.tsx#L54-L56) runs `setInterval(() => setStreamTick(t => t + 1), 15)`. `streamTick` is `App` state, so **every 15 ms the entire tree re-renders**: `App` (1 569 lines, ~40 hooks) → `Sidebar` → `RoutineLauncher` → every `MessageItem` → `ChatInput`. Combined with V3's fresh inline-style objects, this is why typing during a stream stutters. ChatGPT streams by mutating one leaf.

**Do**
1. Create `src/context/StreamContext.tsx`. It owns the existing `Map<string, StreamState>` **in a ref** and exposes an emitter — **no React state at all**:
   ```tsx
   type Listener = (s: StreamState) => void;
   interface StreamApi {
     get(hash: string): StreamState | undefined;
     set(hash: string, next: StreamState): void;    // notifies only that hash's listeners
     clear(hash: string): void;
     subscribe(hash: string, fn: Listener): () => void;
     isStreaming(hash: string): boolean;
   }
   ```
   Keep `Map<string, Set<Listener>>` for subscribers. `set()` writes the ref, then calls only the listeners for that `hash`.
2. Create `src/hooks/useStreamSubscription.ts` — `useSyncExternalStore`-based, returning the current `StreamState | undefined` for one hash. Only components that call it re-render.
3. Create `src/components/chat/StreamingMessage.tsx`. It subscribes to one hash and owns the typewriter **locally**:
   - Replace `setInterval(15ms)` with `requestAnimationFrame`. Compute characters-to-advance from elapsed time, not from tick count: `chars = clamp(round(elapsedMs * CHARS_PER_MS), 1, pending)` with `CHARS_PER_MS = 0.09` (≈ 90 chars/s, ChatGPT-like). This makes speed frame-rate independent.
   - Cancel the rAF loop when `pending === 0 && isNetworkDone`.
   - Call `cancelAnimationFrame` in the effect cleanup — a leaked loop here is a battery bug on mobile.
   - Write the visible text with `useState` **inside this component only**.
4. Move the phase-`thinking` indicator, the research-plan approval card, and the streaming feedback row into `StreamingMessage`.
5. In `App.tsx`: delete `streamTick`, `setStreamTick`, `streamIntervalRef`, and the `setInterval`. Replace `streamingSessionsRef.current.get(...)` reads with `streamApi`. The network reader (`onChunk`) now calls `streamApi.set(hash, ...)`.
6. Wrap `MessageItem` in `React.memo` with an explicit comparator on `(msg.content, msg.task_status, msg.action_bridge?.status, rating, isThoughtOpen, isSpeaking)`. Wrap every callback passed into it in `useCallback` — memo is useless while props are new closures each render.
7. Wrap `Sidebar` and `ChatInput` in `React.memo` too, and `useCallback` their handlers in `App`.
8. Add `content-visibility: auto; contain-intrinsic-size: 0 220px;` to `.message-row` in CSS so off-screen messages skip layout in long threads.
9. Keep TTS sentence-queueing behaviour byte-identical: `StreamingMessage` calls the same `detectSentences` / `AudioQueuePlayer` path via a callback prop.

**Contract:** the network layer, the marker parser, and the message-persistence flow are untouched. **Only where the typewriter state lives changes.** Multi-session background streaming must keep working — a stream started in session A must continue and be complete when the user switches back from B.

**Acceptance**
- React DevTools Profiler, during an active stream: `App`, `Sidebar` and `ChatInput` render **0 times per second**. Only `StreamingMessage` re-renders.
- Typing in the composer during a stream drops **no** characters and stays at 60 fps.
- Text reveal speed is visually the same as before on a 144 Hz and a 60 Hz display (frame-rate independence).
- Switching sessions mid-stream, then switching back, shows the completed message.
- Stopping generation cancels the rAF loop — confirm with a `console.count` in dev, then remove it.
- No `setInterval` remains anywhere in `src/` for streaming (`grep -rn "setInterval" src/` shows only the recording timer and the directives 30 s poll).

**Test:** `src/__tests__/streaming.test.tsx`
- `test_only_streaming_node_rerenders` — render a probe component that increments a counter in its body; assert the counter does not move while `streamApi.set` is called 50×.
- `test_typewriter_reveals_all_text` — drive `rAF` with fake timers, assert the final text equals the raw text exactly.
- `test_raf_cancelled_on_unmount` — spy on `cancelAnimationFrame`.
- `test_background_session_stream_survives_switch`.
- `test_subscribe_only_notifies_matching_hash`.

**Rollback:** the phase is one commit; `git revert` restores the interval.

---

## ☐ F1 — Design-token system + light/dark/system theme

**Do**
1. Create `src/styles/tokens.css`. **This becomes the only file in the repo allowed to contain a hex colour.** Structure:
   - `:root` — primitives (`--gray-50` … `--gray-950`, `--green-500: #10a37f`, radii, spacing scale `--space-1..12`, `--radius-sm/md/lg/xl/full`, `--shadow-sm/md/lg`, `--z-dropdown/modal/toast`, `--font-sans`, type scale, `--dur-fast: 120ms`, `--dur-base: 200ms`, `--ease-out: cubic-bezier(0.16,1,0.3,1)`).
   - `[data-theme='dark']` — semantic aliases. **Seed them with today's exact values** so dark mode is pixel-identical to now: `--bg-app:#212121`, `--bg-sidebar:#171717`, `--bg-elevated:#2f2f2f`, `--bg-bubble-user:#2f2f2f`, `--text-primary:#ececec`, `--text-secondary:#b4b4b4`, `--text-muted:#8e8e8e`, `--border-subtle:rgba(255,255,255,.1)`, `--accent:#10a37f`.
   - `[data-theme='light']` — ChatGPT light: `--bg-app:#ffffff`, `--bg-sidebar:#f9f9f9`, `--bg-elevated:#ffffff`, `--bg-bubble-user:#f4f4f4`, `--text-primary:#0d0d0d`, `--text-secondary:#5d5d5d`, `--text-muted:#8f8f8f`, `--border-subtle:rgba(0,0,0,.1)`, `--accent:#10a37f`.
2. **Keep the old variable names as aliases** so all 4 629 lines keep working untouched: `--bg-obsidian: var(--bg-app); --bg-chat: var(--bg-app); --bg-sidebar: var(--bg-sidebar); --accent-color: var(--accent);` etc. Do **not** find-and-replace variable names in this phase — that is F2's job, done file by file.
3. Create `src/context/ThemeContext.tsx`: `theme: 'system'|'light'|'dark'`, resolved via `matchMedia('(prefers-color-scheme: dark)')` with a live listener. Write the resolved value to `document.documentElement.dataset.theme`. Persist the *preference* (not the resolved value) to `localStorage: mentor_theme`, default `'system'`.
4. Add an anti-flash inline script in [frontend/index.html](../frontend/index.html) `<head>`, before any CSS:
   ```html
   <script>try{var t=localStorage.getItem('mentor_theme')||'system';document.documentElement.dataset.theme=t==='system'?(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):t}catch(e){document.documentElement.dataset.theme='dark'}</script>
   ```
   Also add `<meta name="color-scheme" content="dark light">`.
5. Wrap `<App/>` in `<ThemeProvider>` in [frontend/src/main.tsx](../frontend/src/main.tsx). Add it to `renderWithProviders`.
6. `@import './styles/tokens.css';` as the **first** line of `index.css`.
7. Add an accent-colour token set (`--accent` swatches: green `#10a37f`, blue `#2563eb`, purple `#7c3aed`, amber `#d97706`, rose `#e11d48`, slate `#475569`) driven by `data-accent` on `<html>`.

**Contract:** in dark mode the app must be **pixel-identical to the F0 baseline PNGs**. Light mode is allowed to look broken at this stage — F2/F3 fix it. Do not change a single component file except `main.tsx`.

**Acceptance**
- Toggling `document.documentElement.dataset.theme` in DevTools visibly switches the palette.
- Hard refresh with `mentor_theme='light'` shows **no dark flash** (the inline script runs before paint).
- Dark mode diffed against the F0 PNGs: no visible difference.
- `grep -c "#" src/styles/tokens.css` > 40, and no *new* hex literals were added anywhere else.

**Test:** `src/__tests__/theme.test.tsx` — `test_defaults_to_system`, `test_persists_choice_to_localstorage`, `test_reacts_to_matchmedia_change` (fire the stubbed listener), `test_sets_data_theme_attribute`.

---

## ☐ F2 — CSS de-monolith

**Why:** V10. You cannot safely restyle 4 629 lines you cannot navigate.

**Do**
1. Create `src/styles/` and move rules out of `index.css` **verbatim** — cut and paste, no rewriting — into:
   `reset.css`, `base.css` (html/body/scrollbars/typography), `layout.css` (`.app-container`, `.chat-space`), `sidebar.css`, `header.css`, `message.css`, `markdown.css`, `composer.css`, `settings.css`, `modal.css` (`.memory-panel*`, overlays), `forms.css` (`.switch`, `.slider`, inputs, `select`), `banners.css` (directives / briefing / audit prompt), `cards.css` (`.task-proposal-card`, `.action-bridge-card`, `.thought-log-container`), `passcode.css`, `toast.css`, `animations.css` (every `@keyframes`), `responsive.css` (every `@media`), `utilities.css`.
2. `index.css` becomes an `@import` manifest **only** — tokens first, reset, base, then the rest. Import order matters: preserve the original source order within each group so specificity ties still resolve the same way.
3. Fold [frontend/src/App.css](../frontend/src/App.css) (158 lines, mostly Vite boilerplate) into the partials and delete it plus its import from `App.tsx`. Fold [frontend/src/components/Calendar.css](../frontend/src/components/Calendar.css) into `cards.css`.
4. Add a one-line comment header to each partial naming what it owns and which components use it.
5. Add `/* @deprecated — remove in F13 */` above any rule you can prove is unreferenced (search the class name across `src/`). **Do not delete anything in this phase** — dead-code removal is F13.

**Contract:** **zero visual change, in both themes.** This is a pure move. If a diff appears, an import landed in the wrong order — fix the order, do not patch the rule.

**Acceptance**
- No single file in `src/styles/` exceeds **600 lines**.
- `index.css` is `@import` statements and comments only.
- Total line count across `src/styles/` is within ±2 % of 4 629 + 158 + 81.
- All 8 F0 baseline screenshots still match in dark mode.
- `App.css` and `Calendar.css` are deleted and no import references them.

**Test:** `src/__tests__/styles.test.ts` — read `index.css`, assert it contains only `@import`/comment/blank lines, and assert every imported path exists on disk.

---

## ☐ F3 — Purge inline styles

**Why:** V3 — ~60 inline `style={{}}` blocks with hardcoded hex make light mode impossible and allocate objects on every render.

**Do**
1. Enumerate them: `grep -rn "style={{" frontend/src --include=*.tsx`. Record the count in `docs/ui-baseline/css-metrics.json` as `inline_style_count_before`.
2. Convert each to a class in the matching F2 partial, using **token variables only** — never a literal hex.
   - [frontend/src/components/chat/ChatInput.tsx](../frontend/src/components/chat/ChatInput.tsx): `.search-indicators`, `.search-chip`, `.search-chip--web`, `.search-chip--deep`, `.input-popover-menu`, `.input-popover-item`.
   - Replace the `onMouseOver` / `onMouseOut` background-swapping handlers in the popover with a plain `:hover` rule. They are re-render churn and they break keyboard focus.
   - [frontend/src/App.tsx](../frontend/src/App.tsx): the entire push-notification block (`.push-status-wrapper`, `.status-chip--active`, `.btn-resync`, `.push-message-banner`, `.push-message-banner--ok|--error`, `.push-hint-box`), plus `.sidebar-divider`, and the `marginRight/verticalAlign` spacing on every inline `<svg>`.
   - [frontend/src/components/layout/Sidebar.tsx](../frontend/src/components/layout/Sidebar.tsx): `.sidebar-header-actions`, `.sidebar-footer`, `.sessions-label--first`.
   - Sweep `MessageItem.tsx`, `DailyBriefingCard.tsx`, `MentorDirectivesBanner.tsx`, `RoutineSettings.tsx`, `LifeAuditWizard.tsx`, `Calendar.tsx`, `Toast.tsx` the same way.
3. Standardise icon sizing: one `.icon` class with `--icon-size` (default `18px`), `stroke: currentColor`, `fill: none`, `flex-shrink: 0`, `vertical-align: -0.125em`. Remove per-SVG inline `style`.
4. **Allowed exceptions** — dynamic values only, and they must reference a token: progress-bar `width: ${pct}%`, an animation `animationDelay`, a measured height. Everything else must be a class.

**Contract:** identical dark-mode rendering. Light mode should now look *correct*, not just non-crashing — this phase is what makes F1 real.

**Acceptance**
- `grep -rn "style={{" frontend/src --include=*.tsx | wc -l` ≤ **8**, and each survivor is a documented dynamic-value exception with a comment.
- `grep -rnE "#[0-9a-fA-F]{3,8}" frontend/src --include=*.tsx` returns **0**.
- No `onMouseOver`/`onMouseOut` handler exists purely to change a style.
- Light mode is fully legible: every text/background pair passes WCAG AA (4.5:1). Spot-check the composer, sidebar, user bubble, code block, popover menu, and the push callout.

**Test:** `src/__tests__/no-inline-styles.test.ts` — walk `src/**/*.tsx`, fail on any hex literal, and fail if `style={{` count exceeds 8. This test is a permanent guardrail; keep it for all later phases.

---

## ☐ F5 — App shell: persistent sidebar, header, centered column

**Do**
1. Create `src/components/layout/AppShell.tsx` — a CSS-grid shell:
   ```
   grid-template-columns: var(--sidebar-w) 1fr;   /* --sidebar-w: 260px | 0px */
   grid-template-rows: auto 1fr auto;
   ```
   Collapse by animating `--sidebar-w` to `0px` with `transition: var(--dur-base) var(--ease-out)`, `overflow: hidden` on the rail. **Do not** animate `display` or unmount the rail — that causes the sessions list to refetch and flash.
2. Breakpoint behaviour, matching ChatGPT exactly:
   - `≥ 768px` — rail is **persistent** and in flow. Collapsed state persists to `localStorage: mentor_sidebar_collapsed`. When collapsed, a floating toggle + "new chat" button pin to the top-left.
   - `< 768px` — rail becomes `position: fixed` overlay + scrim, exactly today's drawer behaviour. Add swipe-to-close and `body { overflow: hidden }` while open.
   Drive this from `useMediaQuery('(min-width: 768px)')`, not from CSS alone, so the toggle button's `aria-expanded` is correct.
3. Create `src/components/layout/ChatHeader.tsx`, height `52px`, transparent with `backdrop-filter: blur(12px)` and a border that only appears once scrolled (`.is-scrolled`):
   - left: sidebar toggle (mobile / collapsed only) + session title as a **`⌄` menu button**, not a double-click target.
   - title menu: Rename · Delete · Temporary chat (V12/D-fix for double-click discoverability).
   - right: `⋯` overflow → Settings, Focus Profile, Scheduled check-ins.
   - Remove the inline-edit-title-in-header flow; rename now happens in a small `<Modal>` shared with the sidebar row menu (F6).
4. Create `.content-column`: `width: 100%; max-width: var(--content-max, 768px); margin-inline: auto; padding-inline: var(--space-4);`. Apply it to the message list **and** the composer so they share one optical axis. Replace the `maxWidth:'800px'` inline value in `ChatInput`.
5. Composer becomes sticky at the bottom of the chat pane with a top fade mask (`mask-image: linear-gradient(to bottom, transparent, black 24px)`) so text scrolls *under* it — a signature ChatGPT detail.
6. Move the in-chat banners (`MentorDirectivesBanner`, `DailyBriefingCard`, `LifeAuditPromptBanner`) inside `.content-column` so they align with messages instead of spanning full width.

**Contract:** no data-fetching logic moves in this phase. `AppShell` receives slots as props/children; `App.tsx` still owns the state.

**Acceptance**
- At ≥ 768 px the rail is visible by default, and collapsing it does **not** unmount `Sidebar` (verify: no `/api/sessions` refetch in the Network tab).
- Collapsed state survives a reload.
- At < 768 px the drawer + scrim behave exactly as the F0 mobile baseline.
- Messages and composer are centred in the same 768 px column at every width ≥ 768 px.
- The header border appears only after scrolling ≥ 8 px.
- No horizontal scrollbar at 320, 390, 768, 1024, 1440, 2560 px.

**Test:** `src/__tests__/shell.test.tsx` — `test_sidebar_persists_collapsed_state`, `test_mobile_drawer_locks_body_scroll`, `test_header_menu_opens_rename_modal`, `test_content_column_max_width_applied`.

---

## ☐ F6 — Sidebar v2

**Do**
1. Group sessions by `updated_at` into **Today / Yesterday / Previous 7 Days / Previous 30 Days / <Month Year>**, computed client-side. Keep the existing special-casing: `main_chat_*` pins to the top as **Home Base**, above all date groups; routines keep their launcher block.
2. Replace the always-visible delete icon with a **`⋯` row menu** appearing on hover/focus: Rename · Duplicate title *(client-side only — no backend)* · Delete. Menu closes on `Esc`, outside click, and route change; the trigger keeps focus on close.
3. Delete becomes a `<ConfirmDialog>` (title, warning, Cancel / Delete). No `window.confirm`.
4. Add a session filter input at the top of the list — pure client-side `title.toLowerCase().includes(q)`, debounced 120 ms, with a "No chats found" empty state. **No backend search endpoint.**
5. Bottom of the rail: a single **account row** (avatar circle with the user's initial, the name `Hari`, `⌄`) that opens a menu: Settings · Focus Profile · Scheduled check-ins · Lock now. This replaces the two `memory-settings-btn` buttons in the footer.
6. Row styling to match ChatGPT: `border-radius: 8px`, `height: 36px`, hover `--bg-hover`, active row gets `--bg-elevated`, title truncates with `text-overflow: ellipsis` and the `⋯` sits in a gradient fade so long titles slide under it.
7. Virtualise only if `sessions.length > 200` — implement a simple windowed slice, no dependency. Otherwise render all.

**Contract:** the sidebar continues to receive the same props it does today plus the new callbacks. No new API calls.

**Acceptance**
- A session updated 3 hours ago appears under **Today**; one from 8 days ago under **Previous 30 Days**.
- The `⋯` menu is reachable by keyboard (`Tab` to row → `Enter` opens menu → arrows navigate → `Esc` closes and restores focus).
- Deleting requires explicit confirmation; cancelling deletes nothing.
- Filtering to a non-matching string shows the empty state, and clearing restores the full grouped list.
- Home Base stays pinned regardless of its timestamp.

**Test:** `src/__tests__/sidebar.test.tsx` — `test_groups_by_relative_date` (inject fixed `Date`), `test_home_base_pinned_first`, `test_row_menu_keyboard_nav`, `test_delete_requires_confirm`, `test_filter_matches_case_insensitively`, `test_empty_state_renders`.

---

## ☐ F7 — Message v2

**Do**
1. Install the pinned markdown stack (§3). Create `src/components/chat/Markdown.tsx` wrapping `react-markdown` with `remarkPlugins=[remarkGfm]` and `rehypePlugins=[rehypeHighlight]`.
   - **Security:** do **not** enable `rehype-raw` and do **not** pass `dangerouslySetInnerHTML`. `react-markdown` escapes HTML by default — keep it that way. Model output is untrusted input.
   - Custom renderers: `a` → `target="_blank" rel="noopener noreferrer"`; `code` → the block below; `table` → wrapped in `.md-table-wrap` with `overflow-x:auto`; `h1..h4` → tightened margins.
2. Create `src/components/chat/CodeBlock.tsx`: language label top-left, **Copy button** top-right that swaps to a check for 1.5 s, `overflow-x:auto`, `tab-size: 2`. Style `markdown.css` for both themes using `highlight.js` `github` (light) / `github-dark` (dark) themes selected by `[data-theme]`.
3. Keep [frontend/src/utils/markdown.tsx](../frontend/src/utils/markdown.tsx) as a thin re-export of `<Markdown/>` for one release so no import breaks; mark it `@deprecated` and delete it in F13.
4. Create `src/components/chat/MessageActions.tsx` — the hover row under **assistant** messages, `opacity: 0` → `1` on `.message-row:hover, :focus-within` (always visible on touch, detect via `(hover: none)`):
   - **Copy** (`navigator.clipboard.writeText` on the raw markdown, with a `document.execCommand` fallback for non-secure contexts) → toast "Copied".
   - **Read aloud** ← the existing TTS speak button, moved here.
   - **👍 / 👎** ← the existing feedback buttons, moved here; keep `POST /api/feedback` unchanged.
   - **Regenerate** — re-sends the preceding user message. Implement by reusing the existing send path with the last user content; **no new endpoint**. Disable while streaming.
5. User messages: ChatGPT styling — right-aligned bubble, `--bg-bubble-user`, `border-radius: 18px`, `max-width: 70%`, `padding: 10px 16px`. On hover show **Copy** and **Edit**. *Edit* fills the composer with the original text and marks the message for resend; it does **not** mutate history server-side.
6. Convert the thought log to a ChatGPT-style reasoning disclosure: a `.thought-toggle` button reading `Thought for a moment` with a chevron, expanding a `--text-secondary`, smaller-type block. Animate with `grid-template-rows: 0fr → 1fr` (jank-free height animation, no `max-height` guessing).
7. Keep `task_proposal`, `action_bridge`, `research_plan` and the proactive-intervention badge **functionally identical** — restyle only: `border: 1px solid var(--border-subtle)`, `border-radius: 12px`, `background: var(--bg-elevated)`, buttons using the shared `<Button>`.
8. Add `role="article"` + `aria-label="Assistant message"` per row; the live streaming region gets `aria-live="polite" aria-atomic="false"`.

**Contract:** every existing callback prop on `MessageItem` keeps its name and signature. Approve/decline flows and their server sync are untouched.

**Acceptance**
- A message containing a GFM table, a nested ordered list, `> blockquote`, `# heading`, a link, and a ```` ```python ```` block renders all of them correctly in **both** themes.
- Code blocks show the language label and a working Copy button.
- Raw HTML in model output (e.g. `<img onerror=alert(1)>`) renders as **escaped text**, never as an element. Add this as an explicit test.
- Action row is hidden until hover on pointer devices, always visible on touch, and fully keyboard reachable.
- Regenerate produces a new assistant message without creating a duplicate user message.
- Long unbroken tokens (a 500-char URL) do not cause horizontal page scroll (`overflow-wrap: anywhere` on message body).

**Test:** `src/__tests__/message.test.tsx`
- `test_renders_gfm_table_and_headings`
- `test_escapes_raw_html` *(security — hard fail)*
- `test_code_block_copy_writes_clipboard`
- `test_actions_hidden_until_hover`
- `test_thought_disclosure_toggles`
- `test_task_proposal_approve_calls_handler`
- `test_long_token_does_not_overflow`

---

## ☐ F8 — Composer v2

**Do**
1. Create `src/components/chat/Composer.tsx` (replacing `ChatInput`, keeping the same props + the new ones). ChatGPT geometry: `border-radius: 26px`, `background: var(--bg-elevated)`, `border: 1px solid var(--border-subtle)`, `box-shadow: var(--shadow-md)`, min-height `52px`, max-height `200px` then internal scroll, `padding: 12px 12px 12px 16px`.
2. Replace the manual `e.target.style.height = scrollHeight` autosize with a `useAutosizeTextarea` hook that resets to `auto` before measuring and clamps to `--composer-max-h`. Guard against the current bug where clearing the value leaves a stale height.
3. Left `+` button opens a proper `<Menu>` (F11's shared primitive): **Web Search** ✓, **Deep Research** ✓, **Attach file** (disabled, tooltip "Coming soon" — do **not** wire an upload; there is no endpoint). Selected tools also render as removable chips above the input, replacing today's `.search-indicators` strip.
4. Right cluster: mic → send. **Send morphs into stop** with a cross-fade, not a swap — same DOM node, `--dur-fast`. Send is disabled (not hidden) when empty, with `cursor: not-allowed`.
5. Recording and transcribing states keep their current logic; restyle the bar to sit *inside* the composer pill rather than replacing it, so the layout does not jump.
6. Honour the **Send with Enter** setting from §5.1: when off, `Enter` inserts a newline and `Ctrl/Cmd+Enter` sends. `Shift+Enter` always inserts a newline.
7. Add the disclaimer line under the composer, `--text-muted`, 12 px, centred: *"Mentor AI can make mistakes. Verify important information."*
8. Placeholder: `Message Mentor AI…`, and `Temporary chat — this won't be saved` when `currentSessionHash === 'temporary'`.
9. Drag-and-drop: accept the drop zone visually **only if** attachments are later supported — for now, `preventDefault` on drop and do nothing. Do not show an affordance you cannot honour.

**Contract:** `onSend`, `onStop`, `onStartRecording`, `onCancelRecording`, `onStopAndTranscribe`, `onToggleWebSearch`, `onToggleDeepSearch` keep identical signatures. The `web_search` / `deep_search` request flags are unchanged.

**Acceptance**
- Typing 20 lines grows the pill to `200px` then scrolls internally; deleting back to one line returns it to `52px` exactly.
- The `+` menu is keyboard navigable and closes on `Esc` with focus returned to the trigger.
- Toggling a tool shows a removable chip; removing the chip clears the flag.
- With *Send with Enter* off, `Enter` newlines and `Ctrl+Enter` sends.
- Send↔Stop transition has no layout shift (measure: `getBoundingClientRect().width` is stable across the swap).
- Voice recording still transcribes and inserts text.

**Test:** `src/__tests__/composer.test.tsx` — `test_autosize_grows_and_shrinks`, `test_enter_sends_when_enabled`, `test_ctrl_enter_sends_when_disabled`, `test_shift_enter_newlines`, `test_tool_chip_toggles_flag`, `test_send_disabled_when_empty`, `test_menu_escape_restores_focus`.

---

## ☐ F9 — Unified Settings dialog

> **This is the phase the request is really about.** Implement §5 exactly. Nothing is dropped; everything is relocated.

**Do**
1. Build the shared UI primitives first, in `src/components/ui/` — every later section depends on them:
   `Modal.tsx` (portal, scrim, focus trap, `Esc`, scroll lock, restores focus to the opener), `Dialog.tsx`, `ConfirmDialog.tsx`, `Switch.tsx` (replaces the raw `.switch/.slider` markup), `Select.tsx`, `SegmentedControl.tsx`, `Button.tsx` (`primary|secondary|ghost|danger` × `sm|md`), `Menu.tsx`, `Tooltip.tsx`, `Skeleton.tsx`, `Field.tsx` (label + description + control + error).
2. Create `src/context/SettingsContext.tsx` — one place for all client-side preferences, each backed by `localStorage`, each with a typed default:
   `theme` · `accent` · `density` · `sendOnEnter` · `showThoughtsByDefault` · `autoSpeak` · `selectedVoice` · `autoSpeakProactiveOnly` · `sidebarCollapsed` · `passcodeEnabled`.
   Server-backed values (memories, meta prompt, routines, goals, push subscription) are **not** duplicated here — sections fetch them as they do today.
3. Create `src/components/settings/SettingsDialog.tsx`: `<Modal size="lg">`, `680×560`, left nav rail `200px`, right scrollable pane. On `< 640px` it becomes a full-screen sheet with a back arrow, exactly like ChatGPT mobile.
4. Create `SettingsNav.tsx` with the seven items from §5, in this order and with these labels:
   **General · Notifications · Personalization · Speech · Routines · Insights · Security**
5. Create one file per section under `src/components/settings/sections/` and migrate the controls per the §5 tables:
   - `GeneralSection.tsx` — theme segmented control, accent swatches, density, send-with-Enter, show-thoughts, Archive all chats, Delete all chats (typed confirm).
   - `NotificationsSection.tsx` — **move the entire push block out of `App.tsx`** (~L1371-L1400), including the permission chip, Re-sync, and the iOS hint, now as `<Field>` + `<Switch>` + a callout component. Also embed the read-only scheduled-check-ins list from `Calendar.tsx`.
   - `PersonalizationSection.tsx` — custom instructions textarea + Save, the three memory lists with inline edit/delete, interaction count, "Focus Profile Setup" (opens `LifeAuditWizard`), "Re-run analysis" (`POST /api/profile/cognitive/seed`) with a spinner.
   - `SpeechSection.tsx` — voice `<Select>`, preview button, auto-speak switch, proactive-only switch.
   - `RoutinesSection.tsx` — render the **existing** `<RoutineSettings/>` unchanged inside the pane; only remove its own close button and outer chrome.
   - `InsightsSection.tsx` — the Cognitive Mirror (`today | growth | reflections` sub-tabs) plus goals CRUD, lifted out of `App.tsx`'s `renderCognitiveMirror()`.
   - `SecuritySection.tsx` — app-lock switch, change-passcode flow, Lock now, Log out of this device.
6. **Delete** `.settings-page`, `settingsTab`, `isMemoryPanelOpen`, the settings JSX block (`App.tsx` L1320-L1430), and the standalone Calendar overlay. Replace with `settingsOpen: boolean` + `settingsSection: SettingsSectionId`.
7. Entry points, all opening the same dialog: sidebar account menu → Settings; header `⋯` → Settings; `Ctrl/Cmd+,`. `openSettings('speech')` must deep-link to a section.
8. Extract the memory-list rendering out of `App.tsx`'s `renderMemorySection` into `src/components/settings/MemoryList.tsx` with the same edit/delete behaviour and API calls.
9. `LifeAuditWizard` stays a separate full-screen wizard (it is onboarding, not settings) but is now *launched from* Personalization as well as first-run.

**Contract:** every API call keeps its exact method, route and body. No setting is removed. `localStorage` keys `mentor_auto_speak` and `mentor_voice` keep their names and value formats.

**Acceptance**
- Every row in the §5 tables exists in the dialog and works. Walk the table and tick each one.
- `App.tsx` no longer contains the strings `settings-page`, `settingsTab`, `isMemoryPanelOpen`, or `renderMemorySection`.
- `App.tsx` is **under 900 lines** (from 1 569).
- `Esc` closes the dialog; focus returns to the element that opened it; `Tab` never escapes the modal.
- Background page does not scroll while the dialog is open.
- Changing the voice, then reloading, keeps the choice (proves `localStorage` keys were preserved).
- Toggling push still triggers the real permission prompt and `POST /api/tasks/push-subscription`.
- On a 390 px viewport the dialog is a full-screen sheet with a working back arrow.

**Test:** `src/__tests__/settings.test.tsx`
- `test_all_seven_sections_render`
- `test_deep_link_opens_requested_section`
- `test_escape_closes_and_restores_focus`
- `test_focus_trap_cycles_within_modal`
- `test_theme_toggle_updates_document_attribute`
- `test_voice_selection_persists_to_localstorage`
- `test_meta_prompt_save_calls_profile_meta_endpoint` (mock fetch, assert `PUT /api/profile/meta`)
- `test_delete_all_chats_requires_typed_confirmation`
- `test_routines_section_renders_existing_component`

---

## ☑ F10 — Motion, scroll anchoring, skeletons, empty states

**Do**
1. **Scroll anchoring (V7).** Create `useAutoScroll(containerRef, deps)`:
   - `overflow-anchor: auto` on `.messages-container`, `overflow-anchor: none` on the sticky composer.
   - Track "pinned to bottom" as `scrollHeight - scrollTop - clientHeight < 64`. While pinned, follow the stream with direct `scrollTop` assignment (**not** `scrollIntoView`, which fights the browser's own anchoring).
   - The moment the user scrolls up, unpin and stop following until they return or click the jump button.
   - Delete the competing `isNearBottomRef` / `scrollIntoView` logic in `App.tsx`.
2. Scroll-to-bottom button: ChatGPT style — circular, `32px`, centred above the composer, fades+slides in, `aria-label="Scroll to bottom"`.
3. **Skeletons:** session-list skeleton (5 shimmer rows) while `/api/sessions` is in flight; message skeleton (3 lines) while `/api/sessions/{hash}/history` loads on switch. Never render a blank pane.
4. **Welcome screen** (`WelcomeScreen.tsx`): centred logo mark, `What's on your mind, Hari?`, and 4 suggestion chips that fill the composer on click (do not auto-send). Chips are static, client-side strings — **no** backend suggestion call.
5. **Motion vocabulary**, applied consistently: messages `fadeInUp 200ms var(--ease-out)`; modals `scale(.96)→1 + fade 200ms`; menus `120ms`; sidebar width `200ms`; hover `120ms`. Nothing longer than `250ms`.
6. `@media (prefers-reduced-motion: reduce)` → set `--dur-fast/--dur-base` to `1ms` and disable the typewriter (render the full chunk immediately in `StreamingMessage`). This is an accessibility requirement, not a nicety.
7. The blinking stream cursor becomes a `▍` pseudo-element on the last text node, `opacity` keyframed — never a layout-shifting extra element.
8. Toasts: bottom-centre (ChatGPT position), slide-up, auto-dismiss 4 s, stack max 3, pause on hover.

**Contract:** no behavioural change to sending, streaming or persistence.

**Acceptance**
- During a long stream the viewport stays glued to the bottom with **zero** visible jitter.
- Scrolling up mid-stream keeps the position frozen; new tokens do not yank the view.
- The jump button appears only when unpinned and scrolls smoothly to the bottom.
- Switching sessions shows a skeleton, never a blank pane or a flash of the previous session's messages.
- With `prefers-reduced-motion` forced on in DevTools, no animation plays and text appears instantly.
- Empty chat shows the welcome screen; clicking a chip fills the composer without sending.

**Test:** `src/__tests__/scroll.test.tsx` — `test_stays_pinned_when_at_bottom`, `test_unpins_on_user_scroll_up`, `test_jump_button_visibility`, `test_reduced_motion_disables_typewriter`; `src/__tests__/welcome.test.tsx` — `test_chip_fills_composer_without_sending`.

---

## ☑ F11 — Keyboard shortcuts, command palette, a11y

**Do**
1. `src/hooks/useHotkeys.ts` — a single global listener that **ignores events originating in an input/textarea/contenteditable** unless the combo includes a modifier.
2. Shortcuts (ChatGPT parity):

   | Combo | Action |
   |---|---|
   | `Ctrl/Cmd + K` | command palette |
   | `Ctrl/Cmd + Shift + O` | new chat |
   | `Ctrl/Cmd + Shift + S` | toggle sidebar |
   | `Ctrl/Cmd + ,` | open Settings |
   | `Ctrl/Cmd + /` | shortcuts cheat-sheet modal |
   | `Esc` | close top-most overlay / stop generating |
   | `Shift + Esc` | focus composer |
   | `↑` in an empty composer | edit last user message |

3. `CommandPalette.tsx` — `<Modal>` + fuzzy filter over: every session title, "New chat", "Temporary chat", each settings section, each enabled routine. `↑↓` navigate, `Enter` runs, `Esc` closes. Client-side only.
4. `ShortcutsDialog.tsx` — a two-column cheat sheet, opened by `Ctrl+/` and from the account menu.
5. Accessibility sweep:
   - `:focus-visible` ring (`outline: 2px solid var(--accent); outline-offset: 2px`) on every interactive element; **never** `outline: none` without a replacement.
   - `aria-label` on all 40+ icon-only buttons.
   - `aria-live="polite"` on the streaming region; `aria-busy` while streaming.
   - `useFocusTrap` used by `Modal`; on close, focus returns to the opener.
   - Landmarks: `<nav>` sidebar, `<main>` chat, `<header>`.
   - A "Skip to composer" link, visually hidden until focused.
   - Every `<Switch>` is a real `<input type="checkbox" role="switch">` with a bound `<label>` — keyboard operable.

**Acceptance**
- Every shortcut in the table works, and none fires while typing in the composer (except the modifier ones).
- The whole app is operable with the keyboard alone: new chat → type → send → open settings → change a setting → close → switch session.
- Chromium Lighthouse **Accessibility ≥ 95**.
- No element traps focus except an open modal, and each modal returns focus on close.
- Screen-reader smoke test: streaming text is announced once, not per token.

**Test:** `src/__tests__/hotkeys.test.tsx` — one test per row of the table plus `test_ignores_plain_keys_while_typing`; `src/__tests__/a11y.test.tsx` — `test_all_icon_buttons_have_labels` (walk rendered `<button>` elements with no text content and assert `aria-label`), `test_modal_traps_and_restores_focus`.

---

## ☑ F12 — Responsive / mobile / PWA polish

**Do**
1. Verify and fix at 320 / 390 / 430 / 768 / 1024 / 1440 / 2560 px. **No horizontal scroll at any width.**
2. iOS keyboard handling — the current app will have the composer covered by the keyboard. Use `100dvh` (not `100vh`) for the shell, `env(safe-area-inset-bottom)` padding on the composer, and a `visualViewport` resize listener that offsets the sticky composer. Set `<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">`.
3. Touch targets ≥ `44×44px`. The message action row is **always visible** on `(hover: none)` devices, not hover-gated.
4. Mobile header: hamburger · title · `⋯`. The sidebar is a drawer with a scrim, swipe-to-close, and `overscroll-behavior: contain`.
5. Prevent the iOS zoom-on-focus bug: composer `font-size: 16px` minimum.
6. PWA: update [frontend/public/manifest.json](../frontend/public/manifest.json) with `theme_color` per theme, `background_color`, `display: standalone`, and maskable icons. Add an `<meta name="theme-color">` pair with `media="(prefers-color-scheme: ...)"` so the status bar matches the theme.
7. Long-press on a message (500 ms) opens the action sheet on touch devices.
8. Do **not** change [frontend/public/sw.js](../frontend/public/sw.js) push logic.

**Acceptance**
- On a real iPhone (or device emulation with a soft keyboard), focusing the composer keeps it above the keyboard and the last message visible.
- No horizontal scroll at any of the seven widths, in both themes.
- Installed as a PWA, the status bar colour matches the active theme.
- All action buttons are tappable without zooming; nothing is hover-only on touch.

**Test:** `src/__tests__/responsive.test.tsx` — `test_mobile_shows_drawer_not_rail` and `test_touch_shows_actions_without_hover` using the stubbed `matchMedia`. Device-specific behaviour is manual — record results in `docs/ui-baseline/device-checklist.md`.

---

## ☑ F13 — Dead-CSS sweep, final acceptance, docs

**Do**
1. Remove every rule marked `/* @deprecated */` in F2 after re-confirming the class name appears nowhere in `src/**/*.tsx`.
2. Delete [frontend/src/utils/markdown.tsx](../frontend/src/utils/markdown.tsx) (the F7 shim) and update the remaining imports.
3. Delete any component fully superseded (`ChatInput.tsx` if `Composer.tsx` replaced it rather than renamed it) and any orphaned handler left in `App.tsx`.
4. Re-capture all 8 screenshots into `docs/ui-final/` for both themes (16 total).
5. Update `docs/ui-baseline/css-metrics.json` with the after-values and add a short summary table to [frontend/README.md](../frontend/README.md): the token system, the `styles/` layout, where settings live, and the rule that **colours only come from `tokens.css`**.
6. Full manual acceptance walkthrough — every item must pass:
   - new chat → send → stream → stop mid-stream → regenerate → copy → 👍
   - switch session mid-stream → return → message is complete
   - rename via header menu **and** via sidebar row menu
   - delete with confirmation
   - temporary chat: send, reload, confirm it is gone
   - open Settings, visit all 7 sections, change one control in each, reload, confirm each persisted
   - toggle Light → Dark → System; reload in each; **no flash of the wrong theme**
   - approve a task proposal and an action bridge; reload; the status persists
   - trigger a routine from the sidebar
   - complete the Life Audit wizard
   - enable push; receive a notification
   - record voice → transcribe → send
   - web search on, deep research on → approve a research plan
   - full keyboard-only run
   - 390 px mobile run of everything above

**Acceptance**
- `npm run lint && npm run typecheck && npm test && npm run build` all green.
- `index.css` + partials **< 3 500 lines** total (from 4 629 + 158 + 81 = 4 868 — a ≥ 28 % cut with more features).
- `App.tsx` **< 400 lines** (from 1 569).
- `grep -rn "style={{" frontend/src --include=*.tsx` ≤ 8; hex literals in `.tsx` = 0.
- No `setInterval`-driven rendering anywhere.
- Lighthouse: Performance ≥ 90, Accessibility ≥ 95, Best Practices ≥ 95.
- Every §5 control is present and functional.
- §0 tracker shows 14/14 and `[████████████████████] 100%`.

---

## 6. Test Summary

| File | Phase | ~Tests | Covers |
|---|---|---|---|
| `App.smoke.test.tsx` | F0 | 2 | renders past the gate |
| `streaming.test.tsx` | F4 | 5 | isolated re-render, rAF lifecycle, session switching |
| `theme.test.tsx` | F1 | 4 | system/light/dark, persistence, `matchMedia` |
| `styles.test.ts` | F2 | 2 | import manifest integrity |
| `no-inline-styles.test.ts` | F3 | 2 | **permanent guardrail** — no hex, ≤ 8 inline styles |
| `shell.test.tsx` | F5 | 4 | collapse persistence, drawer, content column |
| `sidebar.test.tsx` | F6 | 6 | date grouping, row menu, confirm-delete, filter |
| `message.test.tsx` | F7 | 7 | GFM, **HTML escaping (security)**, copy, hover actions |
| `composer.test.tsx` | F8 | 7 | autosize, Enter modes, tool chips, send/stop |
| `settings.test.tsx` | F9 | 9 | all 7 sections, deep link, focus trap, persistence |
| `scroll.test.tsx` | F10 | 4 | pin/unpin, jump button, reduced motion |
| `welcome.test.tsx` | F10 | 2 | chips fill composer |
| `hotkeys.test.tsx` | F11 | 9 | every shortcut + typing-safety |
| `a11y.test.tsx` | F11 | 4 | icon labels, focus trap/restore |
| `responsive.test.tsx` | F12 | 3 | drawer vs rail, touch actions |

**Run:** `cd frontend && npm test`.

---

## 7. Decisions (confirmed — do not re-ask)

| # | Question | **Decision** |
|---|---|---|
| **D1** | Backend changes allowed? | **No.** Frontend-only. Any setting without existing persistence uses `localStorage`. If a phase appears to need a backend change, stop and report. |
| **D2** | Add a UI library / Tailwind? | **No.** Hand-rolled CSS + tokens + the existing inline SVGs. Only the 4 packages in §3 may be added. |
| **D3** | Keep every existing feature? | **Yes.** Routines, life audit, cognitive mirror, goals, directives, briefings, task proposals, action bridges all survive — relocated, never deleted. §5 is the exhaustive map. |
| **D4** | Light theme? | **Yes**, plus `System`, defaulting to `System`. Dark stays the current palette so nothing regresses. |
| **D5** | Where do Web Search / Deep Research live? | **Composer `+` menu**, not Settings. They are per-message tools, exactly as in ChatGPT. |
| **D6** | Where does Cognitive Mirror go? | A **7th settings section, `Insights`**. ChatGPT has no analogue; keep the feature, adopt the styling. |
| **D7** | Model picker in the header? | **No.** The backend chooses models via its own fallback chain and exposes no model-list endpoint. Do not invent a picker for a control that does not exist. |
| **D8** | Rewrite `App.tsx` in one go? | **No.** It shrinks progressively: F4 removes streaming state, F5 removes layout, F9 removes ~450 lines of settings JSX. Target < 400 lines by F13. |
| **D9** | Component library folder? | **Yes** — `src/components/ui/`, built in F9 because that is the first phase that needs all of it. F5–F8 may use plain elements and adopt the primitives in F9. |
| **D10** | Passcode gate? | **Keep**, move its configuration into `Security`. It is a **local convenience lock**, never described as authentication. Default stays `0808`. |
| **D11** | Virtualise long message lists? | **Not yet.** Use `content-visibility: auto` (F4). Revisit only if a thread exceeds 500 messages. |
| **D12** | Streaming speed constant? | **`CHARS_PER_MS = 0.09`** (≈ 90 chars/s), time-based via `requestAnimationFrame` so it is identical at 60 Hz and 144 Hz. |
| **D13** | Delete the old CSS as we go? | **No.** Mark `@deprecated` in F2, delete in F13, after the full walkthrough passes. |
| **D14** | Attachments / file upload? | **No.** Show the menu item **disabled** with "Coming soon". Never build an affordance with no endpoint behind it. |

---

## 8. Sequencing note for the executing agent

**Fast track — ship the feel first:**
1. **F0** — harness + baseline screenshots.
2. **F4** — kill the 15 ms full-tree re-render. This alone is most of "smooth like ChatGPT".

**Then the visual line:** F1 → F2 → F3 are strictly sequential (tokens, then split, then de-inline). After F3:

- **F5** unlocks F6, F7, F8, F9 — do F5 before any of them.
- **F6**, **F7**, **F8** are mutually independent; any order.
- **F9** needs F5 (it needs the shell) and builds `ui/` for everyone.
- **F10** needs F7 + F8. **F11** needs F9's `Modal`. **F12** needs F10.
- **F13** is last.

```mermaid
flowchart LR
    F0 --> F4
    F0 --> F1 --> F2 --> F3 --> F5
    F5 --> F6
    F5 --> F7
    F5 --> F8
    F5 --> F9
    F7 --> F10
    F8 --> F10
    F9 --> F11
    F10 --> F12
    F4 --> F13
    F6 --> F13
    F11 --> F13
    F12 --> F13
```

**Per-phase commit discipline:** one branch, one commit per phase, message `feat(ui): F<n> — <phase name>`. Never squash two phases into one commit — the rollback path in each phase depends on it.
