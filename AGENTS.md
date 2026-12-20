# AGENTS.md — Instructions for Automated Agents (including OpenClaw)

ClawjCal is a zero-backend static PWA hosted on GitHub Pages (`https://jamieasp.github.io/calendar-view/`).
Before modifying any file, read these contracts carefully so automated updates never break sync scripts or revert recent upgrades.

## 1. Git & Sync Hygiene
- **Always pull before editing or pushing:** `git pull --rebase origin main`. Never force-push or overwrite `index.html` from a stale cached copy.
- **Do not restore intentionally removed items:**
  - `Rachel@Home` Train-tab section (removed Dec 2026).
  - `preview-flat.html` (removed Dec 2026).
  - Duplicate 2027 school holidays `jack-hols-easter-2027` and `jack-hols-summer-2027` (replaced by `asl-easter-break-2027` and `asl-summer-holidays-2027`).
- **Keep `scripts/*.py` in sync:** All update scripts were upgraded for multi-year `2026..END_YEAR` operation (no Jan 1 wipe, continuous Dec 31 → Jan 1 streaks, `ghealth --limit 2000`, `ZoneInfo("Europe/London")`). Do not downgrade them back to hardcoded `YEAR = 2026`.

## 2. Fragile Script Anchors in `index.html` (DO NOT BREAK)
The Python scripts in `scripts/` patch `index.html` with strict regexes.

- **Exact 4-space-indented data declarations** (single space around `=`):
  - `    const runDistances = { ... };` (strict JSON — parsed by `json.loads`)
  - `    const runElevations = { ... };` (strict JSON — parsed by `json.loads`)
  - `    const runActivities = [ ... ];` (strict JSON)
  - `    const runPaces = [ ... ];` (strict JSON)
  - `    const bedtimes = { ... };` (strict JSON — parsed by `json.loads`)
  - `    const bedtimeLabels = { ... };` (strict JSON — parsed by `json.loads`)
  - `    const stretchStreaks = { ... };`
  - `    const absStreaks = { ... };`
  - `    const pressupLog = { ... };`
  - Do **not** change indentation, add trailing commas/comments to the JSON blocks, or rename these constants.
- **`required_dynamic_consumers`** in `scripts/update_run_distances.py` aborts the run if any required literal string is removed from `index.html` (including `const WorkoutAudio =`, `function resolveEndLabels(`, `function renderRunProfileChart()`, `window.clawjcalActuals =`, and the original 14 chart/race/streak strings). Keep those exact signatures/calls intact.

## 3. `events` Array Contract (`index.html`)
Both `scripts/sync_google_calendar.py` and `desktop.html` parse `const events = [ ... ];`:
- **Exact closing `];` on its own line.**
- **Flat objects only:** `sync_google_calendar.py` uses `\{(.*?)\}` — **no nested `{}`** and **no `{` or `}` inside strings or comments** inside `events`.
- **Unquoted keys, double-quoted string values only** (no single quotes or template literals; no JS-only escapes like `\/` or `\u{...}`).
- **Exact single-space `race: true`** for races (and `race: false` for non-race trail/pre-race entries; `isRaceEvent` also guards against `pre-race`).
- **Keep chronologically sorted by `start`** with unique, stable `syncId`s.
- **No unmatched quotes or brackets inside comments** inside `events`.
- **Standard flat race fields:** `location`, `url`, optional `registerUrl`, `resultsUrl`, `resultTime`, `resultRank`, `resultGender`, `resultCat`, `utmbCat`. (Per-race UTMB Index/PI scores are login-gated on `utmb.world`.)
- **Optional `timeZone`:** Defaults to `"Europe/London"` in `sync_google_calendar.py`.
- **One-way sync:** `sync_google_calendar.py` pushes `index.html` → Google Calendar and does **not** delete removed events from Google Calendar.
- **Public repo reminder:** This repo is served publicly via GitHub Pages; avoid adding airline PNRs, booking refs, or sensitive personal info.

## 4. Key Architecture & UI Conventions
- **Shared audio & timers (`WorkoutAudio`):** Use the single shared `WorkoutAudio` manager (one `AudioContext`, near-silent `-45 dBFS` looping WAV `<audio>` keepalive with synced toggle, `MediaSession`, `WakeLock`, per-session `GainNode` bus, inline-Blob Web Worker ticker). Do **not** add extra `AudioContext`s or reintroduce `SpeechSynthesisUtterance('.')` loops. All timers (Fartlek, press-ups, Train intervals) use wall-clock `Date.now()` math; Cadence metronome uses a looping 2-beat `AudioBufferSourceNode` (`160–195 spm` stepper).
- **Charts & heatmaps:**
  - Run Profile (`#run-profile-chart`) is dual-mode (`Scatter` default | equilateral steepness `Triangle` toggle) with year filter and outlier toggle. Do not revert to raw elevation barycentric math.
  - Cumulative charts use `resolveEndLabels()` right-gutter collision avoidance, elbow leader lines, inline haloed target labels (`1,000 km target`, `30,000 m target`), horizontal y-axis units above the axis, and leap-year-safe `dayOfYearFraction()`. Keep `ITBS`/`Vas` shading guarded to `2026` only.
  - Heatmaps use trimmed `viewBox="0 0 1500 248"` inside `.heatmap-scroll` (`min-width: 720px`) with HTML swatch legends and tap-to-inspect readouts. Use local `isoDate(...)`, not `toISOString().slice(0, 10)`.
  - Vitals (`renderHealthPanel`) deduplicate/average & sort points by ISO date before `centeredMA`, display `en-GB` badges in the header, and escape dynamic text with `escHtml()`.
- **Coach Plan overlay (`coach-cap.js` + `coach-plan.json`):**
  - Do **not** duplicate Training Tilt workouts into `events`.
  - `coach-cap.js` shows `🧢` on **today and future dates only** (`iso >= todayIso`; past days' caps disappear) and intentionally omits adherence badges (`✓` / `◐` / `✕` removed Dec 2026). Do not re-add adherence badges or past-day caps.
  - Keep `window.clawjcalActuals =` in `index.html` (required by `scripts/update_run_distances.py`).
- **PWA (`sw.js` + `manifest.webmanifest`):**
  - Keep relative `./` asset paths in `sw.js` (so localhost dev installs cleanly without `/calendar-view/` 404s).
  - Keep `media/*.mp3` excluded from precache and fetch caching.
  - Keep `cache.put` on `200` `basic` responses and `{ ignoreSearch: true }` offline fallback.
- **Security & escaping:** Always escape dynamic strings inserted into HTML with `escHtml()` and validate external URLs with `safeHttpUrl()` (`https?://`) using `target="_blank" rel="noopener"`.

## 5. Quick Pre-Commit Verification
Run from the repository root after edits:
```bash
node --check coach-cap.js sw.js
python3 -m py_compile scripts/*.py
python3 - <<'PY'
import re, subprocess, tempfile, pathlib
html = pathlib.Path("index.html").read_text(encoding="utf-8")
script = max(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S), key=len)
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
    f.write(script); p = f.name
subprocess.run(["node", "--check", p], check=True)
py = pathlib.Path("scripts/update_run_distances.py").read_text(encoding="utf-8")
m = re.search(r"required_dynamic_consumers\s*=\s*(\[.*?\])", py, re.S)
consumers = eval(m.group(1))
missing = [c for c in consumers if c not in html]
assert not missing, f"Missing consumers: {missing}"
bm = re.search(r"const events = \[(.*?)\n\s*\];", html, re.S)
assert bm, "Missing events block"
objs = re.findall(r"\{(.*?)\}", bm.group(1), re.S)
assert len(objs) == bm.group(1).count("{"), "Nested/unbalanced brace in events"
print(f"OK — {len(consumers)} consumers present, {len(objs)} events")
PY
```
