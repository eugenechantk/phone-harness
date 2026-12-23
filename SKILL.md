---
name: phone-harness
description: "Control the user's iPhone through the Mac's iPhone Mirroring window: open apps, tap, type, swipe, read the screen."
---

# phone-harness

Direct iPhone control via the iPhone Mirroring app — screenshots + Vision OCR
for eyes, HID-level CGEvents for hands. For task-specific edits, use
`agent-workspace/agent_helpers.py`. For setup or permission problems, read
`install.md`.

## When Not to Use

**For driving the phone (taps, typing, app launches, App Store installs, onboarding flows),
prefer the `iphone-control` skill** — Appium XCUITest over USB, no Mirroring session to drop, and
headless lock/unlock when the passcode is off. Use phone-harness when you need to *see* what
XCUITest cannot (passcode entry, some payment sheets) or when the phone has a passcode and is locked.


If the task is doable on the Mac or the web — a website, an API, an app with a
web equivalent — do it there and leave the phone alone. Use phone-harness only
when the task genuinely needs the phone: iOS-only apps, things tied to the
user's phone number or 2FA, testing how something looks on the phone.

## Usage

```bash
phone-harness <<'PY'
print(screen_info())
PY
```

- Invoke as `phone-harness`. Use heredocs for multi-line commands.
- Helpers are pre-imported. All coordinates are global screen points.
- `ensure_mirroring()` launches and focuses the window; input helpers focus it
  automatically before posting events.

## Screen Workflow

- Prefer `ocr()` over eyeballing screenshots: every visible string comes back
  with a tap-ready center point — `[{text, confidence, x, y, w, h}]`. Filter
  in Python before printing.
- Tap by label: `tap_text("Weather")`. On failure it raises with what IS
  visible, so read the exception before retrying.
- Icons without labels: `screenshot()`, view the image, compute the point
  (image px ÷ scale + window origin — `screen_info()` has both sizes), then
  `tap(x, y)`.
- **Verify after every action**: `wait_stable()` then `ocr()`/`screenshot()`.
  There is no DOM to assert against; the capture is the ground truth.
- Navigation: `home()`, `app_switcher()`, `open_app("Notes")` (Spotlight),
  `swipe("up")`, `scroll()`, `type_text("...")`, `press("return")`,
  `long_press(x, y)`.
- **Scrolling a list**: use `scroll_collect(extract, key=...)` to walk a list
  to its true end, de-duping as it goes — it returns `{items, stop, scrolls}`
  where `stop` is `'reached-end'` or `'max-scrolls'`. Use `scroll_until(done)`
  to stop when a predicate on the visible OCR is met. Both decide "done" from
  whether the **screen actually moved**, not from whether your parser found
  new rows — a dense screen or a missed OCR line will not end the scroll
  early. Each step settles first so lazy-loaded content arrives before the
  movement check. `scroll_screen()` is the single-step primitive if you need
  it. These use wheel scrolling (a slow touch-drag barely moves an iOS list
  and bounces back).
- Raw Quartz is the escape hatch: `import Quartz` in your script for anything
  the helpers don't cover.

## Consent

This is the user's real phone. Stop and ask before anything outward-facing or
hard to reverse: sending a message, posting, purchasing, deleting, changing
settings. Navigating and reading for the user's own task is fine, but don't
linger in personal content (Messages, Photos, Mail) beyond what the task needs.

## Running from lfg / tmux sessions (no focus stealing)

Claude sessions under lfg run inside a tmux server, which macOS treats as its own
TCC-responsible process with no Screen Recording or Accessibility grants, so a bare
`phone-harness` call fails with `CGWindowListCreateImage returned nothing`. **Do not
work around this by spawning an iTerm2 window or setting `PHONE_HARNESS_TAKE_FOCUS=1`
— both hijack Eugene's keyboard, which defeats the harness's whole design.**

Use the launchd-hosted runner instead. It is a persistent LaunchAgent
(`com.eugenechan.phone-harness-runner`, code in `~/.phone-harness/runner/`) whose Python
binary holds the grants, so every call runs with no window and no focus change:

```bash
ph-run - <<'PY'
print(screen_info())
PY
```

Same helpers, same heredoc style as `phone-harness`. Scripts go through
`~/.phone-harness/spool/`; output and exit code come back in place. If `ph-run`
times out, check `launchctl print gui/$(id -u)/com.eugenechan.phone-harness-runner`
and `~/.phone-harness/runner/runner.log`. After a Homebrew Python upgrade the TCC
grants may need re-toggling for the new binary; the log's first line reports both.

## Typing needs a focus flip (taps do not)

Plain keystrokes only reach iPhone Mirroring while it is the **active** app; `tap`,
`scroll`, `long_press` and menu shortcuts like `press("cmd+1")` work fully in the
background. So `type_text` silently lands nothing unless the mirroring window happens
to be frontmost. Use `flip_type(text)` from `agent-workspace/agent_helpers.py`: it
activates iPhone Mirroring, waits ~1s, types, and hands focus back to the previous app
by pid + window id. Cost: the keyboard is Eugene's phone's for ~1.3s per call. Batch
text into as few calls as possible and mention each flip when reporting. Never set
`PHONE_HARNESS_TAKE_FOCUS=1` (it flips on every event, including taps).

## Apple password gate

Apple sometimes answers a purchase tap with "Enter the password for <account> to
authorize this transaction." Eugene's Apple Account password is stored in
`~/.claude/skills/phone-harness/.env` as `APPLE_ACCOUNT_PASSWORD` (mode 600, gitignored).
Handle the gate with the agent helper, never by asking him to type it (it runs in the
background like everything else; no focus change):

```python
import sys; sys.path.insert(0, "/Users/eugenechan/.phone-harness/agent-workspace")
from agent_helpers import apple_password_gate
apple_password_gate()   # types the password and taps Confirm if the sheet is showing
```

Only use it on Apple's own StoreKit/App Store sheet for a purchase Eugene asked for.
Purchases themselves still follow the Consent section above.

## Connection is the user's job

The harness never connects the phone for you. Connecting or resuming mirroring
is a physical action — opening the app, approving the prompt, and (crucially)
**locking the iPhone when it says "iPhone in Use"** — that only the user can do.

`ensure_mirroring()` gates every task on this: if the phone isn't connected it
raises a clear message (call `connection_state()` yourself to check —
`ready` / `blocked` / `no-window` / `not-running`). When you hit that:

- **STOP and relay the message. Ask the user to connect the phone themselves.**
- **Never** tap `Connect` / `Continue`, and **never** loop-poll waiting for the
  connection. Tapping Connect while the phone is unlocked does nothing, and
  polling just burns time — the only fix is the user locking/connecting the
  phone. Retry once *after they confirm they've done it*, not before.

## Gotchas

- **The user keeps their machine.** On the default background backend nothing
  is taken from them: the cursor never moves, the window never raises, and
  since `_SLPSSetFrontProcessWithOptions` became opt-in
  (`PHONE_HARNESS_TAKE_FOCUS`, default off) focus never changes either —
  measured 0 focus changes across an 87-second, 39-action burst while the user
  worked. Do **not** set `PHONE_HARNESS_BACKGROUND=0`: the foreground backend
  teleports the physical pointer to each tap.
- **The window is a video stream.** macOS accessibility sees nothing inside
  it; AppleScript `click at` fails silently. Only HID-level CGEvents work.
- **Swiping on the Today View opens widget edit mode** — the drag reads as a
  long press, and the minus badges delete widgets. Tap **Done** to escape, and
  reach the Home Screen with `press("cmd+1")` rather than swiping there.
- **The window moves.** Never cache coordinates across calls; `ocr()` and
  `swipe()` re-query bounds every time.
- **Unlocking the physical phone pauses the session** ("iPhone in Use"). Do not
  tap through the resume screen — stop and ask the user to lock/connect the
  phone (see "Connection is the user's job").
- **`type_text` needs an iOS text field focused first** — tap the field, wait
  for the keyboard, then type.
- **Home-Screen labels are not tap targets.** `tap_text("Weather")` hits the
  label and nothing happens; the icon is ~35 points above it. Use
  `tap_icon("Weather")` (agent helper) on the Home Screen; `tap_text` works
  fine for in-app buttons and list rows.
- Mouse taps map to touches 1:1, but there is no multi-touch: no pinch, no
  two-finger gestures.
