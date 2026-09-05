"""phone-harness spool runner — lives under launchd so TCC attributes to this
Python binary, not to whatever terminal/tmux asked. Drop <name>.py into the
spool dir; get <name>.out and <name>.rc back. No windows, no focus changes."""
import io, os, sys, time, traceback, contextlib
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True); sys.stderr.reconfigure(line_buffering=True)
SPOOL = Path.home() / ".phone-harness" / "spool"
sys.path.insert(0, str(Path.home() / ".phone-harness" / "agent-workspace"))

def request_permissions():
    import Quartz, ctypes
    from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
    ax = AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
    sc = Quartz.CGPreflightScreenCaptureAccess()
    if not sc:
        Quartz.CGRequestScreenCaptureAccess()
    print(f"[runner] accessibility={bool(ax)} screen_recording={bool(sc)} exe={sys.executable}")
    return bool(ax), bool(sc)

def run_one(script: Path):
    out = io.StringIO(); rc = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            from phone_harness import helpers
            g = {k: v for k, v in vars(helpers).items() if not k.startswith("_")}
            g["__name__"] = "__main__"
            exec(script.read_text(encoding="utf-8"), g)
        except SystemExit as e:
            rc = int(e.code or 0)
        except Exception:
            traceback.print_exc(); rc = 1
    tmp = script.with_suffix(".out.tmp"); tmp.write_text(out.getvalue()); tmp.rename(script.with_suffix(".out"))
    script.with_suffix(".rc").write_text(str(rc)); script.unlink()

def main():
    SPOOL.mkdir(parents=True, exist_ok=True)
    request_permissions()
    print("[runner] watching", SPOOL)
    while True:
        for s in sorted(SPOOL.glob("*.py")):
            if s.with_suffix(".rc").exists(): continue
            print(f"[runner] run {s.name}"); t = time.time()
            run_one(s)
            print(f"[runner] done {s.name} in {time.time()-t:.1f}s")
        time.sleep(0.15)

if __name__ == "__main__":
    main()
