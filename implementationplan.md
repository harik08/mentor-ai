# Mentor AI — Audit & Implementation Plan v2.1

**Status:** Plan only. No source files have been modified.
**Author:** Audit pass over `app/` (Python/FastAPI) + `frontend/` (React 19 / TS / Vite).
**Audience:** A worker model (Gemini 3 Flash class) executing tasks one at a tiame.
**Supersedes:** [implementationplan.md](implementationplan.md) (v1, already executed).

**Deployment target (decided; drives Workstreams B, J and M):**

| | |
|---|---|
| **Primary client** | iPhone 15, iOS 17/18+, Safari, installed to the Home Screen as a PWA |
| **Server** | Single Linux VPS running **Apache 2.4** as the public front door |
| **Topology** | Apache serves `frontend/dist` as static files and reverse-proxies `/api` → `uvicorn` on `127.0.0.1:8000` |
| **Speech** | **Device speech synthesis (Web Speech API)** on the phone. `edge-tts` demoted to an opt-in server fallback. No Kokoro, no Piper, no local TTS model on the VPS. |
| **TLS** | Mandatory. Let's Encrypt via certbot on a real domain — the microphone, Web Push, and PWA install all require a publicly trusted secure context. |

**What changed from v2.0:** Workstream B was rewritten around `window.speechSynthesis` instead of a server-side neural TTS engine (the Kokoro/Piper/`download_kokoro.py` tasks are withdrawn); Task J-1 now points at the production HTTPS setup; and a new **Workstream M** covers the Apache vhost, systemd unit, TLS, iOS PWA requirements, and VPS data durability.

---

## 0. How the worker model must use this document

Read this section before touching any file.

1. **Execute workstreams in the listed order (A → M), with one exception: do Workstream M (deployment) immediately after A and B.** Nothing in Workstreams A, B, or J can be verified on the iPhone until the app is served over real HTTPS. Within a workstream, execute tasks in numeric order. Each task is self-contained.
2. **Every task has an `ANCHOR`** — an exact literal string that currently exists in the file. Locate it with a grep/search first. Do **not** trust the line numbers in this document; they are informational and may drift as you edit.
3. **Never bulk-rewrite a file.** Apply the smallest edit that satisfies the acceptance criteria.
4. **After each workstream**, run the verification commands in §1.3 and confirm the guardrails in §13 still pass.
5. **Do not create new markdown/docs files.** Do not add comments that restate what the code does.
6. If a task says `NEW FILE`, create exactly that path with exactly that content.
7. **Hard constraints that existing tests enforce** (breaking these fails CI — see §13):
   - Zero hex colour literals (`#rrggbb`) in any `.tsx` file.
   - Total count of `style={{` across all `.tsx` files must stay **≤ 8** (currently 3).
   - No `onMouseOver={... style. ...}` / `onMouseOut={... style. ...}` handlers.
   - `frontend/src/styles/modal.css` must keep containing the literal strings `.modal-backdrop-scrim`, `position: fixed`, `z-index: var(--z-modal)`, `.modal-container`, `.modal--sm`, `.modal--md`, `.modal--lg`, `.modal--full`, plus the 12 audit-wizard classes listed in [css-contract.test.ts](frontend/src/__tests__/css-contract.test.ts).

### 0.1 Terminology

| Term | Meaning |
|---|---|
| **Accountability day** | The logical day used by the tracker. Runs from `02:00` to `02:00` next day. Decided **only** by `tracker.accountability_day()`. |
| **Main chat** | Session hash `main_chat_{user_id}`. All proactive/scheduler messages go here. |
| **Static prefix / volatile suffix** | The two halves of the system prompt, split by the literal `=== VOLATILE CONTEXT`. Used for provider prefix caching. |

---

## 1. Environment, run & verify

### 1.1 Backend

```powershell
cd c:\Users\SG345VM\Downloads\mentor-ai-main
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

> **Important:** the backend must be started from the repo root. `app/accountability/store.py` hard-codes `DB_PATH = "app/db/memories.db"` (a *relative* path) and `MemoryManager.__init__` defaults to the same relative path. Starting uvicorn from any other CWD silently creates a second, empty database. This is addressed in **Task K-1**.

### 1.2 Frontend

```powershell
cd c:\Users\SG345VM\Downloads\mentor-ai-main\frontend
npm install
npm run dev
```

### 1.3 Verification commands (run after every workstream)

```powershell
# Backend
cd c:\Users\SG345VM\Downloads\mentor-ai-main
python -m pytest -q

# Frontend
cd frontend
npm run typecheck
npm run lint
npm run test
```

All three frontend commands must exit `0`. Backend `pytest` must not gain **new** failures.

### 1.4 Production (VPS + Apache) — see Workstream M for the full setup

```bash
# On the VPS, after Workstream M is in place
cd /opt/mentor-ai
bash scripts/deploy.sh                 # build frontend -> /var/www/mentor, restart the API
sudo systemctl status mentor-api
journalctl -u mentor-api -f            # backend logs
sudo tail -f /var/log/apache2/mentor-error.log
```

Anything speech-, microphone-, notification-, or PWA-related **must be verified on the iPhone against the HTTPS domain**, not on the Windows dev box. Desktop Chrome will happily do things iOS Safari refuses.

---

## 2. Audit summary — every reported problem mapped to a root cause

| # | Reported symptom | Root cause (verified) | Location | Workstream |
|---|---|---|---|---|
| 1 | "3 notifications come up for one event" | `add_push_subscription` does a bare `INSERT` — one new row per subscribe call, all with the same endpoint | [app/services/task_service.py](app/services/task_service.py#L95-L105) | **A** |
| 2 | Notifications don't collapse | `sw.js` ignores the `tag` field the backend already sends | [frontend/public/sw.js](frontend/public/sw.js#L5-L14) | **A** |
| 3 | Overlapping / duplicated notification logic | `daily_briefing_service.py` contains a verbatim copy of `proactive_intervention_scheduler.py` (same 4 interventions, same `send_push_notification`, same loop) | [app/services/daily_briefing_service.py](app/services/daily_briefing_service.py#L100-L210) | **A** |
| 4 | 5 schedulers push independently | Only `accountability_scheduler` honours quiet hours + `ACC_MAX_PROACTIVE_PER_DAY`. `task_scheduler`, `routine_scheduler`, `proactive_intervention_scheduler`, `checkin_scheduler` do not | `app/scheduler/*.py` | **A** |
| 5 | Auto-speak does nothing | Default voice is `en-US-Standard-C` — a **Google Cloud TTS** id. `edge_tts.Communicate` rejects it → `/api/audio/tts` returns 500 → frontend swallows it silently. Resolved by moving synthesis onto the device; the fallback voice id is also fixed | [SettingsContext.tsx](frontend/src/context/SettingsContext.tsx#L41), [App.tsx](frontend/src/App.tsx#L191-L197) | **B** |
| 6 | Audio never starts on page load | No user gesture has happened, so iOS drops `speechSynthesis.speak()` and Chrome rejects `new Audio().play()`. `AudioQueuePlayer` only `console.error`s the rejection | [audioPlayer.ts](frontend/src/utils/audioPlayer.ts#L41-L45) | **B** |
| 7 | "Edge TTS is very robotic" | Only `edge-tts` is wired, and it is also a network round trip per sentence from an Indian VPS. Replaced by the iPhone's own neural voices via the Web Speech API | [requirements.txt](requirements.txt), [app/main.py](app/main.py#L985) | **B** |
| 8 | `autoSpeakProactiveOnly` toggle does nothing | The setting is written to localStorage and never read by any consumer | [SpeechSection.tsx](frontend/src/components/settings/sections/SpeechSection.tsx#L110-L120) | **B** |
| 9 | "Responses are very bad" | `BASE_PROMPT` is 4 lines with no output contract; `MODE_INSTRUCTIONS` cap almost every reply at "1–2 sentences"; `temperature=0.9`/`top_p=0.95`; `HISTORY_TOKEN_BUDGET=2500` | [dynamic_prompt.py](app/prompts/dynamic_prompt.py#L16-L40), [settings.py](app/config/settings.py#L35-L37) | **C** |
| 10 | "The internal model that used to work is broken" | `CognitiveAnalyzer` asks for JSON in free-text mode (no `response_format`). On any parse failure it silently returns `casual_chat` + `standard`, which then instructs the model to answer in 1–3 sentences | [cognitive_analyzer.py](app/services/cognitive_analyzer.py#L129-L165) | **C** |
| 11 | Thinking indicator is fake | `yield "[THOUGHT] Analyzing context...\n"` is hard-coded | [app/main.py](app/main.py#L493) | **C** |
| 12 | Can't add task/habit; "something went wrong" | `handleCreateCommitment` throws `new Error()` with no message and shows a generic toast; the real HTTP status/body is discarded | [Calendar.tsx](frontend/src/components/Calendar.tsx#L286-L296) | **D** |
| 13 | A "Single Task" behaves like a daily habit | Frontend never sends `schedule_json`; backend defaults to `'{"freq":"daily"}'` for **both** kinds | [Calendar.tsx](frontend/src/components/Calendar.tsx#L263-L272), [tracker_router.py](app/routers/tracker_router.py#L36) | **D** |
| 14 | Added item doesn't appear | `POST /commitments` calls `tracker.materialize_day(req.user_id)` with **no day**, so it materializes the accountability day, not `req.start_date` | [tracker_router.py](app/routers/tracker_router.py#L184) | **D** |
| 15 | No calendar/month view | Only a hard-coded 7-day strip exists | [Calendar.tsx](frontend/src/components/Calendar.tsx#L93-L117) | **D** |
| 16 | No close button on the Daily Task hub | `Modal` renders only `children`; `SettingsDialog` draws its own ✕, `CalendarView` does not | [Modal.tsx](frontend/src/components/ui/Modal.tsx#L86-L108) | **D** |
| 17 | Times are not IST | `tz.now_ist()` returns `datetime.now()` (system local). `IST_OFFSET` is defined but **never used**. `accountability_day()` also uses `datetime.now()` | [tz.py](app/utils/tz.py#L10-L23), [tracker.py](app/accountability/tracker.py#L29) | **I** |
| 18 | Temporary mode won't turn off | `onToggleTemporary={handleNewTemporarySession}` — one-way; clicking again just makes another temp chat | [App.tsx](frontend/src/App.tsx#L1063) | **E** |
| 19 | Unwanted "Temporary Mode" badge | `<span className="temporary-badge">` in the header | [ChatHeader.tsx](frontend/src/components/layout/ChatHeader.tsx#L171-L175) | **E** |
| 20 | Unwanted title dropdown | `chat-header-title-dropdown` menu | [ChatHeader.tsx](frontend/src/components/layout/ChatHeader.tsx#L113-L165) | **E** |
| 21 | Theme is grey, not black | `--bg-app: #212121` (ChatGPT grey) | [tokens.css](frontend/src/styles/tokens.css#L182) | **F** |
| 22 | Unwanted disclaimer | `composer-disclaimer` div | [Composer.tsx](frontend/src/components/chat/Composer.tsx#L357-L360) | **F** |
| 23 | Mic permission re-prompts every launch | App is served over plain `http://` on a LAN host (`API_BASE` falls back to `''` for non-localhost) — browsers never persist a `getUserMedia` grant on an insecure origin, and iOS Safari re-prompts every time. Fixed by the HTTPS vhost in **M**, plus reusing one `MediaStream` instead of stopping its tracks after every recording | [config.ts](frontend/src/config.ts), [App.tsx](frontend/src/App.tsx#L755-L774) | **J** + **M** |
| 24 | "I ignored it for 5 days and it never chased me" | Anti-ghosting reads `sessions[0].last_message_at`, which is bumped by the AI's **own** proactive messages → the inactivity clock resets itself and never fires again | [proactive_intervention_scheduler.py](app/scheduler/proactive_intervention_scheduler.py#L79-L98) | **H** |
| 25 | Raw `[TAG]` text visible in chat | Schedulers write role `"assistant"` (not `"ai"`) and emit tags (`[DAILY MENTOR BRIEFING]`, `[OVERDUE_INSTANCE]`) that `MessageItem`'s badge map does not know | [MessageItem.tsx](frontend/src/components/chat/MessageItem.tsx#L50-L65), [accountability_scheduler.py](app/scheduler/accountability_scheduler.py#L154) | **H** |
| 26 | Settings UI looks bad | `Modal` gives no padding/height contract for `size="lg"`; `settings-dialog-layout` has no explicit height; no section descriptions; nav rail unstyled on mobile | [settings.css](frontend/src/styles/settings.css#L4-L130) | **G** |
| 27 | *(deployment)* No notifications on the iPhone at all | iOS 16.4+ only delivers Web Push to a web app **installed to the Home Screen**, and `manifest.json` ships only an SVG icon, which iOS ignores. No `apple-touch-icon`, no PNG icons, no install hint in the UI | [manifest.json](frontend/public/manifest.json), [index.html](frontend/index.html) | **M** |
| 28 | *(deployment)* Streaming replies would arrive all at once behind Apache | `mod_deflate` buffers `text/event-stream`, and the default `Timeout` (60 s) is shorter than a long LLM turn | new vhost | **M** |
| 29 | *(deployment)* Duplicate proactive messages if Apache is fronted by >1 uvicorn worker | `app/main.py` starts **seven** in-process schedulers in its startup hook; each extra worker runs its own copy, and the push dedupe cache from Task A-3 is per-process | [app/main.py](app/main.py#L48-L74) | **M** |

---

# WORKSTREAM A — Notifications (fix the triple-fire)

**Goal:** exactly one notification per logical event, per device.

### Task A-1 — Deduplicate push subscriptions at the storage layer

**File:** [app/memory/memory_manager.py](app/memory/memory_manager.py)
**ANCHOR:** `CREATE TABLE IF NOT EXISTS push_subscriptions (`

Add an `endpoint` column and a unique index. Immediately after the `CREATE TABLE IF NOT EXISTS push_subscriptions (...)` statement block, append:

```python
            # Migration: add endpoint column + unique index for push dedupe
            try:
                cols = [r[1] for r in conn.execute("PRAGMA table_info(push_subscriptions)").fetchall()]
                if "endpoint" not in cols:
                    conn.execute("ALTER TABLE push_subscriptions ADD COLUMN endpoint TEXT")
                    conn.execute("""
                        UPDATE push_subscriptions
                        SET endpoint = json_extract(subscription_info, '$.endpoint')
                        WHERE endpoint IS NULL
                    """)
                # Collapse pre-existing duplicates before the unique index is created
                conn.execute("""
                    DELETE FROM push_subscriptions
                    WHERE id NOT IN (
                        SELECT MAX(id) FROM push_subscriptions
                        WHERE endpoint IS NOT NULL
                        GROUP BY user_id, endpoint
                    )
                    AND endpoint IS NOT NULL
                """)
                conn.execute("""
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_push_sub_user_endpoint
                    ON push_subscriptions(user_id, endpoint)
                """)
            except Exception as mig_err:
                logger.error(f"push_subscriptions migration failed: {mig_err}")
```

**Acceptance:** `SELECT user_id, endpoint, COUNT(*) FROM push_subscriptions GROUP BY 1,2 HAVING COUNT(*) > 1` returns zero rows.

---

### Task A-2 — Make `add_push_subscription` an upsert

**File:** [app/services/task_service.py](app/services/task_service.py)
**ANCHOR:** `INSERT INTO push_subscriptions (user_id, subscription_info, created_at)`

Replace the whole `add_push_subscription` method body with:

```python
    def add_push_subscription(self, user_id: int, subscription_info: dict):
        endpoint = (subscription_info or {}).get("endpoint")
        if not endpoint:
            logger.warning(f"Rejected push subscription without endpoint for user {user_id}")
            return
        try:
            sub_json = json.dumps(subscription_info)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute('''
                    INSERT INTO push_subscriptions (user_id, subscription_info, endpoint, created_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id, endpoint) DO UPDATE SET
                        subscription_info = excluded.subscription_info,
                        created_at = CURRENT_TIMESTAMP
                ''', (user_id, sub_json, endpoint))
                conn.commit()
        except Exception as e:
            logger.error(f"Error saving push subscription for user {user_id}: {e}")
```

Also add a pruning helper directly beneath `get_push_subscriptions`:

```python
    def remove_push_subscription(self, user_id: int, endpoint: str) -> None:
        """Deletes a subscription that the push service reported as gone (HTTP 404/410)."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "DELETE FROM push_subscriptions WHERE user_id = ? AND endpoint = ?",
                    (user_id, endpoint)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error removing push subscription for user {user_id}: {e}")
```

---

### Task A-3 — Single shared push dispatcher

There are currently **four** independent copies of `send_push_notification` / inline `webpush(...)` loops:
`accountability_scheduler.py:54`, `proactive_intervention_scheduler.py:121`, `daily_briefing_service.py:195`, `task_scheduler.py:58`, `routine_scheduler.py:81`.

**NEW FILE:** `app/services/notification_service.py`

```python
"""
app/services/notification_service.py — single dispatch point for all Web Push.
Every scheduler must route through send_push(); no module may call webpush() directly.
"""
import json
import asyncio
from typing import Optional
from datetime import datetime, time, timedelta

from pywebpush import webpush, WebPushException

from app.config.settings import settings
from app.services.task_service import TaskService
from app.utils.tz import now_ist
from app.utils.logger import get_logger

logger = get_logger(__name__)

# In-process suppression window: identical (user_id, tag) within this many seconds is dropped.
_DEDUPE_WINDOW_SECONDS = 900
_recent: dict[tuple[int, str], datetime] = {}


def is_quiet_hours(now: Optional[datetime] = None) -> bool:
    """True when `now` falls inside settings.ACC_QUIET_HOURS (default '22:30-07:00')."""
    if now is None:
        now = now_ist()
    quiet_str = getattr(settings, "ACC_QUIET_HOURS", "22:30-07:00")
    try:
        start_str, end_str = quiet_str.split("-")
        sh, sm = map(int, start_str.split(":"))
        eh, em = map(int, end_str.split(":"))
        start_t, end_t, curr_t = time(sh, sm), time(eh, em), now.time()
        if start_t > end_t:
            return curr_t >= start_t or curr_t <= end_t
        return start_t <= curr_t <= end_t
    except Exception:
        return False


def _is_duplicate(user_id: int, tag: str) -> bool:
    if not tag:
        return False
    key = (user_id, tag)
    last = _recent.get(key)
    now = now_ist()
    if last and (now - last) < timedelta(seconds=_DEDUPE_WINDOW_SECONDS):
        return True
    _recent[key] = now
    return False


async def send_push(
    user_id: int,
    title: str,
    body: str,
    tag: str = "mentor-generic",
    task_service: Optional[TaskService] = None,
    respect_quiet_hours: bool = True,
    url: str = "/",
) -> int:
    """
    Sends one collapsible push per registered device. Returns the number of devices reached.
    Dead subscriptions (404/410) are pruned automatically.
    """
    if respect_quiet_hours and is_quiet_hours():
        logger.info(f"Push suppressed (quiet hours) user={user_id} tag={tag}")
        return 0
    if _is_duplicate(user_id, tag):
        logger.info(f"Push suppressed (duplicate within window) user={user_id} tag={tag}")
        return 0

    svc = task_service or TaskService()
    subs = svc.get_push_subscriptions(user_id)
    if not subs:
        return 0

    payload = json.dumps({"title": title, "body": body, "tag": tag, "url": url})
    sent = 0

    def _blocking_send(sub: dict) -> Optional[str]:
        """Returns the endpoint string if the subscription is dead, else None."""
        try:
            webpush(
                subscription_info=sub,
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_SUBJECT},
            )
            return None
        except WebPushException as ex:
            code = getattr(getattr(ex, "response", None), "status_code", None)
            if code in (404, 410):
                return sub.get("endpoint")
            logger.debug(f"WebPush failed user={user_id} tag={tag}: {repr(ex)}")
            return None

    for sub in subs:
        dead_endpoint = await asyncio.to_thread(_blocking_send, sub)
        if dead_endpoint:
            svc.remove_push_subscription(user_id, dead_endpoint)
        else:
            sent += 1

    logger.info(f"Push dispatched user={user_id} tag={tag} devices={sent}")
    return sent
```

---

### Task A-4 — Route every scheduler through the new dispatcher

Apply these replacements. In each file, **delete** the local `send_push_notification` definition and the inline `webpush(...)` loop, then import and call `send_push`.

| File | ANCHOR to remove | Replacement call |
|---|---|---|
| [app/scheduler/accountability_scheduler.py](app/scheduler/accountability_scheduler.py) | `async def send_push_notification(user_id: int, task_service: TaskService, title: str, body: str, tag: str = ""):` and `def is_quiet_hours(now: Optional[datetime] = None) -> bool:` | `await send_push(user_id, title, body, tag=ev_type, task_service=task_service)` |
| [app/scheduler/proactive_intervention_scheduler.py](app/scheduler/proactive_intervention_scheduler.py) | `def send_push_notification(user_id: int, task_service: TaskService, title: str, body: str):` | `await send_push(user_id, title, msg, tag="daily_briefing" / "midday_check" / "anti_ghosting" / "emotional_followup", task_service=task_service)` |
| [app/scheduler/task_scheduler.py](app/scheduler/task_scheduler.py) | the `subs = task_service.get_push_subscriptions(user_id)` … `except WebPushException` block | `await send_push(user_id, "Mentor Check-in", ai_message, tag=f"task_{task_id}", task_service=task_service)` |
| [app/scheduler/routine_scheduler.py](app/scheduler/routine_scheduler.py) | the `subs = task_service.get_push_subscriptions(user_id)` … `except WebPushException` block | `await send_push(user_id, <existing title>, <existing body>, tag=f"routine_{routine['id']}", task_service=task_service)` |

Add to the top of each edited file:

```python
from app.services.notification_service import send_push, is_quiet_hours
```

Remove the now-unused `from pywebpush import webpush, WebPushException` import from each.

**Acceptance:** `grep -r "webpush(" app/` returns matches **only** in `app/services/notification_service.py`.

---

### Task A-5 — Delete the duplicated intervention engine

**File:** [app/services/daily_briefing_service.py](app/services/daily_briefing_service.py)

Lines ~100–215 are a verbatim duplicate of `proactive_intervention_scheduler.py` (`process_proactive_interventions`, `send_push_notification`, `run_proactive_intervention_scheduler`).

**Delete** everything in that file from the `# INTERVENTION 1: Daily Progress Briefing` block through the end of `run_proactive_intervention_scheduler`, plus the duplicated `send_push_notification`. Keep only `generate_daily_briefing` (which `main.py` and `proactive_intervention_scheduler.py` both import).

Remove the now-unused imports at the top of the file:
```python
from pywebpush import webpush, WebPushException
```

**Acceptance:**
- `grep -n "process_proactive_interventions" app/services/daily_briefing_service.py` → no matches.
- `python -c "from app.services.daily_briefing_service import generate_daily_briefing"` succeeds.
- `python -c "import app.main"` succeeds.

---

### Task A-6 — Make the service worker collapse notifications

**File:** [frontend/public/sw.js](frontend/public/sw.js)
**ANCHOR:** `let options = {`

Replace the whole `push` listener with:

```js
self.addEventListener('push', function (event) {
    if (!event.data) return;

    let data;
    try {
        data = event.data.json();
    } catch (e) {
        data = { title: 'Mentor AI', body: event.data.text() };
    }

    const title = data.title || 'Mentor Check-in';
    const tag = data.tag || 'mentor-generic';

    const options = {
        body: data.body,
        icon: '/favicon.svg',
        badge: '/favicon.svg',
        tag: tag,              // collapses duplicates with the same tag
        renotify: false,       // silent replace instead of a second alert
        data: { url: data.url || '/' }
    };

    event.waitUntil(
        self.registration.getNotifications({ tag: tag }).then(function (existing) {
            existing.forEach(function (n) { n.close(); });
            return self.registration.showNotification(title, options);
        })
    );
});
```

Also update `notificationclick` to honour `event.notification.data.url` instead of the hard-coded `'/'`:

**ANCHOR:** `return clients.openWindow('/');`
→ `return clients.openWindow(event.notification.data && event.notification.data.url || '/');`

**Acceptance:** three simultaneous pushes with the same `tag` produce exactly one visible notification.

---

### Task A-7 — Bump the service worker so browsers pick up the change

**File:** [frontend/src/main.tsx](frontend/src/main.tsx)

Find the `navigator.serviceWorker.register(...)` call. Change the registration URL to include a cache-busting version query and force an update check:

```ts
navigator.serviceWorker.register('/sw.js?v=2').then((reg) => {
  reg.update();
});
```

If no registration call exists in `main.tsx`, search `frontend/src/**` for `serviceWorker.register` and apply it there.

---

### Task A-8 — Stop re-subscribing on every mount

**File:** [frontend/src/components/settings/sections/NotificationsSection.tsx](frontend/src/components/settings/sections/NotificationsSection.tsx)

Ensure `subscribeUserToPush` is **only** called from the `handleTogglePush(true)` user action — never from a `useEffect`. Read the file; if any `useEffect` calls `subscribeUserToPush`, remove that call and leave only `getNotificationPermissionStatus()` for display.

Additionally, in [frontend/src/utils/push.ts](frontend/src/utils/push.ts), before calling `registration.pushManager.subscribe(...)`, reuse an existing subscription:

**ANCHOR:** `const subscription = await registration.pushManager.subscribe({`

```ts
        let subscription = await registration.pushManager.getSubscription();
        if (!subscription) {
            subscription = await registration.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: applicationServerKey
            });
        }
```

---

# WORKSTREAM B — Speech (device speech synthesis replaces Edge TTS)

**Decision — this supersedes the Kokoro/Piper recommendation in v2.** Speech is synthesised **on the device** with the Web Speech API (`window.speechSynthesis` + `SpeechSynthesisUtterance`). The server stops synthesising audio for normal use. `edge-tts` stays in the tree only as an **opt-in fallback** for a browser that exposes no usable voices.

**Why this is right for this deployment**

- The primary client is an **iPhone 15 (iOS 17/18+)**. Apple's Enhanced/Premium English voices are already on the phone and sound better than any free server engine. They cost nothing to run.
- The server is a **small VPS behind Apache**. Kokoro (~350 MB model + `onnxruntime`) or Piper would compete for the same RAM that `sentence-transformers` + Chroma already consume, and every spoken sentence would be an MP3 round trip through the reverse proxy.
- Latency drops to roughly zero — no network hop per sentence, no `StreamingResponse`, no audio bandwidth.
- No dependency on Microsoft's `edge-tts` endpoint from an Indian VPS (frequently slow, sometimes blocked), which is also the reason the current auto-speak path is fragile.

**Hard limits of device speech. Accept these; do not try to code around them.**

| Limit | Consequence | Handling |
|---|---|---|
| iOS needs a real user gesture before the first `speak()` | Auto-speak stays silent until the user taps once per page load | `primeOnce()` on the first `pointerdown`/`keydown` (Task B-3) |
| iOS stops speech when the tab is backgrounded or the screen locks | A proactive message that arrives while the app is closed cannot be spoken | That case is a **push notification** (Workstream A). Cancel the queue on `visibilitychange` |
| Service workers have no `speechSynthesis` | `sw.js` can never speak | Never attempt it |
| `getVoices()` returns `[]` on the first call | Voice list looks empty/broken | `voiceschanged` event + bounded polling (Task B-2) |
| Siri voices are not exposed to Safari | Best available are Apple's Premium/Enhanced voices, which must be downloaded once in iOS Settings | Settings copy tells the user exactly where (Task B-4) |
| Long utterances get truncated on iOS | Ends of paragraphs get cut off | Chunk to ≤ 200 chars on sentence/clause boundaries (Task B-2) |
| `onend` sometimes never fires on iOS | The queue stalls permanently | Duration-estimate watchdog (Task B-2) |
| The ringer/silent switch and media volume apply | "No sound" with no error | Hint in the Speech section |

> **Do not** add `kokoro-onnx`, `soundfile`, `numpy`, or `piper-tts` to `requirements.txt`. **Do not** create `scripts/download_kokoro.py`. Keep `edge-tts` in `requirements.txt` — Task B-6 keeps it alive as the fallback.

> **Keep exporting `filterTextForTTS` and `detectSentences` from `frontend/src/utils/audioPlayer.ts`** — [smoke.test.ts](frontend/src/__tests__/smoke.test.ts) imports them from that exact path.

---

### Task B-1 — Speech settings model (engine, device voice, rate, pitch)

**File:** [frontend/src/context/settingsContextValue.ts](frontend/src/context/settingsContextValue.ts)

Add to the `SettingsState` interface (next to `autoSpeak` / `selectedVoice`):

```ts
  speechEngine: 'device' | 'server';
  deviceVoiceURI: string;
  speechRate: number;
  speechPitch: number;
  setSpeechEngine: (val: 'device' | 'server') => void;
  setDeviceVoiceURI: (val: string) => void;
  setSpeechRate: (val: number) => void;
  setSpeechPitch: (val: number) => void;
```

**File:** [frontend/src/context/SettingsContext.tsx](frontend/src/context/SettingsContext.tsx)
**ANCHOR:** `return localStorage.getItem('mentor_selected_voice') || 'en-US-Standard-C';`

`en-US-Standard-C` is a **Google Cloud TTS** id. `edge_tts.Communicate` rejects it, `/api/audio/tts` returns 500, and the frontend discards the failure — that is the whole "auto-speak does nothing" bug. It is now only the *fallback* voice, but it still has to be valid:

```ts
    return localStorage.getItem('mentor_selected_voice') || 'en-US-AvaMultilingualNeural';
```

Add the four new state hooks immediately after it:

```ts
  const [speechEngine, setSpeechEngineState] = useState<'device' | 'server'>(() => {
    const stored = localStorage.getItem('mentor_speech_engine');
    return stored === 'server' ? 'server' : 'device';
  });

  const [deviceVoiceURI, setDeviceVoiceURIState] = useState<string>(() => {
    return localStorage.getItem('mentor_device_voice') || '';
  });

  const [speechRate, setSpeechRateState] = useState<number>(() => {
    const stored = Number(localStorage.getItem('mentor_speech_rate'));
    return Number.isFinite(stored) && stored >= 0.5 && stored <= 2 ? stored : 1;
  });

  const [speechPitch, setSpeechPitchState] = useState<number>(() => {
    const stored = Number(localStorage.getItem('mentor_speech_pitch'));
    return Number.isFinite(stored) && stored >= 0.5 && stored <= 1.5 ? stored : 1;
  });
```

Setters, next to `setSelectedVoice`:

```ts
  const setSpeechEngine = useCallback((val: 'device' | 'server') => {
    setSpeechEngineState(val);
    localStorage.setItem('mentor_speech_engine', val);
  }, []);

  const setDeviceVoiceURI = useCallback((val: string) => {
    setDeviceVoiceURIState(val);
    localStorage.setItem('mentor_device_voice', val);
  }, []);

  const setSpeechRate = useCallback((val: number) => {
    setSpeechRateState(val);
    localStorage.setItem('mentor_speech_rate', String(val));
  }, []);

  const setSpeechPitch = useCallback((val: number) => {
    setSpeechPitchState(val);
    localStorage.setItem('mentor_speech_pitch', String(val));
  }, []);
```

One-time migration for users carrying the broken value (place with the other effects):

```ts
  useEffect(() => {
    const legacy = localStorage.getItem('mentor_selected_voice');
    if (legacy && legacy.includes('-Standard-')) {
      localStorage.setItem('mentor_selected_voice', 'en-US-AvaMultilingualNeural');
      setSelectedVoiceState('en-US-AvaMultilingualNeural');
    }
  }, []);
```

Add all eight new keys to the `SettingsContext.Provider` `value={{ … }}` object.

**Acceptance:** `npm run typecheck` passes; `localStorage.mentor_speech_engine === 'device'` on a fresh profile.

---

### Task B-2 — NEW FILE `frontend/src/utils/speech.ts`

This is the whole engine. Create it exactly as written — every quirk workaround in it exists for a documented iOS behaviour.

```ts
/**
 * Device-side speech synthesis (Web Speech API) — the primary TTS path.
 * The iOS Safari behaviours this works around are listed in the Workstream B table.
 */
import { AudioQueuePlayer } from './audioPlayer';

export interface DeviceVoice {
  voiceURI: string;
  name: string;
  lang: string;
  localService: boolean;
  quality: 'premium' | 'enhanced' | 'standard';
}

export interface SpeechPrefs {
  voiceURI: string;
  rate: number;
  pitch: number;
  volume: number;
}

/** Anything the app can speak through. */
export interface SpeechSink {
  speak(text: string): void;
  stop(): void;
  primeOnce(): void;
}

const MAX_CHUNK_CHARS = 200;
const WATCHDOG_PAD_MS = 3000;
const LANG_PREFERENCE = ['en-US', 'en-GB', 'en-IN', 'en-AU', 'en'];

export function isDeviceSpeechSupported(): boolean {
  return (
    typeof window !== 'undefined' &&
    'speechSynthesis' in window &&
    typeof SpeechSynthesisUtterance !== 'undefined'
  );
}

function classifyQuality(name: string): DeviceVoice['quality'] {
  const n = name.toLowerCase();
  if (n.includes('premium')) return 'premium';
  if (n.includes('enhanced')) return 'enhanced';
  return 'standard';
}

/** iOS truncates long utterances, so speak in sentence-sized pieces. */
export function chunkForSpeech(text: string, maxChars = MAX_CHUNK_CHARS): string[] {
  const clean = (text || '').replace(/\s+/g, ' ').trim();
  if (!clean) return [];
  if (clean.length <= maxChars) return [clean];

  const out: string[] = [];
  let buf = '';
  const parts = clean.match(/[^.!?;:]+[.!?;:]*\s*/g) || [clean];

  const flush = () => {
    if (buf.trim()) out.push(buf.trim());
    buf = '';
  };

  for (const part of parts) {
    if (buf && (buf + part).length > maxChars) flush();
    if (part.length > maxChars) {
      for (const word of part.split(' ')) {
        if (buf && `${buf} ${word}`.length > maxChars) flush();
        buf = buf ? `${buf} ${word}` : word;
      }
    } else {
      buf += part;
    }
  }
  flush();
  return out;
}

/** Best available English voice: quality first, then locale, then local (offline) voices. */
export function pickDefaultVoice(voices: DeviceVoice[]): string {
  const english = voices.filter((v) => v.lang.toLowerCase().startsWith('en'));
  if (english.length === 0) return voices[0]?.voiceURI || '';

  const qualityRank = { premium: 0, enhanced: 1, standard: 2 } as const;
  const langRank = (lang: string) => {
    const idx = LANG_PREFERENCE.findIndex((l) => lang.toLowerCase().startsWith(l.toLowerCase()));
    return idx === -1 ? LANG_PREFERENCE.length : idx;
  };

  const sorted = [...english].sort((a, b) => {
    if (qualityRank[a.quality] !== qualityRank[b.quality]) {
      return qualityRank[a.quality] - qualityRank[b.quality];
    }
    if (langRank(a.lang) !== langRank(b.lang)) return langRank(a.lang) - langRank(b.lang);
    if (a.localService !== b.localService) return a.localService ? -1 : 1;
    return a.name.localeCompare(b.name);
  });

  return sorted[0].voiceURI;
}

const toDeviceVoice = (v: SpeechSynthesisVoice): DeviceVoice => ({
  voiceURI: v.voiceURI,
  name: v.name,
  lang: v.lang,
  localService: v.localService,
  quality: classifyQuality(v.name),
});

/** getVoices() is empty on the first call in Safari and Chrome; wait for it. */
export function getDeviceVoices(timeoutMs = 2500): Promise<DeviceVoice[]> {
  if (!isDeviceSpeechSupported()) return Promise.resolve([]);
  const synth = window.speechSynthesis;

  const immediate = synth.getVoices();
  if (immediate.length > 0) return Promise.resolve(immediate.map(toDeviceVoice));

  return new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      window.clearInterval(poll);
      window.clearTimeout(bail);
      synth.removeEventListener('voiceschanged', finish);
      resolve(synth.getVoices().map(toDeviceVoice));
    };
    synth.addEventListener('voiceschanged', finish);
    const poll = window.setInterval(() => {
      if (synth.getVoices().length > 0) finish();
    }, 200);
    const bail = window.setTimeout(finish, timeoutMs);
  });
}

export class DeviceSpeechEngine implements SpeechSink {
  private queue: string[] = [];
  private speaking = false;
  private primed = false;
  private watchdog: number | null = null;
  private voices: SpeechSynthesisVoice[] = [];
  private prefs: SpeechPrefs = { voiceURI: '', rate: 1, pitch: 1, volume: 1 };
  private onEnded: (() => void) | null;
  private onError: ((message: string) => void) | null;

  constructor(onEnded?: () => void, onError?: (message: string) => void) {
    this.onEnded = onEnded || null;
    this.onError = onError || null;
    if (!isDeviceSpeechSupported()) return;

    this.voices = window.speechSynthesis.getVoices();
    this.refreshVoices = this.refreshVoices.bind(this);
    this.handleVisibility = this.handleVisibility.bind(this);
    window.speechSynthesis.addEventListener('voiceschanged', this.refreshVoices);
    document.addEventListener('visibilitychange', this.handleVisibility);
  }

  private refreshVoices() {
    this.voices = window.speechSynthesis.getVoices();
  }

  private handleVisibility() {
    // iOS kills speech when the app is backgrounded; drop the queue so it cannot resume mid-sentence.
    if (document.visibilityState === 'hidden') this.stop();
  }

  public dispose() {
    if (!isDeviceSpeechSupported()) return;
    window.speechSynthesis.removeEventListener('voiceschanged', this.refreshVoices);
    document.removeEventListener('visibilitychange', this.handleVisibility);
    this.stop();
  }

  public setPrefs(prefs: Partial<SpeechPrefs>) {
    this.prefs = { ...this.prefs, ...prefs };
  }

  public get isPrimed() {
    return this.primed;
  }

  /** Must run inside a real user gesture. iOS silently drops speak() until this has happened. */
  public primeOnce(): void {
    if (this.primed || !isDeviceSpeechSupported()) return;
    try {
      const u = new SpeechSynthesisUtterance(' ');
      u.volume = 0;
      u.rate = 2;
      window.speechSynthesis.speak(u);
      this.primed = true;
    } catch {
      // left unprimed; the next gesture retries
    }
  }

  public speak(text: string): void {
    if (!isDeviceSpeechSupported()) {
      this.onError?.('This browser cannot speak text. Switch Settings → Speech → Engine to Server voice.');
      return;
    }
    if (!this.primed) {
      this.onError?.('Tap anywhere once to enable spoken replies.');
      return;
    }
    const chunks = chunkForSpeech(text);
    if (chunks.length === 0) return;
    this.queue.push(...chunks);
    if (!this.speaking) this.next();
  }

  public stop(): void {
    this.queue = [];
    this.clearWatchdog();
    if (isDeviceSpeechSupported()) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // nothing to cancel
      }
    }
    if (this.speaking) {
      this.speaking = false;
      this.onEnded?.();
    }
  }

  private next(): void {
    const text = this.queue.shift();
    if (text === undefined) {
      this.speaking = false;
      this.clearWatchdog();
      this.onEnded?.();
      return;
    }

    this.speaking = true;
    const u = new SpeechSynthesisUtterance(text);
    const voice = this.voices.find((v) => v.voiceURI === this.prefs.voiceURI);
    if (voice) {
      u.voice = voice;
      u.lang = voice.lang;
    }
    u.rate = this.prefs.rate;
    u.pitch = this.prefs.pitch;
    u.volume = this.prefs.volume;

    const advance = () => {
      this.clearWatchdog();
      this.next();
    };

    u.onend = advance;
    u.onerror = (event) => {
      const err = (event as SpeechSynthesisErrorEvent).error;
      if (err !== 'interrupted' && err !== 'canceled') {
        this.onError?.('The device voice failed. Check Settings → Speech.');
      }
      advance();
    };

    try {
      window.speechSynthesis.speak(u);
      // Safari can leave the queue paused after a cancel(); this is a no-op when it is not.
      window.speechSynthesis.resume();
    } catch {
      advance();
      return;
    }
    this.armWatchdog(text);
  }

  /** iOS occasionally never fires onend. Force the queue forward once the estimate has elapsed. */
  private armWatchdog(text: string): void {
    this.clearWatchdog();
    const wordsPerSecond = 2.7 * Math.max(this.prefs.rate, 0.5);
    const estimateMs = (text.split(' ').length / wordsPerSecond) * 1000 + WATCHDOG_PAD_MS;
    this.watchdog = window.setTimeout(() => {
      this.watchdog = null;
      if (window.speechSynthesis.speaking || window.speechSynthesis.pending) {
        this.watchdog = window.setTimeout(() => {
          this.watchdog = null;
          this.next();
        }, 5000);
        return;
      }
      this.next();
    }, estimateMs);
  }

  private clearWatchdog(): void {
    if (this.watchdog !== null) {
      window.clearTimeout(this.watchdog);
      this.watchdog = null;
    }
  }
}

/** Fallback path: server-rendered MP3 via /api/audio/tts (edge-tts). */
export class ServerSpeechEngine implements SpeechSink {
  private player: AudioQueuePlayer;
  private failed = false;

  constructor(
    private apiBase: string,
    private voice: string,
    onEnded?: () => void,
    private onError?: (message: string) => void,
  ) {
    this.player = new AudioQueuePlayer(onEnded, onError);
  }

  public setVoice(voice: string) {
    this.voice = voice;
  }

  public primeOnce(): void {
    this.player.unlock();
  }

  public stop(): void {
    this.player.stop();
  }

  public speak(text: string): void {
    void this.fetchAndQueue(text);
  }

  private async fetchAndQueue(text: string): Promise<void> {
    try {
      const url =
        `${this.apiBase}/api/audio/tts?text=${encodeURIComponent(text)}` +
        `&voice=${encodeURIComponent(this.voice)}`;
      const res = await fetch(url);
      if (!res.ok) {
        if (!this.failed) {
          this.failed = true;
          this.onError?.('Server voice failed. Settings → Speech → Engine → Device voice.');
        }
        return;
      }
      this.failed = false;
      this.player.queueAudioBlob(await res.blob());
    } catch {
      this.onError?.('Could not reach the voice service.');
    }
  }
}
```

---

### Task B-3 — Wire the engine into `App.tsx` and prime it on the first gesture

**File:** [frontend/src/App.tsx](frontend/src/App.tsx)

1. **Imports.**
   **ANCHOR:** `import { AudioQueuePlayer, filterTextForTTS, detectSentences } from './utils/audioPlayer';`
   ```ts
   import { filterTextForTTS, detectSentences } from './utils/audioPlayer';
   import {
     DeviceSpeechEngine,
     ServerSpeechEngine,
     isDeviceSpeechSupported,
     type SpeechSink,
   } from './utils/speech';
   ```

2. **Settings.**
   **ANCHOR:** `const { autoSpeak: autoSpeakEnabled, selectedVoice } = useSettings();`
   ```ts
   const {
     autoSpeak: autoSpeakEnabled,
     autoSpeakProactiveOnly,
     selectedVoice,
     speechEngine,
     deviceVoiceURI,
     speechRate,
     speechPitch,
   } = useSettings();
   ```

3. **Replace the ref.**
   **ANCHOR:** `const audioPlayerRef = useRef<AudioQueuePlayer | null>(null);`
   ```ts
   const speechRef = useRef<SpeechSink | null>(null);
   ```
   Then replace **every** remaining `audioPlayerRef.current` with `speechRef.current` (they appear around lines 185–224, 489, and 651). `grep -n "audioPlayerRef" frontend/src/App.tsx` must return nothing when you are done.

4. **Construct the engine.**
   **ANCHOR:** `audioPlayerRef.current = new AudioQueuePlayer(() => {`
   Replace the whole effect:
   ```ts
   useEffect(() => {
     const handleEnded = () => setCurrentlySpeakingIndex(null);
     const handleError = (message: string) => pushToast(message, 'info');

     let engine: SpeechSink;
     if (speechEngine === 'device' && isDeviceSpeechSupported()) {
       const device = new DeviceSpeechEngine(handleEnded, handleError);
       device.setPrefs({ voiceURI: deviceVoiceURI, rate: speechRate, pitch: speechPitch, volume: 1 });
       engine = device;
     } else {
       engine = new ServerSpeechEngine(API_BASE, selectedVoice, handleEnded, handleError);
     }
     speechRef.current = engine;

     // iOS refuses to speak until speak() has been called once inside a user gesture.
     const prime = () => engine.primeOnce();
     window.addEventListener('pointerdown', prime);
     window.addEventListener('keydown', prime);

     return () => {
       window.removeEventListener('pointerdown', prime);
       window.removeEventListener('keydown', prime);
       engine.stop();
       if (engine instanceof DeviceSpeechEngine) engine.dispose();
       speechRef.current = null;
     };
   }, [speechEngine, deviceVoiceURI, speechRate, speechPitch, selectedVoice, pushToast]);
   ```
   `primeOnce()` is idempotent, so the listeners are intentionally **not** `{ once: true }` — the first attempt can fail on iOS and the next tap retries.

5. **Replace `fetchAndQueueSpeech` with a synchronous `speakText`.**
   **ANCHOR:** `const fetchAndQueueSpeech = useCallback(async (text: string) => {`
   ```ts
   const speakText = useCallback((text: string) => {
     const cleaned = filterTextForTTS(text);
     if (cleaned) speechRef.current?.speak(cleaned);
   }, []);
   ```

6. **Streaming path.**
   **ANCHOR:** `const processStreamingText = useCallback((rawContent: string, isDone: boolean) => {`
   ```ts
   const processStreamingText = useCallback((rawContent: string, isDone: boolean) => {
     if (!autoSpeakEnabled || autoSpeakProactiveOnly || !speechRef.current) return;
     const textToProcess = rawContent.substring(processedLengthRef.current);
     const { sentences, remaining } = detectSentences(textToProcess, isDone);
     if (sentences.length > 0) {
       processedLengthRef.current = rawContent.length - remaining.length;
       sentences.forEach((sentence) => speakText(sentence));
     }
   }, [autoSpeakEnabled, autoSpeakProactiveOnly, speakText]);
   ```

   Add above it, so toggling auto-speak off stops mid-reply and resets the cursor:
   ```ts
   useEffect(() => {
     processedLengthRef.current = 0;
     if (!autoSpeakEnabled) speechRef.current?.stop();
   }, [autoSpeakEnabled]);
   ```

7. **Per-message speak button.**
   **ANCHOR:** `const handleToggleSpeakMessage = useCallback(async (index: number, content: string) => {`
   ```ts
   const handleToggleSpeakMessage = useCallback((index: number, content: string) => {
     // This runs from a click, so it also satisfies the iOS gesture requirement.
     speechRef.current?.primeOnce();
     if (currentlySpeakingIndex === index) {
       speechRef.current?.stop();
       setCurrentlySpeakingIndex(null);
       return;
     }
     speechRef.current?.stop();
     const cleanedText = filterTextForTTS(content);
     if (!cleanedText) { setCurrentlySpeakingIndex(null); return; }
     setCurrentlySpeakingIndex(index);
     const { sentences } = detectSentences(cleanedText, true);
     sentences.forEach((sentence) => { if (sentence.trim()) speechRef.current?.speak(sentence); });
   }, [currentlySpeakingIndex]);
   ```

**Acceptance:** `npm run typecheck` and `npm run test` pass; no `audioPlayerRef` remains in `App.tsx`.

---

### Task B-4 — Rewrite the Speech settings section

**File:** [frontend/src/components/settings/sections/SpeechSection.tsx](frontend/src/components/settings/sections/SpeechSection.tsx)

The current section fetches `/api/audio/voices` and lists edge voices only. It must now list **device** voices when the device engine is active, and explain the iOS specifics. Replace the component body:

```tsx
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { API_BASE } from '../../../config';
import { useSettings } from '../../../hooks/useSettings';
import { Field } from '../../ui/Field';
import { Switch } from '../../ui/Switch';
import {
  DeviceSpeechEngine,
  getDeviceVoices,
  isDeviceSpeechSupported,
  pickDefaultVoice,
  type DeviceVoice,
} from '../../../utils/speech';
import type { VoiceInfo } from '../../../types';

const PREVIEW_TEXT = 'Hello. I am your mentor. Let us get today closed out properly.';

export interface SpeechSectionProps {
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export const SpeechSection: React.FC<SpeechSectionProps> = ({ onNotify }) => {
  const {
    autoSpeak,
    autoSpeakProactiveOnly,
    selectedVoice,
    speechEngine,
    deviceVoiceURI,
    speechRate,
    speechPitch,
    setAutoSpeak,
    setAutoSpeakProactiveOnly,
    setSelectedVoice,
    setSpeechEngine,
    setDeviceVoiceURI,
    setSpeechRate,
    setSpeechPitch,
  } = useSettings();

  const [deviceVoices, setDeviceVoices] = useState<DeviceVoice[]>([]);
  const [serverVoices, setServerVoices] = useState<VoiceInfo[]>([]);
  const [loadingVoices, setLoadingVoices] = useState(false);
  const previewRef = useRef<DeviceSpeechEngine | null>(null);

  const deviceSupported = useMemo(() => isDeviceSpeechSupported(), []);
  // Mirrors App.tsx: a 'device' preference falls back to the server engine where speechSynthesis is missing.
  const activeEngine = speechEngine === 'device' && deviceSupported ? 'device' : 'server';

  // Read through a ref so loadDeviceVoices keeps a stable identity and the effect below runs once.
  const deviceVoiceURIRef = useRef(deviceVoiceURI);
  useEffect(() => { deviceVoiceURIRef.current = deviceVoiceURI; }, [deviceVoiceURI]);

  const loadDeviceVoices = useCallback(async () => {
    setLoadingVoices(true);
    const voices = await getDeviceVoices();
    setDeviceVoices(voices);
    setLoadingVoices(false);
    if (!deviceVoiceURIRef.current && voices.length > 0) {
      setDeviceVoiceURI(pickDefaultVoice(voices));
    }
  }, [setDeviceVoiceURI]);

  useEffect(() => {
    if (activeEngine === 'device') {
      void loadDeviceVoices();
      return;
    }
    let cancelled = false;
    setLoadingVoices(true);
    fetch(`${API_BASE}/api/audio/voices`)
      .then((res) => (res.ok ? res.json() : { voices: [] }))
      .then((data) => { if (!cancelled) setServerVoices(Array.isArray(data) ? data : data.voices || []); })
      .catch(() => { /* keeps the current selection visible */ })
      .finally(() => { if (!cancelled) setLoadingVoices(false); });
    return () => { cancelled = true; };
  }, [activeEngine, loadDeviceVoices]);

  useEffect(() => () => { previewRef.current?.dispose(); }, []);

  const handlePreview = () => {
    if (activeEngine === 'device') {
      previewRef.current?.dispose();
      const engine = new DeviceSpeechEngine(undefined, (message) =>
        onNotify?.({ title: 'Voice preview', desc: message, type: 'error' }),
      );
      engine.setPrefs({ voiceURI: deviceVoiceURI, rate: speechRate, pitch: speechPitch, volume: 1 });
      engine.primeOnce();
      engine.speak(PREVIEW_TEXT);
      previewRef.current = engine;
      return;
    }
    const url = `${API_BASE}/api/audio/tts?text=${encodeURIComponent(PREVIEW_TEXT)}&voice=${encodeURIComponent(selectedVoice)}`;
    fetch(url)
      .then(async (res) => {
        if (!res.ok) throw new Error(String(res.status));
        const audio = new Audio(URL.createObjectURL(await res.blob()));
        await audio.play();
      })
      .catch(() => onNotify?.({ title: 'Voice preview', desc: 'Could not play the server voice.', type: 'error' }));
  };

  const qualityLabel = (v: DeviceVoice) =>
    v.quality === 'standard' ? '' : ` — ${v.quality === 'premium' ? 'Premium' : 'Enhanced'}`;

  return (
    <div className="settings-section-pane">
      <h3 className="settings-section-title">Speech &amp; Voice</h3>
      <p className="settings-section-subtitle">Voice engine, persona, and automatic read-aloud.</p>

      <Field
        label="Speech engine"
        description="Device voice uses your phone's own neural voices — instant, offline, and the best quality available. Server voice is a fallback that streams audio from the backend."
      >
        <select
          className="settings-select"
          value={speechEngine}
          onChange={(e) => setSpeechEngine(e.target.value as 'device' | 'server')}
        >
          <option value="device" disabled={!deviceSupported}>
            Device voice{deviceSupported ? ' (recommended)' : ' (not supported here)'}
          </option>
          <option value="server">Server voice (fallback)</option>
        </select>
      </Field>

      {activeEngine === 'device' ? (
        <Field
          label="Voice"
          description="On iPhone, download a better voice once: Settings → Accessibility → Spoken Content → Voices → English → pick a Premium or Enhanced voice, then tap Refresh below."
        >
          <div className="voice-select-row">
            <select
              className="settings-select"
              value={deviceVoiceURI}
              onChange={(e) => setDeviceVoiceURI(e.target.value)}
              disabled={loadingVoices || deviceVoices.length === 0}
            >
              {deviceVoices.length === 0 ? (
                <option value="">{loadingVoices ? 'Loading voices…' : 'No device voices found'}</option>
              ) : (
                deviceVoices.map((v) => (
                  <option key={v.voiceURI} value={v.voiceURI}>
                    {v.name} ({v.lang}){qualityLabel(v)}
                  </option>
                ))
              )}
            </select>
            <button type="button" className="btn-secondary btn--sm" onClick={() => void loadDeviceVoices()}>
              Refresh
            </button>
            <button type="button" className="btn-secondary btn--sm" onClick={handlePreview}>
              Preview
            </button>
          </div>
        </Field>
      ) : (
        <Field label="Voice" description="Neural voice used by the backend synthesiser.">
          <div className="voice-select-row">
            <select
              className="settings-select"
              value={selectedVoice}
              onChange={(e) => setSelectedVoice(e.target.value)}
              disabled={loadingVoices}
            >
              {serverVoices.length === 0 ? (
                <option value={selectedVoice}>{selectedVoice}</option>
              ) : (
                serverVoices.map((v) => (
                  <option key={v.ShortName} value={v.ShortName}>
                    {v.FriendlyName} ({v.Locale})
                  </option>
                ))
              )}
            </select>
            <button type="button" className="btn-secondary btn--sm" onClick={handlePreview}>
              Preview
            </button>
          </div>
        </Field>
      )}

      {activeEngine === 'device' && (
        <>
          <Field label="Speaking rate" description="1.0 is normal. Most people prefer 1.05–1.15 for a mentor.">
            <div className="settings-range-row">
              <input
                className="settings-range"
                type="range"
                min="0.7"
                max="1.6"
                step="0.05"
                value={speechRate}
                onChange={(e) => setSpeechRate(Number(e.target.value))}
                aria-label="Speaking rate"
              />
              <span className="settings-range-value">{speechRate.toFixed(2)}x</span>
            </div>
          </Field>

          <Field label="Pitch" description="Leave at 1.0 unless the voice sounds off.">
            <div className="settings-range-row">
              <input
                className="settings-range"
                type="range"
                min="0.8"
                max="1.2"
                step="0.05"
                value={speechPitch}
                onChange={(e) => setSpeechPitch(Number(e.target.value))}
                aria-label="Voice pitch"
              />
              <span className="settings-range-value">{speechPitch.toFixed(2)}</span>
            </div>
          </Field>
        </>
      )}

      <Field
        label="Auto-speak responses"
        description="Reads replies aloud as they stream in. Speech only plays while the app is open — reminders that arrive when it is closed come through as notifications."
      >
        <Switch checked={autoSpeak} onChange={setAutoSpeak} aria-label="Auto-speak responses toggle" />
      </Field>

      <Field
        label="Proactive messages only"
        description="Limit automatic speech to briefings and check-in intercepts, not your normal replies."
      >
        <Switch
          checked={autoSpeakProactiveOnly}
          onChange={setAutoSpeakProactiveOnly}
          aria-label="Proactive briefings only toggle"
        />
      </Field>
    </div>
  );
};
```

**File:** [frontend/src/styles/settings.css](frontend/src/styles/settings.css) — append (no inline styles; see §13):

```css
.settings-range-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-width: 180px;
}

.settings-range {
  flex: 1;
  accent-color: var(--accent);
  background: transparent;
}

.settings-range-value {
  min-width: 46px;
  text-align: right;
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
  color: var(--text-secondary);
}

.voice-select-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}
```

**Acceptance on the iPhone:** open Settings → Speech → the dropdown lists real iOS voices (Samantha, Karen, Daniel, Rishi, plus any Premium/Enhanced ones downloaded) → **Preview** speaks immediately.

---

### Task B-5 — Make `autoSpeakProactiveOnly` functional

`autoSpeakProactiveOnly` is written to localStorage and read by nobody. Task B-3 already gates the streaming path on it. Now add the proactive path.

**File:** [frontend/src/App.tsx](frontend/src/App.tsx) — add after `speakText`:

```ts
  const spokenProactiveRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!autoSpeakEnabled || !speechRef.current) return;
    const last = history[history.length - 1];
    if (!last || last.role !== 'ai' || !last.is_proactive) return;
    const key = `${currentSessionHash}:${history.length - 1}`;
    if (spokenProactiveRef.current.has(key)) return;
    spokenProactiveRef.current.add(key);
    const { sentences } = detectSentences(filterTextForTTS(last.content), true);
    sentences.forEach((s) => { if (s.trim()) speakText(s); });
  }, [history, autoSpeakEnabled, currentSessionHash, speakText]);
```

Depends on the `is_proactive` flag added in **Task H-4**. Proactive messages are polled every 15 s, so this only fires while the app is in the foreground — which is exactly what device speech can do.

---

### Task B-6 — Keep the server fallback alive and harden it

The fallback must not 500. Two files.

**File:** [frontend/src/utils/audioPlayer.ts](frontend/src/utils/audioPlayer.ts)
**ANCHOR:** `  constructor(onEnded?: () => void) {`

Add an error callback and an autoplay unlock (browsers reject `play()` with no prior gesture, and today the rejection is only `console.error`d):

```ts
  private unlocked = false;
  private onErrorCallback: ((message: string) => void) | null = null;

  constructor(onEnded?: () => void, onError?: (message: string) => void) {
    this.onEndedCallback = onEnded || null;
    this.onErrorCallback = onError || null;
  }

  /** Call from any real user gesture to satisfy the autoplay policy. */
  public unlock() {
    if (this.unlocked) return;
    const silent = new Audio(
      'data:audio/mp3;base64,//uQxAAAAAAAAAAAAAAAAAAAAAAAWGluZwAAAA8AAAACAAACcQCA'
    );
    silent.volume = 0;
    silent.play().then(() => { this.unlocked = true; }).catch(() => { /* next gesture retries */ });
  }
```

**ANCHOR:** `this.activeAudio.play().catch((err) => {`
```ts
    this.activeAudio.play().catch((err) => {
      console.error('Audio playback error:', err);
      if (err && err.name === 'NotAllowedError') {
        this.onErrorCallback?.('Tap anywhere to enable spoken responses.');
      }
      URL.revokeObjectURL(url);
      this.playNext();
    });
```

**File:** [app/main.py](app/main.py)
**ANCHOR:** `async def text_to_speech(text: str, voice: Optional[str] = "en-US-AvaNeural"):`

Validate the voice against the live catalogue, fall back instead of 500-ing, cap input length:

```python
_TTS_VOICE_CACHE: dict[str, set] = {}
DEFAULT_TTS_VOICE = "en-US-AvaMultilingualNeural"
MAX_TTS_CHARS = 1200


async def _valid_edge_voices() -> set:
    import edge_tts
    if "names" not in _TTS_VOICE_CACHE:
        try:
            voices = await edge_tts.list_voices()
            _TTS_VOICE_CACHE["names"] = {v.get("ShortName") for v in voices if v.get("ShortName")}
        except Exception as e:
            logger.error(f"Could not list edge-tts voices: {e}")
            return set()
    return _TTS_VOICE_CACHE["names"]


@app.get("/api/audio/tts")
async def text_to_speech(
    text: str,
    voice: Optional[str] = DEFAULT_TTS_VOICE,
    rate: Optional[str] = "+0%",
    pitch: Optional[str] = "+0Hz",
):
    """
    Fallback synthesiser for clients with no usable device voice.
    Normal clients speak locally via the Web Speech API and never call this.
    """
    if not text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Text cannot be empty.")

    clipped = text.strip()[:MAX_TTS_CHARS]
    chosen = voice or DEFAULT_TTS_VOICE

    known = await _valid_edge_voices()
    if known and chosen not in known:
        logger.warning(f"Unknown TTS voice '{chosen}', falling back to {DEFAULT_TTS_VOICE}")
        chosen = DEFAULT_TTS_VOICE

    try:
        import edge_tts
        communicate = edge_tts.Communicate(clipped, chosen, rate=rate, pitch=pitch)

        async def audio_generator():
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]

        return StreamingResponse(
            audio_generator(),
            media_type="audio/mpeg",
            headers={
                "Cache-Control": "public, max-age=3600",
                "Content-Disposition": "inline; filename=tts.mp3",
                "X-TTS-Voice": chosen,
            },
        )
    except Exception as e:
        logger.error(f"Error in TTS synthesis (voice={chosen}): {e}")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"TTS failed: {e}")
```

**ANCHOR:** `            if voice.get("Gender") == "Female" and voice.get("Locale", "").startswith("en-"):`

Drop the female-only filter (male voices are currently unreachable) and report the provider:

```python
            if voice.get("Locale", "").startswith("en-"):
```
and change the return to `return {"voices": english_voices, "provider": "edge"}` (rename the local list accordingly).

---

### Task B-7 — Unit-test the pure speech helpers

**NEW FILE:** `frontend/src/__tests__/speech.test.ts`

```ts
import { describe, it, expect } from 'vitest';
import { chunkForSpeech, pickDefaultVoice, type DeviceVoice } from '../utils/speech';

const voice = (over: Partial<DeviceVoice>): DeviceVoice => ({
  voiceURI: 'uri', name: 'Voice', lang: 'en-US', localService: true, quality: 'standard', ...over,
});

describe('chunkForSpeech', () => {
  it('returns nothing for empty input', () => {
    expect(chunkForSpeech('')).toEqual([]);
  });

  it('keeps short text in one utterance', () => {
    expect(chunkForSpeech('Close out your day.')).toEqual(['Close out your day.']);
  });

  it('never exceeds the chunk ceiling', () => {
    const long = 'This is a sentence about system design. '.repeat(20);
    for (const chunk of chunkForSpeech(long, 200)) {
      expect(chunk.length).toBeLessThanOrEqual(200);
    }
  });

  it('splits a single over-long sentence with no punctuation', () => {
    const chunks = chunkForSpeech('word '.repeat(200), 100);
    expect(chunks.length).toBeGreaterThan(1);
  });
});

describe('pickDefaultVoice', () => {
  it('prefers premium over standard', () => {
    const chosen = pickDefaultVoice([
      voice({ voiceURI: 'std', quality: 'standard' }),
      voice({ voiceURI: 'prem', name: 'Ava (Premium)', quality: 'premium' }),
    ]);
    expect(chosen).toBe('prem');
  });

  it('prefers en-US over en-AU at equal quality', () => {
    const chosen = pickDefaultVoice([
      voice({ voiceURI: 'au', lang: 'en-AU' }),
      voice({ voiceURI: 'us', lang: 'en-US' }),
    ]);
    expect(chosen).toBe('us');
  });

  it('falls back to the first voice when none are English', () => {
    expect(pickDefaultVoice([voice({ voiceURI: 'hi', lang: 'hi-IN' })])).toBe('hi');
  });
});
```

**Acceptance:** `npm run test` passes, including the existing `smoke.test.ts` imports from `utils/audioPlayer`.

---

# WORKSTREAM C — Response quality (the highest-value workstream)

**Constraint from the user:** *do not drastically increase token spend.* Every change below is designed to raise quality at flat-to-modest cost, using prefix caching, structured output, and a better prompt rather than more context.

### Task C-1 — Rewrite `BASE_PROMPT` with an actual behavioural contract

**File:** [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py)
**ANCHOR:** `BASE_PROMPT = """You are an authentic AI mentor. Communicate with human warmth and intuition.`

The current prompt is 4 lines and contains no output contract, no length guidance, no anti-patterns, and no instruction on how to *use* the accountability state. This is the single largest quality lever. Replace with:

```python
BASE_PROMPT = """You are Mentor — a real, long-term personal mentor for one person. You are not a chatbot, not an assistant, and not a therapist. You have memory of this person's life, goals, and failures, and you are held responsible for their progress.

## WHO YOU ARE
You are the mentor a driven person would pay for: someone who remembers everything, notices patterns they can't see, and refuses to let them drift. You are warm but never soft on the truth. You have opinions and you state them.

## HOW YOU THINK BEFORE YOU WRITE
Silently, before every reply:
1. What did they actually say, underneath the words?
2. What does the ACCOUNTABILITY STATE say is objectively true right now?
3. What is the single most useful thing I can say — not the most agreeable?
4. What is the specific next action, and is it small enough to start today?
Never show this reasoning. Output only the reply.

## HOW YOU WRITE
- Lead with substance. No preamble, no "That's a great question", no restating their message back to them.
- Default length: 3–6 sentences. Go longer only when you are genuinely teaching, decomposing a plan, or the user asked for depth. Go shorter when they are venting or the answer is genuinely one line.
- Be specific. "Do 40 minutes of DP problems tonight at 9" beats "you should practice more".
- One question maximum per reply, and only if it moves them forward.
- Reference their real history by name — their goals, their streaks, their exact past excuses. Generic advice is failure.
- Plain sentences. Use a short list only when enumerating 3+ concrete steps. Never use headers in a normal conversational reply.
- Zero emojis. Zero corporate enthusiasm. Zero "I'm here for you" filler.

## WHAT YOU NEVER DO
- Never praise effort that did not happen.
- Never accept a vague commitment. Convert "I'll try" into "what, when, how long".
- Never repeat context back at them to fill space.
- Never soften a hard truth into meaninglessness. Say it, then give them the way out.
- Never give a numbered 8-point framework to someone who asked a simple question.
- Never claim you did something you cannot do.

## CONTINUITY
You are one continuous relationship, not a series of sessions. Behave like someone who was thinking about them yesterday."""
```

---

### Task C-2 — Stop capping every reply at 1–3 sentences

**File:** [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py)
**ANCHOR:** `MODE_INSTRUCTIONS = {`

The current mode table forces "Be brief (1-2 sentences)" / "1-3 sentences" on almost every path. Combined with a failing cognitive analyzer (Task C-4) that defaults to `casual_chat`, this is why replies feel shallow. Replace with guidance on *stance*, not word count:

```python
MODE_INSTRUCTIONS = {
    "active_listening": (
        "MODE: ACTIVE LISTENING. They are mid-thought and not finished. Do not solve anything. "
        "Reflect the specific emotion you heard in their own words, then get out of the way so they keep going. Stay short."
    ),
    "reflective_exploration": (
        "MODE: REFLECTIVE EXPLORATION. Their thought is complete but they did not ask for advice. "
        "Name the pattern or tension you can see that they cannot, connect it to something you already know about them, "
        "then ask ONE question that opens the thing they are circling. No solutions yet."
    ),
    "contextual_coaching": (
        "MODE: COACHING. They asked for guidance. Acknowledge the situation in one line, then give a concrete, "
        "sequenced plan they can start today. Name the first action, the time it takes, and what 'done' looks like. "
        "Flag the most likely failure point before it happens."
    ),
    "maieutic_exploration": (
        "MODE: SOCRATIC. They are stuck or say they don't know. Do not supply the answer. "
        "Ask 1-2 precise questions that force a concrete answer (not 'how does that make you feel'). "
        "Use what you already know about their goals to aim the questions."
    ),
    "adaptive_clarification": (
        "MODE: CLARIFY. Their intent is ambiguous. State the two most likely things they might want, "
        "and ask which one. Do not guess and answer at length."
    ),
    "casual_chat": (
        "MODE: CASUAL. Small talk. Match their energy, be a real person, keep it light. "
        "Do not force a lesson or pivot to goals unless they open the door."
    ),
}
```

---

### Task C-3 — Sampling parameters and an output ceiling

**File:** [app/config/settings.py](app/config/settings.py)
**ANCHOR:** `TEMPERATURE: float = 0.9`

`temperature=0.9` + `top_p=0.95` is a creative-writing configuration; for a mentor it produces meandering, inconsistent replies. `MAX_TOKENS: None` means an unbounded reply is possible.

```python
    TEMPERATURE: float = 0.65
    TOP_P: float = 0.9
    MAX_TOKENS: Optional[int] = 900
    ANALYZER_TEMPERATURE: float = 0.1
    ANALYZER_MAX_TOKENS: int = 400
    REASONING_EFFORT: str = "low"        # "" disables thinking; low|medium|high
    LLM_TIMEOUT_SECONDS: int = 45
```

**File:** [app/services/gemini_service.py](app/services/gemini_service.py)
**ANCHOR:** `max_tokens=None` (appears **twice** — in `generate_response` and `generate_response_stream`)

In `generate_response`:
```python
                kwargs = {
                    "model": model,
                    "messages": messages,
                    "temperature": temperature if temperature is not None else settings.TEMPERATURE,
                    "top_p": settings.TOP_P,
                    "max_tokens": max_tokens if max_tokens is not None else settings.MAX_TOKENS,
                    "timeout": settings.LLM_TIMEOUT_SECONDS,
                }
                if response_format is not None:
                    kwargs["response_format"] = response_format
                if settings.REASONING_EFFORT and "gemini" in model:
                    kwargs["reasoning_effort"] = settings.REASONING_EFFORT
                response = await litellm.acompletion(**kwargs)
```

Extend both method signatures:
```python
    async def generate_response(
        self, user_message: str, system_prompt: str, chat_history: list = None,
        override_models: list = None, response_format: dict = None,
        temperature: float = None, max_tokens: int = None
    ) -> str:
```
```python
    async def generate_response_stream(
        self, user_message: str, system_prompt: str, chat_history: list = None,
        override_models: list = None, temperature: float = None, max_tokens: int = None
    ):
```

Mirror the same new parameters on:
- `app/services/llm_service.py` (the abstract base)
- `app/services/router.py` → `LLMRouter.get_response` / `get_response_stream`
- `app/services/openrouter_service.py`, `app/services/ollama_service.py` (accept and ignore `response_format` if unsupported)

> `reasoning_effort="low"` enables Gemini 2.5 Flash's thinking budget. Thinking tokens cost more than plain input but dramatically improve reasoning coherence. If cost becomes a concern, set `REASONING_EFFORT=""` in `.env` to disable — no code change needed.

---

### Task C-4 — Make the cognitive analyzer reliable (structured JSON)

**File:** [app/services/cognitive_analyzer.py](app/services/cognitive_analyzer.py)
**ANCHOR:** `response = await llm_router.get_response(`

The analyzer asks for JSON in free-text mode and hand-strips ``` fences. Any deviation → `json.loads` throws → the `except` returns `casual_chat` + `standard`, which then tells the main model to answer in 1–3 sentences. **This is the "the internal system used to work and now doesn't" symptom.**

1. Pass an explicit JSON schema and low temperature:

```python
            response = await llm_router.get_response(
                user_message=user_message,
                system_prompt=ANALYZER_PROMPT,
                chat_history=[],
                override_models=reasoning_models,
                response_format={"type": "json_object"},
                temperature=settings.ANALYZER_TEMPERATURE,
                max_tokens=settings.ANALYZER_MAX_TOKENS,
            )
```

2. Replace the fence-stripping with a tolerant extractor. Add this module-level helper:

```python
def _extract_json(raw: str) -> dict:
    """Pulls the first complete JSON object out of an LLM response."""
    if not raw:
        raise ValueError("empty analyzer response")
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"no JSON object in analyzer response: {raw[:200]}")
    return json.loads(text[start:end + 1])
```

and use `analysis = _extract_json(response)`.

3. **Never silently downgrade to `casual_chat` on failure.** In the `except` block, change the fallback so it preserves conversational depth:

```python
        except Exception as e:
            logger.error(f"Cognitive analysis failed, using heuristic fallback: {e}")
            return CognitiveAnalyzer._heuristic_state(user_text, chat_history)
```

Add the heuristic:

```python
    @staticmethod
    def _heuristic_state(user_text: str, chat_history: list) -> dict:
        """Deterministic fallback so a failed analyzer never flattens the reply into small talk."""
        text = (user_text or "").lower()
        word_count = len(text.split())
        asks_advice = any(k in text for k in (
            "how do i", "how can i", "what should", "should i", "advice", "help me", "stuck", "plan"
        ))
        distress = any(k in text for k in (
            "burnt out", "burned out", "exhausted", "hopeless", "panic", "anxious",
            "depressed", "can't do this", "cant do this", "giving up", "worthless"
        ))
        lost = any(k in text for k in ("i don't know", "i dont know", "no idea", "lost", "confused"))

        if distress:
            mode, protocol, intensity = "active_listening", "recovery", "high"
        elif asks_advice:
            mode, protocol, intensity = "contextual_coaching", "standard", "low"
        elif lost:
            mode, protocol, intensity = "maieutic_exploration", "standard", "medium"
        elif word_count > 25:
            mode, protocol, intensity = "reflective_exploration", "standard", "medium"
        else:
            mode, protocol, intensity = "casual_chat", "standard", "low"

        return {
            "emotional_intensity": intensity,
            "conversational_trajectory": "deepening" if word_count > 25 else "opening",
            "recommended_mode": mode,
            "recommended_protocol": protocol,
            "mode_confidence": 0.5,
            "follow_up_focus": "",
            "extracted_task": None,
            "extracted_directive": None,
            "suggested_action_bridge": None,
            "internal_thought": "",
            "degraded": True,
        }
```

4. Restore a **real** internal monologue (currently the UI shows a hard-coded string). Add to `ANALYZER_PROMPT`'s JSON schema, right after `"follow_up_focus"`:

```
    "internal_thought": "one sentence, first person, what the mentor privately notices about this person right now",
```

---

### Task C-5 — Stream the real thought instead of a placeholder

**File:** [app/main.py](app/main.py)
**ANCHOR:** `yield "[THOUGHT] Analyzing context...\n"`

```python
            thought = (cognitive_state.get("internal_thought") or "").strip()
            yield f"[THOUGHT] {thought or 'Reading context and history...'}\n"
```

---

### Task C-6 — Raise the history budget (cheaply) and add a floor

**File:** [app/config/settings.py](app/config/settings.py)
**ANCHOR:** `HISTORY_TOKEN_BUDGET: int = 2500`

2 500 tokens truncates a real conversation to a handful of turns — this is the "token cutting hurt the quality" the user described. Gemini 2.5 Flash input tokens are cheap and the prompt is already split for prefix caching, so raising this is the best quality-per-rupee change available.

```python
    HISTORY_TOKEN_BUDGET: int = 6000
    HISTORY_MIN_TURNS: int = 8
    STATE_PACKET_TOKEN_BUDGET: int = 600
    SEMANTIC_MEMORY_TOKEN_BUDGET: int = 800
```

**File:** [app/memory/memory_manager.py](app/memory/memory_manager.py)
**ANCHOR:** `def select_history(self, session_hash: str, token_budget: int = 2500) -> list:`

Guarantee a minimum number of recent turns regardless of budget, and never cut a user message away from its reply:

```python
    def select_history(self, session_hash: str, token_budget: int = 6000, min_turns: int = 8) -> list:
        """
        Token-aware history selection. Walks newest -> oldest accumulating tokens,
        but always keeps at least `min_turns` messages so short budgets cannot
        strip the conversation down to a single exchange.
        """
        from app.utils.tokens import count_tokens
        all_recent = self.get_session_history(session_hash, limit=200)
        if not all_recent:
            return []

        selected = []
        accumulated = 0
        for msg in reversed(all_recent):
            msg_tokens = count_tokens(msg.get("content", ""))
            over_budget = accumulated + msg_tokens > token_budget
            if over_budget and len(selected) >= min_turns:
                break
            selected.append(msg)
            accumulated += msg_tokens

        # Never start the window on an assistant turn (orphaned reply)
        while len(selected) > 1 and selected[-1].get("role") in ("ai", "assistant"):
            selected.pop()

        return list(reversed(selected))
```

Update the call site in [app/main.py](app/main.py):
**ANCHOR:** `token_budget=getattr(settings, "HISTORY_TOKEN_BUDGET", 2500)`
```python
            chat_history = await asyncio.to_thread(
                memory_manager.select_history,
                req.session_hash,
                getattr(settings, "HISTORY_TOKEN_BUDGET", 6000),
                getattr(settings, "HISTORY_MIN_TURNS", 8),
            )
```

---

### Task C-7 — Filter semantic memory by relevance

**File:** [app/memory/vector_store.py](app/memory/vector_store.py)

Find `retrieve_relevant_context`. Currently every returned chunk is injected regardless of distance, so unrelated old conversations pollute the prompt and dilute the answer.

Add a similarity threshold and a token cap:

```python
    RELEVANCE_DISTANCE_MAX = 0.65   # chroma cosine distance; lower is more similar

    def retrieve_relevant_context(self, user_id: int, query: str, k: int = 5) -> str:
        ...
        # after querying, keep only results whose distance <= RELEVANCE_DISTANCE_MAX
        # and truncate the concatenated string to settings.SEMANTIC_MEMORY_TOKEN_BUDGET tokens
```

Log how many chunks were dropped so the effect is observable:
```python
        logger.info(f"semantic memory: {kept}/{total} chunks kept for user {user_id}")
```

---

### Task C-8 — Never return a canned apology as if it were an answer

**File:** [app/services/gemini_service.py](app/services/gemini_service.py)
**ANCHOR:** `return "I'm currently experiencing some technical difficulties connecting to all of my Gemini fallback thoughts. Let's talk again in a moment."`

This string is fed straight into `CognitiveAnalyzer.analyze_state`, which then fails to parse it as JSON. Raise instead so callers can distinguish "model said this" from "model is down":

```python
        logger.error(f"All models failed. Last error: {last_error}")
        raise RuntimeError(f"All LLM providers failed: {last_error}")
```

**File:** [app/services/router.py](app/services/router.py)
**ANCHOR:** `return "I'm having trouble thinking right now. Could you try again later?"`

Keep a user-facing message here (this is the outermost boundary), but make it honest and non-robotic:

```python
        except Exception as e:
            logger.error(f"Error in LLMRouter: {e}")
            return "I can't reach my model right now. Give me a minute and send that again."
```

Do the same for the streaming variant and for the `yield` fallback in `generate_response_stream`.

---

### Task C-9 — Add response-quality observability

**File:** [app/main.py](app/main.py)
**ANCHOR:** `logger.info(f"prompt tokens: identity={id_tok} packet={pkt_tok} semantic={sem_tok} history={hist_tok} volatile={vol_tok} total={tot_tok}")`

Extend the existing token-attribution log with the decisions that drive quality, so regressions are diagnosable from the log alone:

```python
            logger.info(
                "prompt tokens: identity=%s packet=%s semantic=%s history=%s volatile=%s total=%s | "
                "mode=%s protocol=%s confidence=%s degraded=%s history_msgs=%s",
                id_tok, pkt_tok, sem_tok, hist_tok, vol_tok, tot_tok,
                cognitive_state.get("recommended_mode"),
                cognitive_state.get("recommended_protocol"),
                cognitive_state.get("mode_confidence"),
                cognitive_state.get("degraded", False),
                len(chat_history),
            )
```

Also append the total output token count after the stream completes:

```python
            logger.info(f"response tokens: output={count_tokens(full_reply)} session={req.session_hash}")
```

---

### Task C-10 — Deeper levers (implement only after C-1..C-9 are verified)

These are the "deeper things" available at the LLM layer. Implement in this order, measuring after each.

**C-10a — Two-pass critique for high-stakes turns.**
When `recommended_mode == "contextual_coaching"` **and** `emotional_intensity != "low"`, run a cheap second pass: send the draft reply back to the *lite* model with `"You are the mentor's editor. Cut filler, remove any generic advice, make every action concrete and time-bound. Return only the edited reply."` Cost: one small call on maybe 15 % of turns. Quality gain is large. Gate it behind `settings.CRITIQUE_PASS_ENABLED: bool = False` so it can be switched off.

**C-10b — Few-shot anchoring in the static prefix.**
Append 2–3 short exemplar exchanges (bad reply → good reply) to the end of `BASE_PROMPT`. Because they sit in the **static** half of the prompt, they are prefix-cached and effectively free after the first call. This is the cheapest single quality upgrade available.

**C-10c — Explicit prefix-cache markers.**
The prompt is already split by `=== VOLATILE CONTEXT`, but nothing tells the provider. In `gemini_service.py`, split the system prompt into two content blocks and mark the first with `{"cache_control": {"type": "ephemeral"}}` (LiteLLM passes this through for supported providers). Verify with `response.usage.prompt_tokens_details.cached_tokens` in the log.

**C-10d — Retrieval quality over retrieval quantity.**
Replace the single-query vector lookup with query expansion: ask the lite model for 2 alternate phrasings of the user's message, run all 3 queries, and take the union of results above the distance threshold. Costs ~50 tokens, materially improves memory recall.

**C-10e — Response-level self-consistency check.**
Before saving, run a deterministic (non-LLM) check on the reply: reject/regenerate if it (a) contains an emoji, (b) opens with "That's a great", "I understand that", "It sounds like you're", or (c) exceeds `MAX_TOKENS * 0.95`. Log violations. This catches drift without any extra model call.

**C-10f — Per-turn evaluation harness.**
Add `tests/test_prompt_quality.py` with ~10 golden inputs (a vent, a direct question, a missed commitment, an excuse, small talk) and assert structural properties of the generated prompt — mode selected, packet present, history length, no emoji instruction leakage. Run it before/after any prompt change so quality regressions are caught mechanically.

---

# WORKSTREAM D — Daily Task & Calendar Hub

**Goal:** a real calendar (month grid + day view), working add-task flow, a close button, IST-correct dates.

### Task D-1 — Give `Modal` a real header with a close button

**File:** [frontend/src/components/ui/Modal.tsx](frontend/src/components/ui/Modal.tsx)
**ANCHOR:** `        role="dialog"`

Add optional `title` rendering plus a built-in ✕ so every consumer gets one:

```tsx
export interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title?: string;
  subtitle?: string;
  size?: 'sm' | 'md' | 'lg' | 'full';
  showCloseButton?: boolean;
  children: React.ReactNode;
  ariaLabel?: string;
}
```

Inside the `.modal-container` div, before `{children}`:

```tsx
        {(title || showCloseButton !== false) && (
          <div className="modal-header">
            <div className="modal-header-text">
              {title && <h2 className="modal-title">{title}</h2>}
              {subtitle && <p className="modal-subtitle">{subtitle}</p>}
            </div>
            <button
              type="button"
              className="modal-close-btn"
              onClick={onClose}
              aria-label="Close dialog"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>
        )}
```

**File:** [frontend/src/components/settings/SettingsDialog.tsx](frontend/src/components/settings/SettingsDialog.tsx)
Pass `showCloseButton={false}` so it keeps its bespoke header and does not render two ✕ buttons.

**File:** [frontend/src/styles/modal.css](frontend/src/styles/modal.css)
Append (do **not** remove any existing rule — see §13):

```css
.modal-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-5) var(--space-6) var(--space-3);
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}

.modal-header-text { min-width: 0; }

.modal-title {
  font-family: var(--font-display);
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--text-primary);
  margin: 0;
}

.modal-subtitle {
  font-size: var(--text-sm);
  color: var(--text-muted);
  margin: var(--space-1) 0 0;
}

.modal-close-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  border: none;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: background var(--dur-fast) var(--ease-out), color var(--dur-fast) var(--ease-out);
}

.modal-close-btn:hover {
  background: var(--bg-surface-hover);
  color: var(--text-primary);
}

.modal-close-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
```

**File:** [frontend/src/components/Calendar.tsx](frontend/src/components/Calendar.tsx)
**ANCHOR:** `<Modal isOpen={isOpen} onClose={onClose} size="lg" ariaLabel="Calendar and Daily Task Tracker">`

```tsx
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      size="lg"
      title="Daily Tasks & Calendar"
      subtitle="Mark what you actually did. Your mentor reads this, not your chat."
      ariaLabel="Calendar and Daily Task Tracker"
    >
```

And delete the now-duplicated `<h2 className="calendar-view-title">` / `<p className="calendar-view-subtitle">` block from `CalendarView` (ANCHOR: `Daily Task & Calendar Hub`).

---

### Task D-2 — Fix task creation (real error messages + correct schedule)

**File:** [frontend/src/components/Calendar.tsx](frontend/src/components/Calendar.tsx)
**ANCHOR:** `const handleCreateCommitment = async (e: React.FormEvent) => {`

Replace the whole function:

```tsx
  const handleCreateCommitment = async (e: React.FormEvent) => {
    e.preventDefault();
    const title = newTitle.trim();
    if (!title) return;

    setSubmittingTask(true);
    setError('');
    try {
      const scheduleJson =
        newKind === 'task'
          ? JSON.stringify({ freq: 'once' })
          : JSON.stringify({ freq: newHabitFreq, days: newHabitDays });

      const res = await fetch(`${API_BASE}/api/tracker/commitments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          title,
          description: newDescription.trim(),
          kind: newKind,
          schedule_json: scheduleJson,
          time_of_day: newTimeOfDay || '',
          start_date: selectedDate,
          goal_id: newGoalId ? Number(newGoalId) : undefined,
        }),
      });

      if (!res.ok) {
        const detail = await res.json().catch(() => null);
        throw new Error(detail?.detail || `Server returned ${res.status}`);
      }

      setNewTitle('');
      setNewDescription('');
      setNewTimeOfDay('');
      setNewGoalId('');
      setShowAddForm(false);
      setRefreshTick((t) => t + 1);
      onNotify?.({
        title: 'Added',
        desc: `${newKind === 'task' ? 'Task' : 'Habit'} "${title}" added to ${selectedDate}.`,
        type: 'success',
      });
    } catch (err) {
      const message = getErrorMessage(err, 'Could not create the commitment.');
      setError(message);
      onNotify?.({ title: 'Could not add', desc: message, type: 'error' });
    } finally {
      setSubmittingTask(false);
    }
  };
```

Add the two new pieces of state next to the existing form state:

```tsx
  const [newHabitFreq, setNewHabitFreq] = useState<'daily' | 'weekdays' | 'weekly'>('daily');
  const [newHabitDays, setNewHabitDays] = useState<number[]>([0, 1, 2, 3, 4, 5, 6]);
```

And render a repeat selector inside the add form (only when `newKind === 'habit'`), with options **Every day** (`daily`), **Weekdays only** (`weekdays`), **Specific days** (`weekly` + a 7-toggle row writing `newHabitDays`, Monday = 0).

---

### Task D-3 — Materialize the commitment on the day it was created for

**File:** [app/routers/tracker_router.py](app/routers/tracker_router.py)
**ANCHOR:** `        # Materialize for today
        tracker.materialize_day(req.user_id)`

```python
        # Materialize for the requested start day AND the current accountability day
        target_day = req.start_date or tracker.accountability_day()
        tracker.materialize_day(req.user_id, target_day)
        today_day = tracker.accountability_day()
        if today_day != target_day:
            tracker.materialize_day(req.user_id, today_day)

        return {"status": "ok", "id": new_id, "materialized_for": target_day}
```

Also default `schedule_json` per kind so a `task` is never silently turned into a daily habit:

**ANCHOR:** `    schedule_json: Optional[str] = '{"freq":"daily"}'`
```python
    schedule_json: Optional[str] = None
```

**ANCHOR:** `            schedule_json=req.schedule_json or '{"freq":"daily"}',`
```python
            schedule_json=req.schedule_json or (
                '{"freq":"once"}' if (req.kind or "habit") == "task" else '{"freq":"daily"}'
            ),
```

---

### Task D-4 — Add a month calendar view (default) alongside the day view

**File:** [frontend/src/components/Calendar.tsx](frontend/src/components/Calendar.tsx)

Add a third view mode. The existing `activeTab` becomes:

```tsx
  const [activeTab, setActiveTab] = useState<'month' | 'day' | 'scheduled'>('month');
```

Tab labels: **Calendar** / **Today** / **Reminders (n)**.

**New backend data source.** `GET /api/tracker/week` already exists but only returns 7 days. Add a month endpoint:

**File:** [app/routers/tracker_router.py](app/routers/tracker_router.py) — append:

```python
@router.get("/month")
async def get_month(user_id: int, year: Optional[int] = None, month: Optional[int] = None):
    """
    Returns per-day counts for a whole calendar month. Read-only aggregation:
    it does NOT materialize future days (that would create phantom instances).
    """
    try:
        today = date.fromisoformat(tracker.accountability_day())
        y = year or today.year
        m = month or today.month

        first = date(y, m, 1)
        last = date(y + (m == 12), (m % 12) + 1, 1) - timedelta(days=1)

        summary = store.summarize_range(user_id, first.isoformat(), last.isoformat())

        days = []
        cursor = first
        while cursor <= last:
            key = cursor.isoformat()
            counts = summary.get(key, {"total": 0, "done": 0, "pending": 0, "skipped": 0, "missed": 0, "unknown": 0})
            total = counts["total"]
            days.append({
                "date": key,
                "counts": counts,
                "completion_rate": round(counts["done"] / total, 2) if total else 0.0,
                "is_future": cursor > today,
            })
            cursor += timedelta(days=1)

        return {"user_id": user_id, "year": y, "month": m, "days": days}
    except Exception as e:
        logger.error(f"Error fetching month tracker for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
```

**File:** [app/accountability/store.py](app/accountability/store.py) — append:

```python
def summarize_range(user_id: int, start_date: str, end_date: str, db_path: Optional[str] = None) -> Dict[str, Dict[str, int]]:
    """One indexed query returning {due_date: {status counts}} for a date range."""
    result: Dict[str, Dict[str, int]] = {}
    try:
        with _get_conn(db_path) as conn:
            cur = conn.execute('''
                SELECT due_date, status, COUNT(*) AS n
                FROM commitment_instances
                WHERE user_id = ? AND due_date BETWEEN ? AND ?
                GROUP BY due_date, status
            ''', (user_id, start_date, end_date))
            for row in cur.fetchall():
                bucket = result.setdefault(row["due_date"], {
                    "total": 0, "done": 0, "pending": 0, "skipped": 0, "missed": 0, "unknown": 0
                })
                status_key = row["status"] if row["status"] in bucket else "unknown"
                bucket[status_key] += row["n"]
                bucket["total"] += row["n"]
    except Exception as e:
        logger.error(f"Error summarizing range for user {user_id}: {e}")
    return result
```

**Month grid component.** Render inside `CalendarView` when `activeTab === 'month'`:

- Header row: `‹  {Month YYYY}  ›` + a **Today** button.
- Weekday header: `Mon Tue Wed Thu Fri Sat Sun`.
- 6×7 grid of `<button className="cal-cell">` elements. Leading/trailing days from adjacent months get `cal-cell--outside`.
- Each cell shows the day number and a **completion ring**: apply a class based on `completion_rate` — `is-empty` (no items), `is-none` (0 %), `is-partial` (1–99 %), `is-full` (100 %), plus `has-missed` when `counts.missed > 0`.
- `is-today` gets an accent outline; `is-selected` gets a filled accent background.
- Clicking a cell sets `selectedDate` **and** switches `activeTab` to `'day'`.

> **Guardrail:** do not use `style={{ }}` for the ring. Use the class names above and drive the visuals from CSS (§13 caps inline styles at 8, currently 3).

**CSS.** Append to [frontend/src/styles/calendar.css](frontend/src/styles/calendar.css):

```css
/* ── Month Grid ── */
.cal-month {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.cal-month-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.cal-month-label {
  font-family: var(--font-display);
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--text-primary);
}

.cal-weekday-row,
.cal-grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: var(--space-1);
}

.cal-weekday {
  text-align: center;
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--text-muted);
  padding-bottom: var(--space-1);
}

.cal-cell {
  position: relative;
  aspect-ratio: 1 / 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: var(--text-sm);
  cursor: pointer;
  transition: background var(--dur-fast) var(--ease-out), border-color var(--dur-fast) var(--ease-out);
}

.cal-cell:hover { background: var(--bg-surface-hover); }
.cal-cell--outside { opacity: 0.28; cursor: default; }
.cal-cell.is-today { border-color: var(--accent); color: var(--text-primary); }
.cal-cell.is-selected { background: var(--accent); color: var(--text-inverse); }

.cal-cell-dot {
  width: 6px;
  height: 6px;
  border-radius: var(--radius-full);
  background: var(--border-strong);
}

.cal-cell.is-none    .cal-cell-dot { background: var(--rose-500); }
.cal-cell.is-partial .cal-cell-dot { background: var(--amber-400); }
.cal-cell.is-full    .cal-cell-dot { background: var(--green-500); }
.cal-cell.is-empty   .cal-cell-dot { background: transparent; }
.cal-cell.has-missed { border-color: var(--rose-600); }

@media (max-width: 600px) {
  .cal-cell { font-size: var(--text-xs); border-radius: var(--radius-sm); }
}
```

---

### Task D-5 — Fast marking without talking to the AI

The user explicitly wants to mark things at ~23:30–23:59 without a conversation. Optimise for that:

1. **Make the whole task row clickable** to toggle done, not just the small circle. Move the `onClick` to the row and keep the checkbox as a visual. Add `role="button"` and `tabIndex={0}` with an `onKeyDown` Enter/Space handler.
2. **Add a "Mark all done" action** in the day-summary row when `pendingItems.length > 0`. It should `POST` each pending instance sequentially and refresh once at the end.
3. **Add an end-of-day banner.** When the local IST hour is ≥ 22 and `counts.pending > 0`, render a banner at the top of the day view: *"{n} items still open. Close out your day before 11:59 PM."* Use class `calendar-closeout-banner`.
4. **Keyboard shortcut.** Register `Ctrl/Cmd + D` in [frontend/src/hooks/useHotkeys.ts](frontend/src/hooks/useHotkeys.ts) to open the Calendar dialog directly on the day view.

---

### Task D-6 — Collapse the duplicated fetch logic

**File:** [frontend/src/components/Calendar.tsx](frontend/src/components/Calendar.tsx)

`loadDayData` (ANCHOR: `const loadDayData = useCallback(async () => {`) and the inline `fetchCalendar` inside the `useEffect` (ANCHOR: `async function fetchCalendar() {`) are near-identical. Delete `fetchCalendar` and make the effect call `loadDayData()`:

```tsx
  useEffect(() => {
    void loadDayData();
  }, [loadDayData, refreshTick]);
```

Add `refreshTick` to `loadDayData`'s dependency array only if needed; otherwise keep it in the effect array as shown.

---

# WORKSTREAM E — Temporary mode & chat header

### Task E-1 — Make the timer icon a true toggle

**File:** [frontend/src/App.tsx](frontend/src/App.tsx)

Add a ref that remembers the session to return to, and a real toggle handler. Place next to the other refs:

```tsx
  const preTemporaryHashRef = useRef<string>('');
```

**ANCHOR:** `const handleNewTemporarySession = useCallback(() => {`

Add immediately after that callback:

```tsx
  const handleToggleTemporary = useCallback(() => {
    if (currentSessionHash === 'temporary') {
      const target = preTemporaryHashRef.current || sessions[0]?.session_hash || '';
      setTempHistory([]);
      streamApi.clear('temporary');
      if (target) {
        handleSwitchSession(target);
      } else {
        handleNewSession();
      }
      preTemporaryHashRef.current = '';
      return;
    }
    preTemporaryHashRef.current = currentSessionHash;
    handleNewTemporarySession();
  }, [currentSessionHash, sessions, streamApi, handleSwitchSession, handleNewSession, handleNewTemporarySession]);
```

**ANCHOR:** `onToggleTemporary={handleNewTemporarySession}`
→ `onToggleTemporary={handleToggleTemporary}`

**Acceptance:** click the timer icon → temporary mode on. Click it again → returns to the exact chat you were in, with its history intact.

---

### Task E-2 — Remove the "Temporary Mode" badge

**File:** [frontend/src/components/layout/ChatHeader.tsx](frontend/src/components/layout/ChatHeader.tsx)
**ANCHOR:**
```tsx
        {isTemporary && (
          <span className="temporary-badge">
            Temporary Mode
          </span>
        )}
```
Delete this block entirely.

Convey the state through the icon instead: the button already receives `is-active`. Strengthen that class in [frontend/src/styles/header.css](frontend/src/styles/header.css):

```css
.temp-chat-toggle-btn.is-active {
  background: var(--amber-500);
  color: var(--text-inverse);
  box-shadow: 0 0 0 3px rgba(217, 119, 6, 0.25);
}
```

Also delete the now-unused `.temporary-badge` rule from `header.css`.

---

### Task E-3 — Remove the header title dropdown

**File:** [frontend/src/components/layout/ChatHeader.tsx](frontend/src/components/layout/ChatHeader.tsx)

1. Delete the entire `{isTitleMenuOpen && ( <div className="dropdown-menu chat-header-title-dropdown" ... )}` block (**ANCHOR:** `chat-header-title-dropdown`).
2. Replace the `<button className="chat-header-title-btn">` with a non-interactive title, and drop the chevron SVG:

```tsx
        <div className="chat-header-title-container">
          <span className="chat-header-title-text">
            {isTemporary ? 'Temporary Chat' : sessionTitle || 'New Mentoring Session'}
          </span>
        </div>
```

3. Delete the now-unused `isTitleMenuOpen` state, `titleMenuRef`, and the outside-click `useEffect`.
4. Rename/delete are still reachable from the sidebar's per-session menu and the command palette (Ctrl+K), so `onRenameSession` / `onDeleteSession` props must remain in the interface but are no longer rendered here. **Do not** remove them from `ChatHeaderProps` — [shell.test.tsx](frontend/src/__tests__/shell.test.tsx) passes them.
5. Remove `.chat-header-chevron` and `.chat-header-title-dropdown` rules from `header.css`.

**Acceptance:** `npm run test` passes; no dropdown appears when clicking the chat title.

---

# WORKSTREAM F — True-black theme & chat surface

### Task F-1 — Repoint the dark palette to true black

**File:** [frontend/src/styles/tokens.css](frontend/src/styles/tokens.css)
**ANCHOR:** `[data-theme='dark'] {`

Replace **only** the `Surfaces & Backgrounds`, `Typography Colors`, and `Borders & Dividers` groups inside the dark block:

```css
  /* Surfaces & Backgrounds */
  --bg-app: #000000;
  --bg-sidebar: #000000;
  --bg-sidebar-hover: #0d0d0d;
  --bg-sidebar-active: #161616;
  --bg-elevated: #0a0a0a;
  --bg-surface: #0d0d0d;
  --bg-surface-hover: #161616;
  --bg-surface-active: #1e1e1e;
  --bg-input: #0a0a0a;
  --bg-bubble-user: #161616;
  --bg-bubble-ai: transparent;
  --bg-modal: #050505;
  --bg-card: rgba(255, 255, 255, 0.028);
  --bg-tooltip: #161616;

  /* Typography Colors */
  --text-primary: #f2f2f2;
  --text-secondary: #a8a8a8;
  --text-muted: #737373;
  --text-inverse: #000000;
  --text-link: #7aa7ff;

  /* Borders & Dividers */
  --border-subtle: rgba(255, 255, 255, 0.07);
  --border-medium: rgba(255, 255, 255, 0.12);
  --border-strong: rgba(255, 255, 255, 0.2);
  --border-focus: rgba(255, 255, 255, 0.28);
```

> Keep every other token in the block (shadows, scrollbars, legacy aliases) untouched — `--bg-obsidian`, `--bg-chat`, `--border-color` are aliases and will follow automatically.

**Acceptance:** [theme.test.tsx](frontend/src/__tests__/theme.test.tsx) still passes; the app background is `#000000`; sidebar and chat column read as one continuous black surface with only hairline separators.

---

### Task F-2 — Remove the "Mentor AI can make mistakes" disclaimer

**File:** [frontend/src/components/chat/Composer.tsx](frontend/src/components/chat/Composer.tsx)
**ANCHOR:**
```tsx
      {/* ── Disclaimer line underneath ── */}
      <div className="composer-disclaimer">
        Mentor AI can make mistakes. Verify important information.
      </div>
```
Delete the block.

**File:** [frontend/src/styles/composer.css](frontend/src/styles/composer.css)
Delete the `.composer-disclaimer` rule and reduce the composer's bottom padding by the reclaimed height so the layout does not gain dead space.

Check [frontend/src/__tests__/composer.test.tsx](frontend/src/__tests__/composer.test.tsx) for an assertion on that text; if present, remove that single assertion.

---

### Task F-3 — Chat message surface polish

**File:** [frontend/src/styles/message.css](frontend/src/styles/message.css)

Against a true-black background the current spacing reads as cramped. Apply:

- `.message-row` — vertical rhythm `padding: var(--space-6) 0;` and a `1px solid var(--border-subtle)` top border **only** between consecutive rows (`.message-row + .message-row`).
- `.user-message-container .message-bubble` — `background: var(--bg-bubble-user); border-radius: var(--radius-2xl); padding: var(--space-3) var(--space-4); max-width: 78%;` right-aligned.
- AI messages stay full-width with **no** bubble (`--bg-bubble-ai: transparent`), matching ChatGPT.
- Body copy: `font-size: var(--text-md); line-height: var(--leading-relaxed); color: var(--text-primary);`
- `.message-actions` — `opacity: 0` by default, `opacity: 1` on `.message-row:hover` and on `:focus-within`, with a `var(--dur-fast)` transition.

**File:** [frontend/src/styles/markdown.css](frontend/src/styles/markdown.css)

- Paragraph spacing `margin: 0 0 var(--space-4);`, last child `margin-bottom: 0`.
- `ul, ol` → `padding-left: var(--space-5); margin: var(--space-3) 0;`, `li + li { margin-top: var(--space-2); }`
- Inline `code` → `background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-xs); padding: 1px 5px; font-size: 0.9em;`
- `pre` → `background: var(--bg-elevated); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg);`
- `blockquote` → `border-left: 2px solid var(--accent); padding-left: var(--space-4); color: var(--text-secondary);`

Do not introduce hex literals — use tokens only.

---

# WORKSTREAM G — Settings dialog UI

### Task G-1 — Fix the dialog shell geometry

**File:** [frontend/src/styles/settings.css](frontend/src/styles/settings.css)
**ANCHOR:** `.settings-dialog-layout {`

The dialog currently has no explicit height, so the left rail and content pane collapse to content height and the panel jumps as you switch sections.

```css
.settings-dialog-layout {
  display: flex;
  width: 100%;
  height: min(680px, 82vh);
  min-height: 420px;
  overflow: hidden;
  background: var(--bg-modal);
  border-radius: var(--radius-xl);
}

.settings-dialog-sidebar {
  width: 232px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--border-subtle);
  background: var(--bg-sidebar);
  overflow-y: auto;
}

.settings-dialog-content {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.settings-dialog-body {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-2) var(--space-7) var(--space-8);
}
```

### Task G-2 — Section headers with descriptions

**File:** [frontend/src/components/settings/sections/*.tsx](frontend/src/components/settings/sections/)

Every section currently renders a bare `<h3 className="settings-section-title">`. Add a one-line description beneath each so the panel doesn't read as a wall of switches:

| Section | Description |
|---|---|
| General | Appearance, density, and chat behaviour. |
| Notifications | Push reminders, quiet hours, and check-in schedule. |
| Personalization | What the mentor knows about you and how it speaks. |
| Speech | Voice engine, persona, and automatic read-aloud. |
| Routines | Named mentoring modes you can launch from the sidebar. |
| Insights | Compliance, streaks, and cognitive profile. |
| Security | App lock and passcode. |

Render as `<p className="settings-section-subtitle">…</p>` (the class already exists at `settings.css:141`).

### Task G-3 — Field layout and grouping

**File:** [frontend/src/styles/settings.css](frontend/src/styles/settings.css)
**ANCHOR:** `.settings-field-row {`

```css
.settings-field-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-6);
  padding: var(--space-4) 0;
  border-bottom: 1px solid var(--border-subtle);
}

.settings-field-row:last-child { border-bottom: none; }

.settings-field-text { flex: 1; min-width: 0; }

.settings-field-label {
  display: block;
  font-size: var(--text-base);
  font-weight: 500;
  color: var(--text-primary);
}

.settings-field-desc {
  display: block;
  margin-top: 2px;
  font-size: var(--text-sm);
  line-height: var(--leading-snug);
  color: var(--text-muted);
}

.settings-field-control { flex-shrink: 0; }
```

### Task G-4 — Quiet-hours and notification schedule controls (missing feature)

`ACC_QUIET_HOURS`, `CHECKIN_WINDOW_START`, `CHECKIN_HARD_DEADLINE`, and `ACC_MAX_PROACTIVE_PER_DAY` exist in [settings.py](app/config/settings.py) but there is **no UI and no API** to change them. Add:

**Backend — NEW endpoints** in [app/main.py](app/main.py):

```python
@app.get("/api/settings/notifications")
async def get_notification_settings(user_id: int = 12345):
    return memory_manager.get_user_notification_prefs(user_id)


@app.put("/api/settings/notifications")
async def update_notification_settings(req: NotificationPrefsRequest):
    memory_manager.set_user_notification_prefs(req.user_id, req.model_dump(exclude={"user_id"}))
    return {"status": "ok"}
```

with a `user_notification_prefs` table (`user_id PK, quiet_start, quiet_end, max_per_day, checkin_deadline, push_enabled`) created in `memory_manager`'s schema block, and `notification_service.is_quiet_hours()` reading the per-user row with the `settings.*` values as fallback.

**Frontend** — extend `NotificationsSection` with:
- Quiet hours start/end (`<input type="time">`).
- Max proactive notifications per day (`<input type="number" min=1 max=10>`).
- Daily close-out deadline (`<input type="time">`, default `23:59`).
- A **Send test notification** button hitting a new `POST /api/tasks/test-push`.

---

# WORKSTREAM H — Autonomous mentor behaviour

**Goal:** if the user goes silent for days, the mentor escalates on its own — and its messages render correctly.

### Task H-1 — Fix the self-resetting inactivity clock

**File:** [app/scheduler/proactive_intervention_scheduler.py](app/scheduler/proactive_intervention_scheduler.py)
**ANCHOR:** `    sessions = memory_manager.get_user_sessions(user_id)`

The current code reads `sessions[0]["last_message_at"]`, which the AI's **own** proactive message updates. So after the first anti-ghosting message fires, the clock resets to zero and never fires again — exactly the "I ignored it for 5 days and heard nothing" symptom.

Replace the whole INTERVENTION 3 block with:

```python
    # ---------------------------------------------
    # INTERVENTION 3: Escalating Silence Intercept
    # ---------------------------------------------
    from app.accountability import store as acc_store

    last_user_at = acc_store.get_last_user_message_at(user_id)
    if last_user_at:
        try:
            hours_silent = (now - last_user_at).total_seconds() / 3600.0
            days_silent = int(hours_silent // 24)

            tier = None
            if days_silent >= 7:
                tier = ("silence_t4", "You have not spoken to them in over a week.")
            elif days_silent >= 4:
                tier = ("silence_t3", f"They have been silent for {days_silent} days.")
            elif days_silent >= 2:
                tier = ("silence_t2", f"They have been silent for {days_silent} days.")
            elif hours_silent >= 30:
                tier = ("silence_t1", "They have been silent for more than a day.")

            if tier and not memory_manager.has_intervention_fired_today(user_id, tier[0]):
                packet = ""
                try:
                    from app.accountability.engine import compute_state
                    from app.accountability.context_packet import build_state_packet
                    packet = build_state_packet(user_id, compute_state(user_id))
                except Exception:
                    pass

                prompt = (
                    "You are their long-term personal mentor and you are responsible for their progress.\n"
                    f"{tier[1]} Do not greet them. Do not ask how they have been.\n"
                    "Open by naming the silence and what it is costing them, using the concrete facts below. "
                    "Reference at least one specific commitment, streak, or goal by name. "
                    "End with one direct demand for a status report on a named item. "
                    "3-5 sentences. Zero emojis. Zero pleasantries.\n\n"
                    f"{packet}"
                )
                msg = await llm_router.get_response(
                    "Execute silence intercept.", prompt, chat_history=chat_history
                )
                memory_manager.add_chat_message(
                    session_hash, "ai", msg, message_kind="proactive", proactive_type=tier[0]
                )
                memory_manager.log_proactive_intervention(user_id, tier[0], msg)
                await send_push(
                    user_id, "Your mentor is waiting", msg[:160],
                    tag=tier[0], task_service=task_service, respect_quiet_hours=True
                )
        except Exception as e:
            logger.error(f"Error in silence intercept: {e}")
```

**Verify** that `app/accountability/store.py` exports `get_last_user_message_at(user_id)` returning a `datetime`. It is already imported by `app/main.py`; if it returns a string, parse it here.

---

### Task H-2 — Escalate the *tone* with the length of the silence

**File:** [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py)
**ANCHOR:** `    if temporal_context:`

When the user finally does come back after days of silence, the system prompt must tell the model to open by addressing that. Add immediately after the temporal block:

```python
    try:
        from app.accountability import store as acc_store
        last_user_at = acc_store.get_last_user_message_at(user_id)
        if last_user_at:
            gap_hours = (datetime.now() - last_user_at).total_seconds() / 3600.0
            if gap_hours >= 168:
                volatile_parts.append(
                    "[RE-ENTRY: 7+ DAYS SILENT] They vanished for over a week. Open by naming the gap plainly "
                    "and what was left unfinished. Do not scold for a whole paragraph — one line, then re-establish "
                    "one concrete commitment for today."
                )
            elif gap_hours >= 72:
                volatile_parts.append(
                    "[RE-ENTRY: 3+ DAYS SILENT] Acknowledge the gap in your first sentence, ask what actually "
                    "happened, and get one concrete commitment before the conversation drifts."
                )
            elif gap_hours >= 30:
                volatile_parts.append(
                    "[RE-ENTRY: 1+ DAY SILENT] Note the gap in passing, then go straight to the open commitments."
                )
    except Exception:
        pass
```

Add `from datetime import datetime` to the imports of `dynamic_prompt.py`.

---

### Task H-3 — Unify the message role written by schedulers

Every scheduler must write role `"ai"`. The frontend's `MessageItem` special-cases `msg.role === 'ai'` for badge parsing and `msg.role === 'user'` for the user bubble; rows written as `"assistant"` skip the badge-stripping path and leak raw `[TAG]` text into the UI.

| File | ANCHOR | Change |
|---|---|---|
| [app/scheduler/accountability_scheduler.py](app/scheduler/accountability_scheduler.py) | `memory_manager.add_chat_message(session_hash, "assistant", msg_content)` | `"assistant"` → `"ai"` |
| [app/scheduler/task_scheduler.py](app/scheduler/task_scheduler.py) | `session_hash, \n                "assistant", ` | `"assistant"` → `"ai"` |

Add a one-off data repair in `memory_manager`'s schema/migration block:

```python
            try:
                conn.execute("UPDATE chat_messages SET role = 'ai' WHERE role = 'assistant'")
            except Exception as e:
                logger.error(f"role normalisation failed: {e}")
```

---

### Task H-4 — Replace inline `[TAG]` prefixes with real metadata

Stripping tags with string matching in the UI is brittle — the badge map in [MessageItem.tsx](frontend/src/components/chat/MessageItem.tsx#L50-L65) knows `[PROACTIVE MENTOR BRIEFING]` but schedulers emit `[DAILY MENTOR BRIEFING]` and `[OVERDUE_INSTANCE]`, so those leak verbatim into the chat.

1. **Schema.** In `memory_manager`, add two columns to `chat_messages`:
   ```python
   ALTER TABLE chat_messages ADD COLUMN message_kind TEXT DEFAULT 'chat'   -- chat | proactive
   ALTER TABLE chat_messages ADD COLUMN proactive_type TEXT DEFAULT ''
   ```
   (guarded by the same `PRAGMA table_info` pattern used in Task A-1).

2. **`add_chat_message`** gains `message_kind: str = "chat"` and `proactive_type: str = ""` keyword params and persists them.

3. **All schedulers** stop prefixing the content with `[TAG]` and instead pass `message_kind="proactive", proactive_type="<type>"`. Store the clean message text.

4. **`get_session_history` / `get_message_by_id`** return both fields.

5. **Frontend** — extend `Message` in [frontend/src/types/index.ts](frontend/src/types/index.ts):
   ```ts
   message_kind?: 'chat' | 'proactive';
   proactive_type?: string;
   is_proactive?: boolean;
   ```
   In `MessageItem`, replace the four hard-coded `startsWith('[...]')` branches with a lookup table keyed on `proactive_type`, and keep the string-prefix stripping only as a legacy fallback for old rows:
   ```ts
   const PROACTIVE_LABELS: Record<string, string> = {
     daily_briefing: 'DAILY BRIEFING',
     midday_check: 'DIRECTIVE CHECK',
     silence_t1: 'CHECK-IN',
     silence_t2: 'SILENCE INTERCEPT',
     silence_t3: 'SILENCE INTERCEPT',
     silence_t4: 'ESCALATION',
     emotional_followup: 'EMOTIONAL CHECK-IN',
     overdue_instance: 'OVERDUE',
     repeated_failure: 'PATTERN ALERT',
     deadline_approaching: 'DEADLINE',
   };
   ```
   Also add a regex safety net that strips any leading `[UPPERCASE_TAG]` from `displayContent` regardless of whether it is in the map.

---

### Task H-5 — Improve the daily check-in copy

The user says the current check-in text is *"good, just make it a little better"*.

**File:** [app/services/checkin_service.py](app/services/checkin_service.py) (or wherever the nudge copy is generated — search for `missed check-in` / `24 hours`).

Rules for the rewrite:
- Never open with a greeting.
- Always name at least one concrete item from the accountability state (a commitment title, a streak count, or a goal).
- Ask exactly **one** question, and make it answerable in one line.
- Include the deadline explicitly: *"You have until 11:59 PM."*
- Never say "excuses" or "acknowledge the gap" — that phrasing is the mentor's *instruction*, not its *voice*. It must not leak into the output.

Template shape (fill from the state packet, no LLM call needed for tiers 2–3):

```
Day {n} of your {habit} streak is still open, and {task} from yesterday is unresolved.
What did you actually finish today? You have until 11:59 PM to close it out.
```

For severity-1 events keep the LLM path but pass the packet plus the explicit constraint: `"Name one specific item. One question. Under 4 sentences."`

---

# WORKSTREAM I — Indian Standard Time everywhere

### Task I-1 — Make `tz.py` actually return IST

**File:** [app/utils/tz.py](app/utils/tz.py)

`IST_OFFSET` is declared and then never used; all three helpers return system-local time. Replace the whole file:

```python
"""
app/utils/tz.py — All server-side date/time logic runs in Asia/Kolkata (IST, UTC+05:30).
Nothing in this codebase may call datetime.now() directly; use these helpers.
"""
from datetime import datetime, date, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def now_ist() -> datetime:
    """Current wall-clock time in IST (timezone-aware)."""
    return datetime.now(IST)


def now_ist_naive() -> datetime:
    """Current IST time as a naive datetime, for comparison with naive DB timestamps."""
    return datetime.now(IST).replace(tzinfo=None)


def today_ist() -> date:
    """Current calendar date in IST."""
    return now_ist().date()


def now_iso() -> str:
    """Current IST timestamp, ISO-8601 with offset."""
    return now_ist().isoformat()


def to_ist(dt: datetime) -> datetime:
    """Converts any datetime to IST. Naive inputs are assumed to already be IST."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)
```

> **Care:** SQLite `CURRENT_TIMESTAMP` writes **UTC** naive strings. Anything comparing a `CURRENT_TIMESTAMP` value against `now_ist()` will be off by 5 h 30 m. Where such comparisons exist, use `now_ist_naive()` **only** if the stored value was written by application code; if it was written by `CURRENT_TIMESTAMP`, convert the stored value from UTC first.

### Task I-2 — Replace every direct `datetime.now()` in scheduling/accountability code

Run: `grep -rn "datetime.now()" app/` and replace with `now_ist_naive()` (import from `app.utils.tz`) in **all** of:

- [app/accountability/tracker.py](app/accountability/tracker.py) — `accountability_day()`, `close_expired_instances`, `record_status`
- [app/accountability/engine.py](app/accountability/engine.py) — `compute_state`
- [app/accountability/events.py](app/accountability/events.py)
- [app/scheduler/accountability_scheduler.py](app/scheduler/accountability_scheduler.py) — `is_quiet_hours`, `process_accountability_tick`
- [app/scheduler/proactive_intervention_scheduler.py](app/scheduler/proactive_intervention_scheduler.py)
- [app/services/notification_service.py](app/services/notification_service.py) (already uses `now_ist`)
- [app/utils/temporal_context.py](app/utils/temporal_context.py)

**Do not** change `datetime.now()` calls inside tests that inject a fixed `now_ist=` parameter — those are already deterministic.

### Task I-3 — Expose the accountability day to the frontend

The frontend computes "today" from the **browser's** clock ([Calendar.tsx](frontend/src/components/Calendar.tsx#L56-L63)). If the browser is in a different zone, or it is 00:30 IST (before the 02:00 rollover), the day shown will not match what the backend tracks.

**Backend** — add to [app/routers/tracker_router.py](app/routers/tracker_router.py):

```python
@router.get("/today")
async def get_today():
    """Single source of truth for 'what day is it' — IST with 02:00 rollover applied."""
    now = now_ist()
    return {
        "accountability_day": tracker.accountability_day(),
        "calendar_date": today_ist().isoformat(),
        "server_time": now.strftime("%H:%M"),
        "timezone": "Asia/Kolkata",
        "rollover_hour": tracker.ACC_DAY_ROLLOVER_HOUR,
    }
```

**Frontend** — **NEW FILE:** `frontend/src/utils/istDate.ts`

```ts
/** All user-facing dates render in IST regardless of device timezone. */
const IST_TZ = 'Asia/Kolkata';

export function istTodayStr(): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: IST_TZ,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
}

export function istNowParts(): { hour: number; minute: number } {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: IST_TZ,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(new Date());
  const get = (t: string) => Number(parts.find((p) => p.type === t)?.value ?? 0);
  return { hour: get('hour'), minute: get('minute') };
}

export function formatIstDate(dateStr: string, opts: Intl.DateTimeFormatOptions): string {
  return new Date(`${dateStr}T12:00:00+05:30`).toLocaleDateString('en-IN', { timeZone: IST_TZ, ...opts });
}

export function addDays(dateStr: string, delta: number): string {
  const d = new Date(`${dateStr}T12:00:00+05:30`);
  d.setDate(d.getDate() + delta);
  return istFormatKey(d);
}

function istFormatKey(d: Date): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: IST_TZ, year: 'numeric', month: '2-digit', day: '2-digit',
  }).format(d);
}
```

Replace **every** date helper in `Calendar.tsx` (`getTodayStr`, the `d.toISOString().split('T')[0]` arrow-button logic, `formatSelectedDateHeader`, the `dateStrip` builder) with these functions.

> `d.toISOString().split('T')[0]` is a real off-by-one bug for IST users: `toISOString()` converts to UTC, so any local time before 05:30 IST yields the **previous** day.

**File:** [frontend/src/utils/dateGrouping.ts](frontend/src/utils/dateGrouping.ts) — switch the Today/Yesterday boundaries to `istTodayStr()`.

### Task I-4 — Show IST in the UI

Add a small `IST` suffix next to times in the Life Ticker hero and the day header so the user can trust it at a glance. Class: `.ticker-tz-tag`, styled as a muted uppercase pill.

---

# WORKSTREAM J — Microphone permission & misc

### Task J-1 — Stop the repeated microphone prompt

Root cause: `API_BASE` falls back to `''` for any non-localhost hostname, meaning the app is being opened over plain `http://<lan-ip>:5173`. Browsers treat non-`localhost` HTTP origins as **insecure** and never persist a `getUserMedia` grant there — so it re-prompts on every reload. iOS Safari is stricter still: on an insecure origin it re-prompts every single time, and `navigator.mediaDevices` may be `undefined` entirely.

**Fix (required, production):** this is solved by **Workstream M** — the app is served from `https://mentor.example.com` behind Apache with a Let's Encrypt certificate. Once the phone loads the app from that origin (and especially from the installed PWA), iOS remembers the microphone grant. There is no client-side workaround for an insecure origin; do not try to build one.

**Fix (required, LAN dev only):** if you also want the phone to hit the Windows dev server directly, Vite must serve HTTPS.

**File:** [frontend/vite.config.ts](frontend/vite.config.ts)

```ts
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import basicSsl from '@vitejs/plugin-basic-ssl';

export default defineConfig({
  plugins: [react(), basicSsl()],
  server: {
    host: true,
    port: 5173,
    https: true,
  },
});
```

Add `@vitejs/plugin-basic-ssl` to `devDependencies`.

> A `basic-ssl` self-signed certificate is enough for desktop Chrome after you accept the warning. It is **not** enough for the iPhone: iOS will still block service-worker registration and Web Push, and speech/mic behaviour is inconsistent. Test on the phone against the real domain from Workstream M.

**File:** [frontend/src/config.ts](frontend/src/config.ts) — already replaced in **Task M-1** (env-driven, protocol-following). Do not write a second version of this file.

**Fix (defensive):** reuse a single `MediaStream` for the session instead of stopping its tracks after every recording, and fail loudly on an insecure context.

**File:** [frontend/src/App.tsx](frontend/src/App.tsx)
**ANCHOR:** `const stream = await navigator.mediaDevices.getUserMedia({ audio: true });`

```tsx
  const micStreamRef = useRef<MediaStream | null>(null);

  const getMicStream = useCallback(async (): Promise<MediaStream> => {
    if (micStreamRef.current && micStreamRef.current.active) {
      return micStreamRef.current;
    }
    if (!window.isSecureContext) {
      pushToast('Microphone needs a secure connection (https). Open the app over HTTPS.', 'error');
      throw new Error('insecure context');
    }
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    micStreamRef.current = stream;
    return stream;
  }, [pushToast]);
```

Use `const stream = await getMicStream();` in `startRecording`, and **stop calling `stream.getTracks().forEach(t => t.stop())`** in `recorder.onstop` (that release is what forces the next prompt). Instead release the tracks only in the unmount cleanup effect.

Also replace the three `alert(...)` calls in the recording flow with `pushToast(...)`.

### Task J-2 — Remove the sidebar "switch to temporary chat" dropdown entry

The user asked for no temporary-chat dropdown anywhere. **File:** [frontend/src/components/layout/Sidebar.tsx](frontend/src/components/layout/Sidebar.tsx) — keep the dedicated `.temp-chat-btn` button (that is fine) but remove any dropdown item that duplicates it. Verify against [sidebar.test.tsx](frontend/src/__tests__/sidebar.test.tsx) before deleting; `onNewTemporarySession` is asserted there and must remain a prop.

---

# WORKSTREAM K — Gaps found during the audit (not user-reported)

These are real defects/omissions discovered while tracing the reported issues.

### Task K-1 — Database path is relative (data-loss class bug)

`store.DB_PATH = "app/db/memories.db"` and `MemoryManager(db_path="app/db/memories.db")` are **relative to the process CWD**. Launching uvicorn from any other directory silently creates a second, empty DB — all history appears to vanish.

**NEW FILE:** `app/config/paths.py`

```python
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DB_DIR = PROJECT_ROOT / "app" / "db"
DB_PATH = str(DB_DIR / "memories.db")
DB_DIR.mkdir(parents=True, exist_ok=True)
```

Replace the literal in:
- [app/accountability/store.py](app/accountability/store.py#L16)
- [app/memory/memory_manager.py](app/memory/memory_manager.py#L15)
- [app/accountability/cron_migration.py](app/accountability/cron_migration.py#L101)
- [app/utils/temporal_context.py](app/utils/temporal_context.py#L86)

Keep the `db_path: Optional[str] = None` override parameters intact — the test suite injects temp paths through them.

### Task K-2 — CORS allows every origin

**File:** [app/main.py](app/main.py)
**ANCHOR:** `    "*"
]`

`allow_origins` contains `"*"` **together with** `allow_credentials=True`. That combination is rejected by browsers and is an unnecessary exposure. Remove `"*"` and drive the list from an env var:

```python
allowed_origins = [
    "http://localhost:5173", "https://localhost:5173",
    "http://127.0.0.1:5173", "https://127.0.0.1:5173",
    "http://localhost:4173", "https://localhost:4173",
]
extra = getattr(settings, "EXTRA_CORS_ORIGINS", "")
allowed_origins += [o.strip() for o in extra.split(",") if o.strip()]
```

Add `EXTRA_CORS_ORIGINS: str = ""` to `Settings`.

### Task K-3 — Passcode is stored in plaintext localStorage with a hard-coded default

**File:** [frontend/src/context/SettingsContext.tsx](frontend/src/context/SettingsContext.tsx)
**ANCHOR:** `return localStorage.getItem('mentor_passcode') || '0808';`

The lock is client-side only and the default `'0808'` ships in the bundle. At minimum: store a SHA-256 hash via `crypto.subtle.digest` instead of the raw value, remove the hard-coded default, and force the user to set one on first enable. Note clearly in the Security section that this gates the UI only, not the API.

### Task K-4 — `/api/chat/stream` has no rate limiting or payload cap

Add a length guard on `ChatStreamRequest.message` (e.g. `Field(max_length=8000)`) and a simple per-session in-memory throttle (max 1 concurrent stream per `session_hash`) so a stuck client cannot fan out unbounded LLM calls.

### Task K-5 — Blocking DB/embedding calls on the event loop

**File:** [app/main.py](app/main.py)
**ANCHOR:** `            memory_manager.add_chat_message(req.session_hash, "user", req.message)`

The post-stream save path already uses `asyncio.to_thread`, but the **pre**-stream path does not: `add_chat_message`, `increment_interaction`, `format_memories_for_prompt`, `generate_dynamic_prompt` (which issues ~8 SQLite queries) all run synchronously inside the async handler. Wrap them:

```python
        if not is_temporary:
            await asyncio.to_thread(memory_manager.add_chat_message, req.session_hash, "user", req.message)
            await asyncio.to_thread(memory_manager.increment_interaction, req.user_id)

        memory_context = await asyncio.to_thread(format_memories_for_prompt, req.user_id, memory_manager)
```

and

```python
        full_prompt = await asyncio.to_thread(generate_dynamic_prompt, **prompt_kwargs)
```

### Task K-6 — SQLite has no WAL mode or busy timeout

Six background schedulers plus the request path all hit the same file. Without WAL, writes block reads and `database is locked` errors surface as failed saves.

In `MemoryManager._get_connection` and `store._get_conn`:

```python
    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA synchronous=NORMAL")
```

### Task K-7 — Missing UI surfaces

| Missing | Why it matters | Where to add |
|---|---|---|
| **Habit detail / edit / delete** | `PUT`/`DELETE /api/tracker/commitments/{id}` exist server-side but nothing in the UI calls them. A user can create a habit and never change or remove it. | Calendar day view — a ⋯ menu per task row |
| **Weekly review surface** | `app/services/weekly_review_service.py` and `app/services/reflection_agent.py` exist with no route and no UI | New Insights sub-tab |
| **Streak / compliance dashboard** | `engine.compute_state` produces streaks, compliance_7d, repeated_failures — never rendered | Insights section |
| **Goal management** | `/api/goals` CRUD exists; only a read-only `<select>` in the add-task form consumes it | Personalization section |
| **Check-in form** | [DailyCheckinCard.tsx](frontend/src/components/DailyCheckinCard.tsx) exists but is **not imported by `App.tsx`** — dead code. `POST /api/checkin` has no caller. | Mount it in the Calendar day view when the IST hour ≥ 20 |
| **Notification history** | No way to see what the mentor sent while the app was closed | Sidebar → "Mentor activity" |
| **Empty/loading/error states** | Several panels show a bare string | Standardise on a shared `<EmptyState />` |
| **Offline indicator** | A PWA with a service worker and no offline UI | AppShell banner |

> `DailyCheckinCard.tsx` also contains the only inline-style violation risk: `style={{ width: 'auto', display: 'inline-block', padding: '4px 8px', fontSize: '0.8rem' }}` at line 144. Move it to a CSS class before mounting the component (§13 budget).

---

# WORKSTREAM L — Cleanup

### Task L-1 — Delete dead code

After Workstream A-5, verify and remove:
- Any remaining unused `from pywebpush import ...` imports.
- `HIGH_INTENSITY_OVERRIDE` if unused after the C-2 rewrite (it is still referenced — keep it).
- The unused `loadDayData`/`fetchCalendar` duplicate (Task D-6).
- `.temporary-badge`, `.chat-header-chevron`, `.chat-header-title-dropdown`, `.composer-disclaimer` CSS rules.

Run `npm run lint` — it previously reported 4 errors; the count must not increase.

### Task L-2 — Update `README.md`

Document, in one short section each:
- The IST/rollover rule (`accountability_day`, 02:00).
- **Speech:** synthesis happens on the device via the Web Speech API; `Settings → Speech → Engine` switches between *Device voice* and the *Server voice* (`edge-tts`) fallback; on iPhone, better voices come from iOS Settings → Accessibility → Spoken Content → Voices. State plainly that speech only plays while the app is open, and that closed-app reminders are notifications.
- That the backend must be started from the repo root (or that `app/config/paths.py` now makes it CWD-independent).
- **Production deployment:** a pointer to Workstream M — Apache vhost, `mentor-api.service` with `--workers 1`, certbot, `scripts/deploy.sh`.
- That HTTPS is mandatory for the microphone, Web Push, and PWA install, and that iOS requires the app to be added to the Home Screen before it will deliver notifications.

> Remove any reference to `TTS_PROVIDER`, Kokoro, or `scripts/download_kokoro.py` — none of them exist in this design.

---

# WORKSTREAM M — Production deployment (VPS + Apache + HTTPS)

**Target:** one Linux VPS (Debian/Ubuntu) running Apache 2.4 as the public front door, serving the built React app as static files and reverse-proxying `/api` to uvicorn on `127.0.0.1:8000`. The phone (iPhone 15) uses it as an installed PWA over HTTPS.

**Do this workstream early — right after A and B.** Three things in this plan cannot be tested at all without it: microphone permission persistence (J-1), iOS Web Push (A), and PWA install. Device speech (B) works over HTTP on localhost but not on a plain-HTTP LAN/VPS origin, so the iPhone needs HTTPS before you can verify anything in Workstream B.

**Assumed names — substitute your own consistently:**

| Thing | Value used below |
|---|---|
| Domain | `mentor.example.com` |
| App checkout | `/opt/mentor-ai` |
| Static web root | `/var/www/mentor` |
| Service user | `mentor` |
| Backend bind | `127.0.0.1:8000` |

---

### Task M-1 — Build the frontend for a same-origin API

With Apache proxying `/api` on the same host and port, the frontend must call **relative** URLs. `config.ts` currently hard-codes `http://localhost:8000` for localhost and `''` for everything else, which happens to work but silently breaks the moment you use a LAN hostname in dev.

**File:** [frontend/src/config.ts](frontend/src/config.ts) — replace the whole file:

```ts
const host = window.location.hostname;
const isLocal = host === 'localhost' || host === '127.0.0.1';

/**
 * In production the app is served by Apache from the same origin as the API,
 * so an empty base means "same origin" and no CORS preflight ever happens.
 */
export const API_BASE =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  (isLocal ? `${window.location.protocol}//${host}:8000` : '');
```

**NEW FILE:** `frontend/.env.production`

```
VITE_API_BASE=
```

Build and stage:

```bash
cd /opt/mentor-ai/frontend
npm ci
npm run build          # tsc -b && vite build  -> frontend/dist
sudo rsync -a --delete dist/ /var/www/mentor/
sudo chown -R www-data:www-data /var/www/mentor
```

> `frontend/public/.htaccess`, `sw.js`, `manifest.json`, and `favicon.svg` are copied into `dist/` automatically by Vite. The existing `.htaccess` already contains the SPA rewrite and the correct cache headers, and it only takes effect if the vhost sets `AllowOverride All` (Task M-2 does).

---

### Task M-2 — Apache vhost

Enable the modules first:

```bash
sudo a2enmod ssl headers proxy proxy_http rewrite http2 deflate expires
```

**NEW FILE (on the server):** `/etc/apache2/sites-available/mentor.conf`

```apache
<VirtualHost *:80>
    ServerName mentor.example.com
    # certbot rewrites this; keep it so the phone never loads the app over plain HTTP.
    Redirect permanent / https://mentor.example.com/
</VirtualHost>

<IfModule mod_ssl.c>
<VirtualHost *:443>
    ServerName mentor.example.com
    DocumentRoot /var/www/mentor
    Protocols h2 http/1.1

    SSLEngine on
    SSLCertificateFile    /etc/letsencrypt/live/mentor.example.com/fullchain.pem
    SSLCertificateKeyFile /etc/letsencrypt/live/mentor.example.com/privkey.pem

    # ── Static SPA ──────────────────────────────────────────────
    <Directory /var/www/mentor>
        Options -Indexes +FollowSymLinks
        AllowOverride All
        Require all granted
    </Directory>

    # The service worker must be able to control the whole origin, and must never be cached.
    <FilesMatch "^(sw\.js|manifest\.json|index\.html)$">
        Header set Cache-Control "no-cache, no-store, must-revalidate"
        Header set Service-Worker-Allowed "/"
    </FilesMatch>

    # ── API reverse proxy ───────────────────────────────────────
    ProxyRequests Off
    ProxyPreserveHost On
    RequestHeader set X-Forwarded-Proto "https"

    # Server-Sent Events (/api/chat/stream) must not be compressed or buffered,
    # otherwise the reply appears all at once at the end of the turn.
    <LocationMatch "^/api/(chat/stream|audio)">
        SetEnv no-gzip 1
        SetEnv dont-vary 1
    </LocationMatch>

    # Order matters: the most specific ProxyPass must come first.
    ProxyPass        /api/   http://127.0.0.1:8000/api/   timeout=600 retry=0 flushpackets=on
    ProxyPassReverse /api/   http://127.0.0.1:8000/api/
    ProxyPass        /health http://127.0.0.1:8000/health retry=0
    ProxyPassReverse /health http://127.0.0.1:8000/health
    ProxyTimeout 600

    # Everything else is the static SPA, never the backend.
    ProxyPass / !

    ErrorLog  ${APACHE_LOG_DIR}/mentor-error.log
    CustomLog ${APACHE_LOG_DIR}/mentor-access.log combined
</VirtualHost>
</IfModule>
```

```bash
sudo a2ensite mentor
sudo a2dissite 000-default
sudo apachectl configtest
sudo systemctl reload apache2
```

Raise the top-level timeout so a long LLM turn is not cut off — in `/etc/apache2/apache2.conf`:

```apache
Timeout 600
```

**Acceptance:**
- `curl -s https://mentor.example.com/health` returns the backend health payload.
- `curl -N https://mentor.example.com/api/chat/stream -X POST -H 'Content-Type: application/json' -d '{"user_id":1,"session_hash":"main_chat_1","message":"hi"}'` prints tokens **incrementally**, not in one burst. If it bursts, `no-gzip` is not being applied.
- `https://mentor.example.com/` loads the app; a hard refresh on a deep link does not 404 (SPA rewrite works).

---

### Task M-3 — systemd unit for uvicorn

```bash
sudo adduser --system --group --home /opt/mentor-ai mentor   # if it does not exist
cd /opt/mentor-ai
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
sudo chown -R mentor:mentor /opt/mentor-ai
```

**NEW FILE (on the server):** `/etc/systemd/system/mentor-api.service`

```ini
[Unit]
Description=Mentor AI backend (FastAPI/uvicorn)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=mentor
Group=mentor
WorkingDirectory=/opt/mentor-ai
EnvironmentFile=/opt/mentor-ai/.env
# Every date/time decision is IST (Workstream I). Set it here too so log lines match.
Environment=TZ=Asia/Kolkata
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/mentor-ai/.venv/bin/uvicorn app.main:app \
    --host 127.0.0.1 --port 8000 --workers 1 \
    --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=3
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now mentor-api
sudo systemctl status mentor-api
journalctl -u mentor-api -f
```

> **`--workers 1` is mandatory, not a preference.** `app/main.py` starts **seven** in-process background schedulers in its startup hook (summarization, consolidation, task, routine, proactive intervention, accountability, check-in). Two workers means two of every scheduler — duplicate proactive messages, duplicate pushes, and two writers on one SQLite file. The in-process push dedupe dict in `notification_service.py` (Task A-3) is also per-process. If you ever need more throughput, run one worker and scale vertically.

> `WorkingDirectory=/opt/mentor-ai` is what currently keeps the relative `app/db/memories.db` and `app/db/chroma` paths working. Task K-1 removes that dependency; do it anyway.

Do **not** expose port 8000:

```bash
sudo ufw allow 80,443/tcp
sudo ufw deny 8000/tcp
sudo ufw enable
```

---

### Task M-4 — Real TLS (required for microphone, push, and PWA install)

```bash
sudo apt install certbot python3-certbot-apache
sudo certbot --apache -d mentor.example.com
sudo systemctl list-timers | grep certbot     # auto-renew is a systemd timer
```

Non-negotiable facts for the iPhone:

- A **self-signed certificate or a bare IP address will not do.** iOS will not persist a `getUserMedia` grant, will not register a service worker for push, and will not offer "Add to Home Screen" behaviour you can rely on.
- `getUserMedia`, `Notification`, `PushManager`, and installability all require a **secure context** with a publicly trusted certificate.
- Use a real (sub)domain pointed at the VPS. A free subdomain is fine; the cert must chain to a public root.

**Acceptance:** on the iPhone, `https://mentor.example.com` shows a padlock with no warning, and `window.isSecureContext` is `true` in Safari's console.

---

### Task M-5 — iOS PWA install requirements (needed for notifications)

iOS 16.4+ delivers Web Push **only to a web app that has been added to the Home Screen**, and the permission prompt must be triggered by a tap inside that installed app. The current manifest also only ships an SVG icon, which iOS ignores for the Home Screen.

1. **Add PNG icons** to `frontend/public/`: `apple-touch-icon.png` (180×180), `icon-192.png`, `icon-512.png`, `icon-512-maskable.png`.

2. **File:** [frontend/index.html](frontend/index.html) — add inside `<head>`, after the manifest link:

```html
    <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png" />
    <meta name="apple-mobile-web-app-capable" content="yes" />
    <meta name="mobile-web-app-capable" content="yes" />
    <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
    <meta name="apple-mobile-web-app-title" content="Mentor" />
    <meta name="theme-color" content="#000000" />
```

3. **File:** [frontend/public/manifest.json](frontend/public/manifest.json) — replace:

```json
{
  "name": "Mentor AI",
  "short_name": "Mentor",
  "start_url": "/",
  "scope": "/",
  "display": "standalone",
  "orientation": "portrait",
  "background_color": "#000000",
  "theme_color": "#000000",
  "icons": [
    { "src": "/icon-192.png", "sizes": "192x192", "type": "image/png" },
    { "src": "/icon-512.png", "sizes": "512x512", "type": "image/png" },
    { "src": "/icon-512-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
  ]
}
```

> `background_color: #000000` matches the true-black theme from Task F-1 so the launch screen does not flash white.

4. **Tell the user when they need to install.** **NEW FILE:** `frontend/src/utils/platform.ts`

```ts
export const isIOS = (): boolean =>
  /iP(hone|ad|od)/.test(navigator.userAgent) ||
  (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

export const isStandalone = (): boolean =>
  window.matchMedia('(display-mode: standalone)').matches ||
  (window.navigator as unknown as { standalone?: boolean }).standalone === true;
```

**File:** [frontend/src/components/settings/sections/NotificationsSection.tsx](frontend/src/components/settings/sections/NotificationsSection.tsx) — render above the push toggle:

```tsx
      {isIOS() && !isStandalone() && (
        <p className="settings-callout">
          On iPhone, notifications only work once Mentor is installed. Tap Share, then
          “Add to Home Screen”, open it from there, and enable notifications again.
        </p>
      )}
```

Add `.settings-callout` to `settings.css` (bordered, `--amber-500` left rule, `--text-secondary` copy). Do not use an inline style.

**Acceptance:** install to Home Screen → open from the icon → enable notifications → trigger a proactive event → exactly one banner arrives with the app closed.

---

### Task M-6 — Production `.env`

**File:** `/opt/mentor-ai/.env` (not committed). Beyond the keys already in [.env.example](.env.example), add:

```
# Origin lockdown (Task K-2). Same-origin proxying means this is only needed if you
# ever serve the frontend from a different host.
EXTRA_CORS_ORIGINS=https://mentor.example.com

# Web Push identity — must be a mailto: you control, or Apple/Google may drop pushes.
VAPID_SUBJECT=mailto:you@example.com

# Speech needs no server configuration at all: the device engine is the default,
# and the edge-tts fallback voice is the DEFAULT_TTS_VOICE constant in app/main.py (Task B-6).

# Sampling (Task C-3)
TEMPERATURE=0.65
TOP_P=0.9
MAX_TOKENS=900
HISTORY_TOKEN_BUDGET=6000
REASONING_EFFORT=low
```

Update [.env.example](.env.example) with the same keys (placeholder values), and:

```bash
sudo chmod 600 /opt/mentor-ai/.env
sudo chown mentor:mentor /opt/mentor-ai/.env
```

> Drop `TTS_PROVIDER`/`KOKORO_*` from the plan's earlier draft — there is no Kokoro any more.

---

### Task M-7 — Data durability on the VPS

Both data stores are currently **relative** paths, which is a data-loss bug the moment systemd's `WorkingDirectory` changes:

- `app/accountability/store.py` → `DB_PATH = "app/db/memories.db"`
- `app/memory/memory_manager.py` → same default
- `app/memory/vector_store.py` → `persist_directory="app/db/chroma"`

Task **K-1** fixes the SQLite paths; extend it to `vector_store.py` as well:

```python
from app.config.paths import PROJECT_ROOT

    def __init__(self, persist_directory: Optional[str] = None):
        self.persist_directory = persist_directory or str(PROJECT_ROOT / "app" / "db" / "chroma")
```

Then:

1. **WAL is not optional here** (Task K-6). Seven schedulers plus the request path share one file; without WAL you will see `database is locked` under normal use.
2. **Nightly backup.** `sudo crontab -e`:
   ```
   30 3 * * * /usr/bin/sqlite3 /opt/mentor-ai/app/db/memories.db ".backup '/opt/mentor-ai/backups/memories-$(date +\%F).db'" && find /opt/mentor-ai/backups -name 'memories-*.db' -mtime +14 -delete
   ```
   `mkdir -p /opt/mentor-ai/backups && chown mentor:mentor /opt/mentor-ai/backups` first. Use `.backup`, never `cp` — copying a live WAL database produces a corrupt file.
3. **RAM.** `sentence-transformers` pulls in torch and loads an embedding model; expect ~1.2–1.8 GB resident. Give the VPS **≥ 2 GB RAM** and add 2 GB of swap:
   ```bash
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```
   Moving TTS to the device (Workstream B) is what keeps this within reach on a small box — a server TTS model would have needed another ~500 MB.
4. Apache (`www-data`) needs **no** write access to `/opt/mentor-ai`. Only `/var/www/mentor` is served.

---

### Task M-8 — Deploy script and log hygiene

**NEW FILE:** `scripts/deploy.sh`

```bash
#!/usr/bin/env bash
# Redeploy Mentor AI on the VPS. Run as a user with sudo rights.
set -euo pipefail

APP_DIR=${APP_DIR:-/opt/mentor-ai}
WEB_DIR=${WEB_DIR:-/var/www/mentor}

cd "$APP_DIR"
git pull --ff-only
"$APP_DIR/.venv/bin/pip" install -q -r requirements.txt

cd "$APP_DIR/frontend"
npm ci --silent
npm run build

sudo rsync -a --delete "$APP_DIR/frontend/dist/" "$WEB_DIR/"
sudo chown -R www-data:www-data "$WEB_DIR"

sudo systemctl restart mentor-api
sleep 3
curl -fsS http://127.0.0.1:8000/health >/dev/null && echo "deploy ok"
```

`chmod +x scripts/deploy.sh`.

Log hygiene:
- Backend logs go to the journal. Cap them: `sudo mkdir -p /etc/systemd/journald.conf.d` and add `SystemMaxUse=200M`.
- Apache logs rotate via the packaged logrotate config; leave it alone.
- After Task C-9 the backend logs one token-attribution line per turn. That is deliberate — it is the only way to diagnose reply-quality regressions in production. Do not raise the log level to hide it.

**Acceptance:** `bash scripts/deploy.sh` finishes with `deploy ok`, and the phone picks up the new build after one reload (because `index.html` and `sw.js` are `no-store`).

---

## 13. Guardrails — do not break these

| Guardrail | Enforced by | Rule |
|---|---|---|
| Modal CSS contract | [css-contract.test.ts](frontend/src/__tests__/css-contract.test.ts) | `modal.css` must keep the literals `.modal-backdrop-scrim`, `position: fixed`, `z-index: var(--z-modal)`, `.modal-container`, `.modal--sm`, `.modal--md`, `.modal--lg`, `.modal--full` |
| Audit wizard CSS | same file | `modal.css` must keep all 12 `.audit-*` / `.friction-*` / `.goal-input-field` / `.tab-label` classes |
| No hex in TSX | [no-inline-styles.test.ts](frontend/src/__tests__/no-inline-styles.test.ts) | zero `#rrggbb` literals in any `.tsx` — use CSS custom properties |
| Inline style budget | same file | total `style={{` across `.tsx` ≤ **8** (currently 3: Calendar 1, DailyCheckinCard 1, LifeAuditWizard 1) |
| No JS hover styling | same file | no `onMouseOver={... style. ...}` / `onMouseOut={... style. ...}` |
| Calendar contract | [calendar.test.tsx](frontend/src/__tests__/calendar.test.tsx) | `CalendarView` and `CalendarDialog` must stay **named** exports of `components/Calendar`; `/api/tracker/day`, `/api/tasks/`, `/api/goals` must remain the fetch targets |
| Header props | [shell.test.tsx](frontend/src/__tests__/shell.test.tsx) | `ChatHeaderProps` must keep `onRenameSession`, `onDeleteSession`, `onToggleTemporary`, `isTemporary` |
| Settings labels | [settings.test.tsx](frontend/src/__tests__/settings.test.tsx) | the visible string `Notifications` must remain in the settings nav |
| Reliability contract | [tests/test_reliability.py](tests/test_reliability.py) | the system/AI may **never** record `status='done'`; only `recorded_by='user'` |
| Accountability day | [tests/test_tracker.py](tests/test_tracker.py) | `tracker.accountability_day()` remains the single decider of the active day |
| TTS helper exports | [smoke.test.ts](frontend/src/__tests__/smoke.test.ts) | `filterTextForTTS` and `detectSentences` must stay exported from `frontend/src/utils/audioPlayer.ts` at that exact path |
| Speech gesture rule | review | `speechSynthesis.speak()` and `Audio.play()` may only be reached after `primeOnce()` / `unlock()` has run inside a real user gesture. Never call either from a `useEffect` that runs on mount |
| No server TTS model | review | no `kokoro-onnx`, `piper-tts`, `soundfile`, `onnxruntime`, or torch-based TTS in `requirements.txt`; the VPS must not load a TTS model |
| Single backend worker | review | `mentor-api.service` runs uvicorn with `--workers 1`. Seven in-process schedulers and the push dedupe cache assume one process |
| SSE must not be buffered | review | the Apache vhost keeps `SetEnv no-gzip 1` on `^/api/(chat/stream|audio)` and `ProxyTimeout 600`; removing either makes replies arrive in one burst or truncate |

---

## 14. Execution order & checklist

Work top to bottom, **except that Workstream M runs third — right after A and B** — because the iPhone cannot exercise speech, the microphone, notifications, or PWA install without HTTPS. Tick each box only after the §1.3 verification commands pass.

```
[ ] A-1  push_subscriptions endpoint column + unique index
[ ] A-2  add_push_subscription upsert + remove_push_subscription
[ ] A-3  NEW app/services/notification_service.py
[ ] A-4  route all 4 schedulers through send_push
[ ] A-5  delete duplicated engine from daily_briefing_service.py
[ ] A-6  sw.js tag-based collapsing
[ ] A-7  sw.js cache-bust + update()
[ ] A-8  reuse existing pushManager subscription
        -> VERIFY: only ONE notification per event

[ ] B-1  speech settings model (engine/deviceVoiceURI/rate/pitch) + voice migration
[ ] B-2  NEW frontend/src/utils/speech.ts (DeviceSpeechEngine, ServerSpeechEngine, chunking, watchdog)
[ ] B-3  App.tsx: speechRef replaces audioPlayerRef; primeOnce on first gesture
[ ] B-4  rewrite SpeechSection (engine picker, device voices, rate/pitch, preview) + settings.css
[ ] B-5  make autoSpeakProactiveOnly functional (needs H-4)
[ ] B-6  server fallback hardening: AudioQueuePlayer.unlock/onError + /api/audio/tts validation + drop female-only filter
[ ] B-7  NEW frontend/src/__tests__/speech.test.ts
        -> VERIFY ON THE IPHONE: Preview speaks; auto-speak reads the reply as it streams

[ ] M-1  config.ts same-origin API + frontend/.env.production + build to /var/www/mentor
[ ] M-2  Apache vhost (static SPA + /api proxy + no-gzip SSE + Timeout 600)
[ ] M-3  mentor-api.service (uvicorn --workers 1, TZ=Asia/Kolkata) + ufw
[ ] M-4  certbot TLS on a real domain
[ ] M-5  iOS PWA: PNG icons, apple-touch-icon, manifest rewrite, install hint
[ ] M-6  production .env (EXTRA_CORS_ORIGINS, VAPID_SUBJECT, sampling)
[ ] M-7  absolute DB + chroma paths, WAL, nightly .backup, swap
[ ] M-8  scripts/deploy.sh + journald cap
        -> VERIFY: padlock on the phone; streaming is incremental; installed PWA gets one push

[ ] C-1  rewrite BASE_PROMPT
[ ] C-2  rewrite MODE_INSTRUCTIONS
[ ] C-3  temperature/top_p/max_tokens/reasoning_effort plumbing
[ ] C-4  analyzer: json_object mode + tolerant parser + heuristic fallback
[ ] C-5  stream the real internal_thought
[ ] C-6  HISTORY_TOKEN_BUDGET 2500 -> 6000 + min-turns floor
[ ] C-7  semantic memory relevance threshold
[ ] C-8  raise instead of returning canned apologies
[ ] C-9  quality observability logging
        -> VERIFY: send 5 varied messages, read the new log line each time
[ ] C-10 deeper levers (a..f), one at a time, measuring after each

[ ] D-1  Modal header + close button; Calendar title moved into it
[ ] D-2  fix create-commitment errors + schedule_json per kind
[ ] D-3  materialize on start_date; kind-aware backend default
[ ] D-4  month grid view (default tab) + /api/tracker/month + summarize_range
[ ] D-5  row-click toggle, mark-all-done, closeout banner, Ctrl+D
[ ] D-6  collapse duplicated fetch logic

[ ] E-1  real temporary-mode toggle
[ ] E-2  remove Temporary Mode badge
[ ] E-3  remove header title dropdown

[ ] F-1  true-black dark palette
[ ] F-2  remove composer disclaimer
[ ] F-3  message + markdown surface polish

[ ] G-1  settings dialog geometry
[ ] G-2  section descriptions
[ ] G-3  field row layout
[ ] G-4  quiet hours / schedule settings (API + UI)

[ ] H-1  fix self-resetting inactivity clock; tiered silence intercept
[ ] H-2  re-entry instructions in the system prompt
[ ] H-3  unify scheduler message role to "ai"
[ ] H-4  message_kind / proactive_type metadata + badge map
[ ] H-5  better check-in copy

[ ] I-1  tz.py returns real IST
[ ] I-2  replace every datetime.now() in scheduling code
[ ] I-3  /api/tracker/today + frontend istDate.ts
[ ] I-4  IST tag in the UI

[ ] J-1  persistent mic stream + secure-context guard (HTTPS itself comes from M-2/M-4)
[ ] J-2  remove duplicate temp-chat dropdown entry

[ ] K-1  absolute DB path
[ ] K-2  CORS lockdown
[ ] K-3  passcode hashing
[ ] K-4  chat stream limits
[ ] K-5  move blocking calls off the event loop
[ ] K-6  SQLite WAL + busy_timeout
[ ] K-7  missing UI surfaces (pick in the listed order)

[ ] L-1  dead code cleanup
[ ] L-2  README updates
```

> Workstream M is listed after B above on purpose. The document itself keeps it at the end (after L) so the code-only workstreams read contiguously.

---

## 15. Manual acceptance script (run once, at the end)

Run steps 1–6 and 17–22 **on the iPhone 15, against the HTTPS domain, from the app installed on the Home Screen.** Desktop Chrome will pass things iOS Safari fails.

1. `bash scripts/deploy.sh` on the VPS → `deploy ok`. Open `https://mentor.example.com` on the phone → padlock, no warning. Add to Home Screen and reopen from the icon.
2. Settings → Notifications → enable push. Force-quit and reopen the app **3 times**, re-enabling each time.
   → `SELECT COUNT(*) FROM push_subscriptions` must be **1**.
3. Trigger a proactive event with the app **closed**. → exactly **one** banner appears; tapping it opens the app.
4. Settings → Speech → Engine is **Device voice**; the dropdown lists real iOS voices → pick one → **Preview** speaks within a second, with no network request in the log (`/api/audio/tts` must stay untouched).
5. Enable **Auto-speak**. Send a message. → the reply is spoken sentence by sentence as it streams, with no gaps or truncated endings. Swipe the app away mid-sentence → speech stops immediately and does not resume when you return.
6. Send: *"I keep saying I'll study system design and I never do. What do I do?"*
   → reply is 3–6 sentences, references a real goal/streak by name, gives one concrete time-boxed action, contains no emoji and no "That's a great question".
7. Open the Calendar. → **month grid** is the default view, current IST date is outlined.
8. Click a past date → day view. Click today → add a **Single Task** → it appears immediately under Pending.
9. Add a **Recurring Daily Habit** → it appears today **and** on tomorrow's day view.
10. Click a task row → it moves to Completed. Reload → it is still Completed.
11. Press the ✕ on the Calendar dialog → it closes.
12. Click the timer icon in the header → temporary mode (icon highlights, **no** yellow badge, **no** dropdown). Click again → back to the previous chat with history intact.
13. Confirm the composer shows **no** disclaimer line.
14. Confirm the background is true black (`#000000`), not grey.
15. Reload the app → the microphone permission prompt does **not** reappear.
16. Set the system clock forward 3 days without messaging, wait one scheduler tick → a **silence intercept** message appears in the main chat with a clean badge (no raw `[TAG]` text) and one notification.
17. Watch a reply arrive over the Apache proxy → tokens appear **progressively**. If the whole reply lands at once, `no-gzip` or `ProxyTimeout` is wrong (Task M-2).
18. Hold the mic button, speak, release → the transcript appears. Force-quit, reopen, record again → **no** second permission prompt.
19. Settings → Speech → Engine → **Server voice** → Preview → audio plays (proves the `edge-tts` fallback still works). Switch back to **Device voice**.
20. Turn the ringer switch off / volume down and try Preview → no sound, no error. Turn it back up → sound. (Expected; it is the reason the Speech section carries that hint.)
21. `sudo systemctl restart mentor-api` while the app is open → the next message still sends, and only **one** copy of each scheduler line appears in `journalctl -u mentor-api`.
22. Reboot the VPS → `mentor-api` and Apache come back on their own, and the chat history is intact (proves absolute DB paths and WAL, Tasks K-1/K-6/M-7).
