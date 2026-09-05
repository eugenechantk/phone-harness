# runner — launchd-hosted phone-harness

Runs harness scripts from a persistent LaunchAgent so macOS attributes the
Screen Recording / Accessibility grants to this Python binary, not to whatever
terminal or tmux server asked. Needed for Claude sessions under lfg (tmux),
where a bare `phone-harness` call fails with
`CGWindowListCreateImage returned nothing`. No windows, no focus changes.

## Install (once)

```bash
cp runner/com.eugenechan.phone-harness-runner.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.eugenechan.phone-harness-runner.plist
ln -sf ~/.phone-harness/runner/ph-run ~/.local/bin/ph-run
```

On first start the runner requests Accessibility and Screen Recording; toggle
the `python` entry on in System Settings > Privacy & Security for both, then
`launchctl kickstart -k gui/$(id -u)/com.eugenechan.phone-harness-runner`.
The first line of `runner/runner.log` reports both grants.

## Use

```bash
ph-run - <<'PY'
print(screen_info())
PY
```

Same pre-imported helpers as `phone-harness`. Scripts are spooled through
`~/.phone-harness/spool/`; stdout and the exit code come back in place.
