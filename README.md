# ClawjCal — Jamie’s 2026 calendar web app

ClawjCal is a responsive, installable whole-year calendar and training dashboard published with GitHub Pages:

**https://jamieasp.github.io/calendar-view/**

It is a static web app: the main interface and event data live in `index.html`, with health data loaded from `health-data.json` and coach workouts from `coach-plan.json` (overlaid with actual Suunto run adherence via `coach-cap.js`). No server-side application is required.

> **For automated agents (including OpenClaw):** read [`AGENTS.md`](AGENTS.md) before editing `index.html` or `scripts/` — it documents required regex anchors, flat `events` formatting, and architecture conventions so updates don't break sync scripts or revert upgrades.

## Main navigation

The fixed bottom navigation jumps between five areas and updates as the page is scrolled:

- **Races** — upcoming and considered races, countdowns, race metadata, registration links, watched-status labels, and destination/trip context.
- **Calendar** — a Monday-first calendar beginning in January 2026. It shows the current day prominently, multi-day event spans, trips, races, interesting ideas, completed/cancelled items, daily Suunto run distance, and training streak badges.
- **Charts** — health, running, elevation, consistency, and sleep visualisations.
- **Train** — timed workout blocks, abs, stretches, and press-up training.
- **Fartlek** — a guided interval session with spoken prompts.

On smaller screens the app is optimised for one-handed use; on larger screens the content remains centred and readable.

## Header controls

- **Chamonix icon** — opens `chamonix.html`, a Chamonix Home Base rental/buy shortlist with area bands, budget filters, and a local listing tray.
- **Desktop-year icon** — opens `desktop.html`, a whole-year desktop view with a 2026/2027 year switcher, months in rows, and Monday-first weekday columns.
- **Copy icon** — copies the current calendar URL to the clipboard.
- **Refresh icon** — when online, updates the service worker, clears stale caches, and performs a clean reload (stripping any `?refresh=` query parameter on load).

## Calendar, coach overlay, and companion pages

Events are embedded in the `events` array in `index.html`. Each event has a stable `syncId`, start date, optional end date, optional `startTime`/`endTime`/`timeZone`, status, display titles, metadata, location, and optional URLs. Statuses drive the visual treatment and include trips, upcoming items, interesting/considered items, completed items, cancelled items, school holidays, and injuries.

- `desktop.html` loads its event data from `index.html` at runtime, so there is only one calendar data source to maintain.
- `coach-cap.js` reads `coach-plan.json` (synced externally from Training Tilt) and adds a **🧢** coach-session badge to planned days; tapping it opens a modal with notes, PPE, and a link to Training Tilt.
- `sprint-analysis.html` provides an interactive frame-by-frame sprint mechanics breakdown backed by `media/sprint/*.webp`.
- `chamonix.html` provides the Chamonix rental/buy home-base shortlist.

Calendar behaviour includes:

- Default recent/upcoming window with expandable earlier and later months through 2027.
- Monday-first weeks and stable-lane event spans across days/weeks.
- Clickable event links where a valid `http://`/`https://` URL is available.
- Daily Suunto run-distance labels and monthly totals.
- **🧘 stretch badges** from the stretch log; the streak number appears on the latest day of a contiguous streak.
- **💪 strength/abs badges** combining manual strength/abs entries with Suunto gym sessions; the same latest-day numbering convention is used.
- A separate press-up score badge when a completed press-up session has been logged.

## Races

The race panels are generated from calendar events marked as races and include a compact UTMB runner profile bar linking to Jamie's UTMB page. They show:

- Completed races with verified finish times, ranks, categories, and results/race links.
- Upcoming race countdowns and details links.
- Considered-race entries with registration links and watched/last-checked labels where present.
- Distance, elevation, structured location, date (with year when outside the current year), and partner tags.
- Automatic race-title styling (guarded against `pre-race` false positives), with explicit `race: false` available for non-race trail runs.

## Charts and health dashboard

The Charts area contains SVG-based visualisations with dynamic year filters:

- Resting heart rate, HRV, RHR/HRV, breathing rate, and body fat panels from `health-data.json`, with latest-value badges and percentiles.
- Annual running distance and vertical elevation goal cards with daily pace needed and year-end finale status.
- Cumulative running distance (with 1,000 km target) and cumulative elevation gain (with 30,000 m target), using collision-avoiding right-gutter end labels.
- Weekly running distance bars with tap-to-inspect date ranges and totals.
- Daily running-distance, daily elevation-gain, and pace-per-run histograms.
- Dual-mode **Run profile** chart (**Scatter** default and equilateral **Triangle** toggle) with year/outlier filters and tap-to-inspect readouts.
- Horizontally scrollable GitHub-style heatmaps (distance, elevation, stretch, strength, and bedtime) with colour legends and tap-to-inspect readouts.

Charts are drawn in-browser and remain usable without a charting framework.

## Training tools

The Train area contains the current workout library and interactive timers:

- Stretches (including pelvic tilt details), Matt's strengthening warm-up checklist, abs/core circuit, and safe abs.
- Reusable wall-clock interval timers generated from `data-seconds` and `data-rest-seconds` attributes (with `×2` two-sided support).
- Press-up ladder: start/stop controls, rep progression, rest timing, last-completed-set scoring, and local history (stored in `localStorage`).
- Fartlek session and 180 spm cadence metronome: wall-clock timing with a background-resilient audio keepalive (`AudioContext` + looping near-silent `<audio>` + `MediaSession` + `WakeLock`) and spoken/beep cues.

> **Android tip:** For best screen-off reliability during Fartlek and cadence sessions, set **Settings → Apps → Chrome (and ClawjCal if listed) → Battery → Unrestricted**.

## Progressive Web App and offline behaviour

The app includes:

- `manifest.webmanifest` with install metadata and icons.
- Standard, maskable, Apple-touch, and favicon assets.
- `sw.js` service worker with network-first loading, cache refresh on successful responses, and offline fallback.
- A refresh control that updates the service worker and clears stale caches when online before reloading.

## Data and maintenance scripts

Run commands from the repository root unless noted otherwise.

### Google Calendar sync

`scripts/sync_google_calendar.py` syncs events embedded in `index.html` to Jamie’s primary Google Calendar.

```bash
python scripts/sync_google_calendar.py                 # safe dry-run
python scripts/sync_google_calendar.py --apply --calendar-id primary
```

- OAuth token default: `../.secrets/google-calendar-token.json` relative to the repository.
- Required scope: `https://www.googleapis.com/auth/calendar.events`.
- `syncId` is stored as a private extended property so edits update existing events rather than creating duplicates.
- Injury events are intentionally excluded; trips, races, interesting, completed, and cancelled events are eligible for sync.

### Live-data refreshes

- `scripts/update_run_distances.py` refreshes embedded daily Suunto running distances.
- `scripts/update_stretch_streaks.py` rebuilds stretch streaks from `../memory/stretch-reminders.md`.
- `scripts/update_abs_streaks.py` combines `../memory/abs-workouts.md` with Suunto gym sessions to rebuild strength/abs streaks. Use `--no-pull` to rely on locally available workout data.
- `scripts/update_pressup_log.py` maintains press-up completion data.
- `scripts/authorize_google_calendar.py` handles Google Calendar OAuth setup.
- `health-data.json` is the chart dataset consumed by the health panels.

Example streak refresh:

```bash
python scripts/update_stretch_streaks.py
python scripts/update_abs_streaks.py --no-pull
```

## Local development

Serve the directory over HTTP so the service worker, manifest, JSON fetches, and clipboard behaviour work normally:

```bash
cd calendar-view
python3 -m http.server 8080
```

Open `http://localhost:8080/`. Avoid opening `index.html` directly with `file://`; browser security rules prevent several app features from working correctly.

Before committing frontend changes, perform at least:

```bash
node --check /tmp/relevant-script.js
```

For full UI verification, load the app in a browser, check the five navigation tabs, and test the refresh control.

## Deployment

The `main` branch is published through GitHub Pages. The normal deployment workflow is:

```bash
git add index.html README.md health-data.json
git commit -m "Describe the change"
git push origin main
```

GitHub Pages then serves the updated app at:

https://jamieasp.github.io/calendar-view/
