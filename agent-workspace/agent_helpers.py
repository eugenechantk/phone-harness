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
