"""Agent-editable phone helpers.

Add task-specific primitives here. Core helpers from phone_harness.helpers
load this file at import time; anything defined here is available in
phone-harness scripts alongside the core helpers.
"""


def focus_preserved(delay=0.3):
    """Context manager: hand the user's app back ONCE when a burst finishes.

    Wrap a whole burst of phone work, never individual actions.

    Measured 2026-08-12: the background backend never moves the pointer and
    never raises the window, but iPhone Mirroring activates *itself* on every
    click it receives — a 30s tap-only burst bounced focus 30 times, and the
    user's clicks stopped sticking. macOS has one key window per session, so
    this is not winnable. Re-activating the user's app after each action makes
    it strictly worse: two processes fighting one global resource while the
    user tries to use it.

    So this does exactly one restore, on exit, and never retries. The real fix
    is to keep bursts short and tell the user when you're off the machine.
    Reading the phone -- screenshot()/ocr() -- costs nothing and needs no wrap.

        with focus_preserved():
            ...   # a few seconds of taps, then done
    """
    import contextlib, time
    from AppKit import NSWorkspace

    @contextlib.contextmanager
    def _cm():
        prev = NSWorkspace.sharedWorkspace().frontmostApplication()
        want = prev.bundleIdentifier() if prev else None
        try:
            yield prev
        finally:
            if want and want != "com.apple.ScreenContinuity":
                time.sleep(delay)
                prev.activateWithOptions_(1 << 1)  # IgnoringOtherApps

    return _cm()


def assert_live():
    """Raise unless the phone view is actually rendering.

    When the Mac locks (or the screen sleeps), iPhone Mirroring stops drawing
    and every capture comes back blank white — while taps and keystrokes still
    post without error. Nothing raises, so a test loop reads this as "the
    screen didn't change" and produces confident, entirely fictional results.
    Cost us an hour of contradictory scroll measurements on 2026-08-12.

    Call this before any measurement loop, and after anything that might have
    idled. Cheap: one window-list query plus the OCR you were going to do.
    """
    import Quartz
    from phone_harness.helpers import ocr

    wins = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID)
    for w in wins:
        if w.get("kCGWindowOwnerName") == "loginwindow":
            b = w.get("kCGWindowBounds", {})
            if b.get("Width", 0) >= 1000 and b.get("Height", 0) >= 500:
                raise RuntimeError(
                    "The Mac is locked (loginwindow covers the screen), so "
                    "iPhone Mirroring is not rendering and every capture will "
                    "be blank. Unlock the Mac, then retry — input may still "
                    "post, but you would be working blind.")
    if not ocr():
        raise RuntimeError(
            "The phone view is blank — no text at all in the capture. The "
            "mirroring window is not rendering (Mac locked/asleep, session "
            "paused, or the app is showing another window). Do not measure "
            "through this; get the phone view back first.")
    return True


def tap_icon(label, index=0):
    """Tap a Home-Screen app icon by its label.

    Learned: tapping the label text itself does NOT launch the app in the
    mirrored Home Screen — the tappable icon is ~35 points above the label.
    Verified against Weather (label tap: no-op; icon tap: launches).
    """
    from phone_harness.helpers import find_text, tap
    hits = find_text(label)
    if not hits:
        raise RuntimeError(f"no Home-Screen label matching {label!r}")
    h = hits[index]
    tap(h["x"], h["y"] - 35)
    return h


def apple_password_gate(env_path="~/.claude/skills/phone-harness/.env", confirm=True):
    """If the App Store 'Enter the password for ... to authorize this transaction'
    sheet is showing, type the stored Apple Account password and tap Confirm.

    Password comes from APPLE_ACCOUNT_PASSWORD in env_path (mode 600). Returns
    True if a gate was handled, False if no gate is on screen.
    """
    import os, re
    from phone_harness.helpers import ocr, tap, type_text, wait_stable
    rows = ocr()
    if not any(re.search(r"authorize this transaction|Enter the password for", t["text"], re.I) for t in rows):
        return False
    pw = None
    for line in open(os.path.expanduser(env_path)):
        if line.startswith("APPLE_ACCOUNT_PASSWORD="):
            pw = line.split("=", 1)[1].strip().strip("'\"")
    if not pw:
        raise RuntimeError(f"APPLE_ACCOUNT_PASSWORD not found in {env_path}")
    field = [t for t in rows if t["text"].strip() == "Password"]
    if not field:
        raise RuntimeError("password gate visible but no Password field found")
    tap(field[0]["x"], field[0]["y"]); wait_stable(1)
    flip_type(pw); wait_stable(0.5)
    if confirm:
        btn = [t for t in ocr() if t["text"].strip() == "Confirm"]
        if btn:
            tap(btn[0]["x"], btn[0]["y"]); wait_stable(3)
    return True


def flip_type(text, settle=1.0):
    """Type into the focused iOS field by activating iPhone Mirroring for ~settle+len
    seconds, then handing focus straight back to whatever app was frontmost.

    Plain keystrokes only reach iPhone Mirroring while it is the active app; taps,
    scrolls and press() do not need this. The flip steals the keyboard for about
    1.3s per call, so batch text into as few calls as possible and say so when you
    use it. Restores the previous app by pid + front window id (an SLPS activate
    with window id 0 does not restore reliably)."""
    import ctypes, subprocess, time, Quartz
    from phone_harness import background as bg, mirror
    def lsfront():
        asn = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True).stdout.strip()
        out = subprocess.run(["lsappinfo", "info", "-only", "pid", "-app", asn], capture_output=True, text=True).stdout
        m = __import__("re").search(r'"pid"=(\d+)', out); return int(m.group(1)) if m else None
    def front_window_id(pid):
        for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID):
            if w.get("kCGWindowOwnerPID") == pid and w.get("kCGWindowLayer") == 0: return w["kCGWindowNumber"]
        return 0
    def activate(pid, wid):
        psn = bg._PSN(); bg._appserv.GetProcessForPID(pid, ctypes.byref(psn))
        bg._sky._SLPSSetFrontProcessWithOptions(ctypes.byref(psn), wid, 0x200)
    pid, win = bg._ctx(); prev = lsfront(); prev_w = front_window_id(prev) if prev else 0
    try:
        if prev != pid: activate(pid, win["id"]); time.sleep(settle)
        for i, line in enumerate(text.split("\n")):
            if i: bg._key(pid, win["id"], mirror._KEYCODES["return"])
            for ch in line:
                code, shifted = mirror._keycode_for(ch)
                if code is None: raise ValueError(f"cannot type {ch!r}")
                bg._key(pid, win["id"], code, Quartz.kCGEventFlagMaskShift if shifted else 0); time.sleep(0.02)
        time.sleep(0.1)
    finally:
        if prev and prev != pid: activate(prev, prev_w)
