#!/usr/bin/env python3
"""Refresh Jamie's 2026 calendar running distances from local Suunto data.

- Pulls fresh 2026 Suunto workouts with bin/suuntool.
- Treats Suunto activityIds 1 and 22 as running, based on Jamie's existing run data.
- Aggregates total running distance and ascent per UTC calendar day.
- Rounds daily km and elevation gain to integers.
- Updates the `const runDistances = {...};` and `const runElevations = {...};` blocks in index.html.
- Monthly totals and the cumulative chart are intentionally derived client-side
  from `runDistances`, so refreshing this one block updates the calendar cells,
  month-title totals, and chart together.
- Upcoming race countdowns are client-side date calculations, so they stay fresh
  on page load; race-looking future events are detected from the event list.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import math
import re
import subprocess
from pathlib import Path
from typing import Iterable

REPO = Path(__file__).resolve().parents[1]
WORKSPACE = REPO.parent
SUUNTOOL = WORKSPACE / "bin" / "suuntool"
INDEX = REPO / "index.html"
HEALTH_DATA = REPO / "health-data.json"
DATA_DIR = WORKSPACE / "data" / "suunto"
MIN_YEAR = 2026
YEAR = dt.datetime.now(dt.UTC).year
END_YEAR = max(MIN_YEAR, YEAR)
FRESH_NDJSON = DATA_DIR / f"workouts_{END_YEAR}_fresh.ndjson"
SUUNTO_STREAM_TIMEOUT_SECONDS = 150
RUN_ACTIVITY_IDS = {1, 22}
HEALTH_START = "2025-11-01"
BEDTIME_START = f"{MIN_YEAR}-01-01"
BEDTIME_END = f"{END_YEAR + 1}-01-02"
TRT_DATE = dt.date(2026, 3, 9)
VIRUS_DATE = dt.date(2026, 3, 19)
TURMERIC_DATE = dt.date(2026, 5, 27)
MANUAL_LONG_DATES = {
    dt.date(2025, 11, 8),
    dt.date(2025, 11, 12),
    dt.date(2025, 11, 15),
    dt.date(2025, 11, 28),
}


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, check=True, **kwargs)


def pull_workouts() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    command = [
        str(SUUNTOOL),
        "workouts",
        "list",
        "--since",
        f"{YEAR}-01-01",
        "--stream",
        "--format",
        "json",
    ]
    try:
        with FRESH_NDJSON.open("w") as out:
            result = subprocess.run(
                command,
                stdout=out,
                cwd=WORKSPACE,
                text=True,
                timeout=SUUNTO_STREAM_TIMEOUT_SECONDS,
            )
    except subprocess.TimeoutExpired:
        # Suunto sometimes writes the complete response then leaves its stream open.
        # The useful NDJSON is already on disk, so prefer it (and the local cache)
        # to failing the whole calendar refresh.
        if FRESH_NDJSON.exists() and FRESH_NDJSON.stat().st_size > 0:
            print(
                f"suuntool timed out after {SUUNTO_STREAM_TIMEOUT_SECONDS}s; "
                "using captured NDJSON plus local cache."
            )
            return
        raise
    if result.returncode != 0:
        # The API sometimes ends a stream with BAD_ENVELOPE after writing usable NDJSON.
        # Keep going if we captured workouts; fail only when the file is empty.
        if not FRESH_NDJSON.exists() or FRESH_NDJSON.stat().st_size == 0:
            raise subprocess.CalledProcessError(result.returncode, result.args)
        print(f"suuntool exited {result.returncode}; using captured NDJSON plus local cache.")


def iter_workouts_from_file(path: Path) -> Iterable[dict]:
    if not path.exists():
        return
    if path.suffix == ".ndjson":
        for raw in path.read_text(errors="ignore").splitlines():
            if not raw.strip():
                continue
            try:
                workout = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(workout, dict):
                yield workout
        return

    try:
        data = json.loads(path.read_text(errors="ignore"))
    except json.JSONDecodeError:
        return
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        for workout in data["items"]:
            if isinstance(workout, dict):
                yield workout
    elif isinstance(data, dict) and "activityId" in data:
        yield data
    elif isinstance(data, list):
        for workout in data:
            if isinstance(workout, dict):
                yield workout


def load_running_totals() -> tuple[dict[str, int], dict[str, int], list[dict[str, float | str]], list[dict[str, float | str]]]:
    """Build daily totals and an activity-identity-preserving chart source.

    Each runActivities record keeps Suunto's stable key. This avoids joining
    separate day-keyed datasets and preserves multiple activities on one day.
    Pace is calculated only from Suunto's recorded time and distance.
    """
    seen: dict[str, dict] = {}
    # The live Suunto stream occasionally ends after its first page. Include
    # every cached page to retain older workouts, then let newer local exports
    # override duplicate keys.
    sources = [
        *sorted((DATA_DIR / "pages").glob("workouts_offset_*.json")),
        DATA_DIR / "workouts_all.ndjson",
        DATA_DIR / "workouts_since_2025-06-18.ndjson",
        *sorted(p for p in DATA_DIR.glob("workouts_*_fresh.ndjson") if p != FRESH_NDJSON),
        FRESH_NDJSON,
    ]
    for source in sources:
        for workout in iter_workouts_from_file(source) or []:
            key = workout.get("key")
            if key:
                seen[key] = workout

    daily_km: dict[str, float] = collections.defaultdict(float)
    daily_ascent_m: dict[str, float] = collections.defaultdict(float)
    activities: list[dict[str, float | str]] = []
    for key, workout in seen.items():
        if workout.get("activityId") not in RUN_ACTIVITY_IDS:
            continue
        try:
            distance_m = float(workout.get("totalDistance"))
            elevation_m = float(workout.get("totalAscent"))
            total_time_s = float(workout.get("totalTime"))
            start_ms = float(workout.get("startTime"))
        except (TypeError, ValueError):
            continue
        # A zero-distance record cannot have an actual pace: never infer one.
        if distance_m <= 0 or elevation_m < 0 or total_time_s <= 0:
            continue
        day_date = dt.datetime.fromtimestamp(start_ms / 1000, dt.UTC).date()
        day = day_date.isoformat()
        distance_km = distance_m / 1000
        activities.append({
            "id": str(key), "date": day, "startedAt": int(start_ms),
            "distance": round(distance_km, 3), "elevation": round(elevation_m, 1),
            "pace": round(total_time_s / 60 / distance_km, 3),
        })
        # Calendar distance and elevation retain MIN_YEAR..END_YEAR so 2027
        # accumulates alongside 2026 without dropping earlier data, while pace
        # distribution retains every available historical run.
        if MIN_YEAR <= day_date.year <= END_YEAR:
            daily_km[day] += distance_km
            daily_ascent_m[day] += elevation_m

    distances = {day: math.floor(km + 0.5) for day, km in sorted(daily_km.items()) if math.floor(km + 0.5) > 0}
    elevations = {day: math.floor(meters + 0.5) for day, meters in sorted(daily_ascent_m.items()) if math.floor(meters + 0.5) > 0}
    activities.sort(key=lambda run: (int(run["startedAt"]), str(run["id"])))
    # The pace-density chart retains its compact projection; the ternary chart
    # consumes runActivities directly.
    paces = [{"date": run["date"], "pace": run["pace"]} for run in activities]
    return distances, elevations, paces, activities



def run_json(cmd: list[str]) -> dict:
    proc = subprocess.run(cmd, check=False, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd)}\n{proc.stderr or proc.stdout}")
    return json.loads(proc.stdout)


def load_metric_points(payload: dict, value_key: str, start: dt.date) -> list[tuple[dt.date, float]]:
    points: list[tuple[dt.date, float]] = []
    for point in payload.get("dataPoints", []):
        try:
            day = dt.date.fromisoformat(point["date"])
            value = float(point[value_key])
        except Exception:
            continue
        if day >= start:
            points.append((day, value))
    return sorted(points)


def load_body_fat_points(payload: dict, start: dt.date) -> list[tuple[dt.date, float]]:
    """Parse body fat dataPoints; uses timestamp-based date; averages multiple readings per day."""
    by_day: dict[dt.date, list[float]] = {}
    for point in payload.get("dataPoints", []):
        try:
            ts = dt.datetime.fromisoformat(point["time"])
            day = ts.date()
            value = float(point["percentage"])
        except Exception:
            continue
        if day < start:
            continue
        by_day.setdefault(day, []).append(value)
    return sorted((day, sum(vals) / len(vals)) for day, vals in by_day.items())


def build_ratio_points(rhr_points: list[tuple[dt.date, float]], hrv_points: list[tuple[dt.date, float]]) -> list[tuple[dt.date, float]]:
    rhr_by_date = dict(rhr_points)
    hrv_by_date = dict(hrv_points)
    out: list[tuple[dt.date, float]] = []
    for day in sorted(set(rhr_by_date) & set(hrv_by_date)):
        hrv = hrv_by_date[day]
        if hrv > 0:
            out.append((day, rhr_by_date[day] / hrv))
    return out


def load_suunto_long_run_dates(start: dt.date) -> set[dt.date]:
    """Return locally cached Suunto running days whose total is at least 8 km.

    Google Health's exercise export is incomplete for part of early 2026.  The
    calendar already uses these key-deduplicated Suunto workouts for its daily
    run distances, so use the same source and UTC date convention for the heart
    chart markers.  A Suunto workout has a stable key; later sources replace an
    earlier copy rather than inflating a day's distance.
    """
    seen: dict[str, dict] = {}
    sources = [
        *sorted((DATA_DIR / "pages").glob("workouts_offset_*.json")),
        DATA_DIR / "workouts_all.ndjson",
        DATA_DIR / "workouts_since_2025-06-18.ndjson",
        *sorted(p for p in DATA_DIR.glob("workouts_*_fresh.ndjson") if p != FRESH_NDJSON),
        FRESH_NDJSON,
    ]
    for source in sources:
        for workout in iter_workouts_from_file(source) or []:
            key = workout.get("key")
            if key:
                seen[key] = workout

    kilometers_by_date: dict[dt.date, float] = collections.defaultdict(float)
    for workout in seen.values():
        if workout.get("activityId") not in RUN_ACTIVITY_IDS:
            continue
        try:
            distance_km = float(workout.get("totalDistance") or 0) / 1000
            day = dt.datetime.fromtimestamp(float(workout["startTime"]) / 1000, dt.UTC).date()
        except (KeyError, TypeError, ValueError, OSError):
            continue
        if distance_km > 0 and day >= start:
            kilometers_by_date[day] += distance_km
    return {day for day, total_km in kilometers_by_date.items() if total_km >= 8}


def parse_long_run_dates(exercise_payload: dict, start: dt.date) -> list[dt.date]:
    dates = set(MANUAL_LONG_DATES)
    run_segments_by_date: dict[dt.date, list[tuple[dt.datetime, dt.datetime, float]]] = {}
    for point in exercise_payload.get("dataPoints", []):
        typ = point.get("exerciseType")
        name = (point.get("displayName") or "").lower()
        if typ not in {"RUNNING", "TRAIL_RUN"} and "run" not in name:
            continue
        try:
            km = float(point.get("metricsSummary", {}).get("distanceMillimeters") or 0) / 1e6
            start_time = dt.datetime.fromisoformat(point["start"].replace("Z", "+00:00"))
            end_time = dt.datetime.fromisoformat(point["end"].replace("Z", "+00:00"))
        except Exception:
            continue
        if km <= 0:
            continue
        run_segments_by_date.setdefault(start_time.date(), []).append((start_time, end_time, km))

    for day, segments in run_segments_by_date.items():
        total_km = 0.0
        current_cluster: list[tuple[dt.datetime, dt.datetime, float]] = []
        current_end: dt.datetime | None = None
        for segment in sorted(segments, key=lambda item: item[0]):
            seg_start, seg_end, _ = segment
            if current_end is not None and seg_start < current_end:
                current_cluster.append(segment)
                current_end = max(current_end, seg_end)
            else:
                if current_cluster:
                    total_km += max(km for _, _, km in current_cluster)
                current_cluster = [segment]
                current_end = seg_end
        if current_cluster:
            total_km += max(km for _, _, km in current_cluster)
        if total_km >= 8:
            dates.add(day)
    # Merge by chart date: this retains Google Health-only markers while
    # restoring valid historical Suunto markers absent from that export.
    dates.update(load_suunto_long_run_dates(start))
    return sorted(day for day in dates if day >= start)


def latest_percentile(values: list[float], *, lower_is_better: bool) -> float:
    if len(values) <= 1:
        return 100.0
    latest = values[-1]
    sorted_values = sorted(values)
    tie_positions = [i for i, value in enumerate(sorted_values) if value == latest]
    if not tie_positions:
        return 100.0
    avg_index = sum(tie_positions) / len(tie_positions)
    if lower_is_better:
        return 100.0 * (len(values) - 1 - avg_index) / (len(values) - 1)
    return 100.0 * avg_index / (len(values) - 1)


def serialize_points(points: list[tuple[dt.date, float]]) -> list[dict[str, float | str]]:
    return [{"date": day.isoformat(), "value": round(value, 4)} for day, value in points]


def build_health_chart_data() -> dict:
    start = dt.date.fromisoformat(HEALTH_START)
    rhr_payload = run_json(["ghealth", "data", "daily-resting-heart-rate", "list", "--from", HEALTH_START, "--limit", "2000"])
    hrv_payload = run_json(["ghealth", "data", "daily-heart-rate-variability", "list", "--from", HEALTH_START, "--limit", "2000"])
    breathing_payload = run_json(["ghealth", "data", "daily-respiratory-rate", "list", "--from", HEALTH_START, "--limit", "2000"])
    exercise_payload = run_json(["ghealth", "data", "exercise", "list", "--from", HEALTH_START, "--limit", "4000"])
    bf_payload = run_json(["ghealth", "data", "body-fat", "list", "--from", HEALTH_START, "--limit", "2000"])
    rhr_points = load_metric_points(rhr_payload, "beatsPerMinute", start)
    hrv_points = load_metric_points(hrv_payload, "averageHeartRateVariabilityMilliseconds", start)
    breathing_points = load_metric_points(breathing_payload, "breathsPerMinute", start)
    ratio_points = build_ratio_points(rhr_points, hrv_points)
    bf_points = load_body_fat_points(bf_payload, start)
    long_dates = parse_long_run_dates(exercise_payload, start)

    def panel(kind: str, title: str, ylabel: str, unit: str, points: list[tuple[dt.date, float]], lower_is_better: bool) -> dict:
        values = [value for _, value in points]
        return {
            "kind": kind,
            "title": title,
            "ylabel": ylabel,
            "unit": unit,
            "lowerIsBetter": lower_is_better,
            "points": serialize_points(points),
            "latestPercentile": round(latest_percentile(values, lower_is_better=lower_is_better), 1) if values else None,
        }

    return {
        "generatedAt": dt.datetime.now(dt.UTC).isoformat(),
        "start": HEALTH_START,
        "eventMarkers": [
            {"date": VIRUS_DATE.isoformat(), "label": "Virus", "color": "#333333", "yoff": 0.86},
        ],
        "backgroundRanges": [
            {"start": "2026-06-29", "end": "2026-07-10", "label": "Chamonix", "color": "#f4b183"},
        ],
        "longRunDates": [day.isoformat() for day in long_dates],
        "panels": [
            panel("RHR", "Resting Heart Rate", "RHR (bpm)", "bpm", rhr_points, True),
            panel("HRV", "Heart Rate Variability", "HRV (ms)", "ms", hrv_points, False),
            panel("RHR/HRV", "RHR / HRV", "RHR / HRV (bpm/ms)", "", ratio_points, True),
            panel("Breathing", "Breathing Rate", "Breaths/min", "breaths/min", breathing_points, True),
            panel("BodyFat", "Body Fat", "Body Fat (%)", "%", bf_points, True),
        ],
    }


def write_health_chart_data() -> bool:
    data = build_health_chart_data()
    serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if HEALTH_DATA.exists() and HEALTH_DATA.read_text() == serialized:
        return False
    HEALTH_DATA.write_text(serialized)
    return True


def bedtime_day_and_minutes(start_iso: str) -> tuple[str, int, str] | None:
    """Return (evening ISO date, minutes since 21:00, local HH:MM) for a sleep start."""
    try:
        start = dt.datetime.fromisoformat(start_iso.replace("Z", "+00:00"))
    except Exception:
        return None
    local_day = start.date()
    minutes_of_day = start.hour * 60 + start.minute
    # A sleep that starts after midnight belongs to the previous evening's bedtime.
    if start.hour < 12:
        bedtime_day = local_day - dt.timedelta(days=1)
        minutes_since_2100 = minutes_of_day + (24 - 21) * 60
    else:
        bedtime_day = local_day
        minutes_since_2100 = minutes_of_day - 21 * 60
    if bedtime_day.year < MIN_YEAR or bedtime_day.year > END_YEAR:
        return None
    return bedtime_day.isoformat(), max(0, minutes_since_2100), start.strftime("%H:%M")


def load_bedtimes() -> tuple[dict[str, int], dict[str, str]]:
    """Load main nightly bedtimes from Google Health sleep starts.

    Values are minutes since 21:00 local time so 01:00 correctly sorts later
    than 23:00. If multiple sleep records map to one evening, keep the longest.
    """
    payload = run_json(["ghealth", "data", "sleep", "list", "--from", BEDTIME_START, "--to", BEDTIME_END, "--limit", "2000"])
    candidates: dict[str, tuple[int, str, int]] = {}
    for point in payload.get("dataPoints", []):
        start_iso = point.get("start")
        if not start_iso:
            continue
        parsed = bedtime_day_and_minutes(start_iso)
        if not parsed:
            continue
        iso, minutes, label = parsed
        total = int(point.get("totalMinutes") or point.get("minutesAsleep") or 0)
        previous = candidates.get(iso)
        if previous is None or total > previous[2]:
            candidates[iso] = (minutes, label, total)
    bedtimes = {iso: value[0] for iso, value in sorted(candidates.items())}
    labels = {iso: value[1] for iso, value in sorted(candidates.items())}
    return bedtimes, labels


def load_index_run_history(html: str) -> tuple[dict[str, int], dict[str, int], list[dict[str, float | str]], list[dict[str, float | str]]]:
    """Read the existing embedded run history before applying a fresh response.

    Suunto's stream can end after one page. The index is therefore a durable
    cache: fresh records replace records for the dates returned, while dates
    absent from a partial response remain intact.
    """
    def parse(name: str, closer: str):
        match = re.search(rf"    const {name} = (.*?{closer});", html, re.S)
        if not match:
            raise RuntimeError(f"Could not find {name} block in index.html")
        return json.loads(match.group(1))

    distances = parse("runDistances", r"\}")
    elevations = parse("runElevations", r"\}")
    paces = parse("runPaces", r"\]")
    activities = parse("runActivities", r"\]")
    if not isinstance(distances, dict) or not isinstance(elevations, dict) or not isinstance(paces, list) or not isinstance(activities, list):
        raise RuntimeError("Embedded run history has an unexpected shape")
    return distances, elevations, paces, activities


def merge_run_history(
    existing_distances: dict[str, int], existing_elevations: dict[str, int],
    existing_paces: list[dict[str, float | str]], retrieved_distances: dict[str, int],
    retrieved_elevations: dict[str, int], retrieved_paces: list[dict[str, float | str]],
    existing_activities: list[dict[str, float | str]], retrieved_activities: list[dict[str, float | str]],
) -> tuple[dict[str, int], dict[str, int], list[dict[str, float | str]], list[dict[str, float | str]]]:
    """Merge retrieved Suunto data without losing history missing from its response."""
    distances = {**existing_distances, **retrieved_distances}
    elevations = {**existing_elevations, **retrieved_elevations}
    activities_by_id = {str(run.get("id")): run for run in existing_activities if run.get("id")}
    activities_by_id.update({str(run["id"]): run for run in retrieved_activities if run.get("id")})
    activities = sorted(activities_by_id.values(), key=lambda run: (int(run.get("startedAt") or 0), str(run.get("id"))))
    # A fresh stream may omit an activity which was manually preserved in the
    # embedded cache (for example an indoor/no-GPS session).  For every date
    # returned by the stream, rebuild its daily totals from the merged
    # activities so a later activity cannot overwrite an earlier one.
    retrieved_days = {str(run.get("date")) for run in retrieved_activities if run.get("date")}
    for day in retrieved_days:
        day_runs = [run for run in activities if str(run.get("date")) == day]
        total_km = sum(float(run.get("distance") or 0) for run in day_runs)
        total_ascent = sum(float(run.get("elevation") or 0) for run in day_runs)
        if total_km > 0:
            distances[day] = math.floor(total_km + 0.5)
        if total_ascent > 0:
            elevations[day] = math.floor(total_ascent + 0.5)
    # Build pace points from the merged activity list too, preserving any
    # cached activity absent from a partial Suunto response.
    paces = [{"date": run["date"], "pace": run["pace"]} for run in activities if run.get("date") and run.get("pace") is not None]
    return (
        dict(sorted(distances.items())),
        dict(sorted(elevations.items())),
        sorted(paces, key=lambda run: (str(run.get("date")), float(run.get("pace") or 0))),
        activities,
    )


def update_index(run_distances: dict[str, int], run_elevations: dict[str, int], run_paces: list[dict[str, float | str]], run_activities: list[dict[str, float | str]], bedtimes: dict[str, int], bedtime_labels: dict[str, str]) -> bool:
    html = INDEX.read_text()
    existing_distances, existing_elevations, existing_paces, existing_activities = load_index_run_history(html)
    run_distances, run_elevations, run_paces, run_activities = merge_run_history(
        existing_distances, existing_elevations, existing_paces,
        run_distances, run_elevations, run_paces,
        existing_activities, run_activities,
    )
    required_dynamic_consumers = [
        "function monthRunTotal(totalYear, month)",
        "function renderDistanceChart()",
        "cumulativeSeries(runDistances, year)",
        "cumulativeSeries(runElevations, year)",
        "function renderElevationChart()",
        "function renderUpcomingRaces()",
        "function isRaceEvent(event)",
        "renderUpcomingRaces();",
        "function renderHealthCharts()",
        "health-data.json",
        "const stretchStreaks =",
        "stretch-streak",
        "const bedtimes =",
        "renderBedtimeHeatmap();",
        "const WorkoutAudio =",
        "function resolveEndLabels(",
        "function renderRunProfileChart()",
        "window.clawjcalActuals =",
    ]
    missing = [needle for needle in required_dynamic_consumers if needle not in html]
    if missing:
        raise RuntimeError(
            "index.html no longer derives monthly totals/chart from runDistances; "
            f"missing: {', '.join(missing)}"
        )

    replacement = "    const runDistances = " + json.dumps(run_distances, indent=6).replace("\n", "\n    ") + ";"
    pattern = re.compile(r"    const runDistances = \{.*?\};", re.S)
    updated, count = pattern.subn(replacement, html, count=1)
    if count != 1:
        raise RuntimeError("Could not find exactly one runDistances block in index.html")

    elevation_replacement = "    const runElevations = " + json.dumps(run_elevations, indent=6).replace("\n", "\n    ") + ";"
    elevation_pattern = re.compile(r"    const runElevations = \{.*?\};", re.S)
    updated, elevation_count = elevation_pattern.subn(elevation_replacement, updated, count=1)
    if elevation_count != 1:
        raise RuntimeError("Could not find exactly one runElevations block in index.html")

    activities_replacement = "    const runActivities = " + json.dumps(run_activities, indent=6).replace("\n", "\n    ") + ";"
    activities_pattern = re.compile(r"    const runActivities = \[.*?\];", re.S)
    updated, activities_count = activities_pattern.subn(activities_replacement, updated, count=1)
    if activities_count != 1:
        raise RuntimeError("Could not find exactly one runActivities block in index.html")

    pace_replacement = "    const runPaces = " + json.dumps(run_paces, indent=6).replace("\n", "\n    ") + ";"
    pace_pattern = re.compile(r"    const runPaces = \[.*?\];", re.S)
    updated, pace_count = pace_pattern.subn(pace_replacement, updated, count=1)
    if pace_count != 1:
        raise RuntimeError("Could not find exactly one runPaces block in index.html")
    bedtime_replacement = "    const bedtimes = " + json.dumps(bedtimes, indent=6).replace("\n", "\n    ") + ";"
    bedtime_pattern = re.compile(r"    const bedtimes = \{.*?\};", re.S)
    updated, bedtime_count = bedtime_pattern.subn(bedtime_replacement, updated, count=1)
    if bedtime_count != 1:
        raise RuntimeError("Could not find exactly one bedtimes block in index.html")

    bedtime_label_replacement = "    const bedtimeLabels = " + json.dumps(bedtime_labels, indent=6).replace("\n", "\n    ") + ";"
    bedtime_label_pattern = re.compile(r"    const bedtimeLabels = \{.*?\};", re.S)
    updated, bedtime_label_count = bedtime_label_pattern.subn(bedtime_label_replacement, updated, count=1)
    if bedtime_label_count != 1:
        raise RuntimeError("Could not find exactly one bedtimeLabels block in index.html")

    if updated == html:
        return False
    INDEX.write_text(updated)
    return True


def update_stretch_streaks() -> bool:
    before = INDEX.read_text()
    script = REPO / "scripts" / "update_stretch_streaks.py"
    run([str(script)], cwd=REPO)
    return INDEX.read_text() != before


def git_commit_push() -> None:
    run(["git", "add", "index.html", "health-data.json", "scripts/update_run_distances.py", "scripts/update_stretch_streaks.py", "sw.js"], cwd=REPO)
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO)
    if diff.returncode == 0:
        print("No calendar changes to commit.")
        return
    run(["git", "commit", "-m", "Update Suunto run distances"], cwd=REPO)
    # Other calendar updates can land while Suunto data is being fetched.
    # Rebase the generated commit before publishing rather than failing the run.
    run(["git", "pull", "--rebase", "origin", "main"], cwd=REPO)
    run(["git", "push"], cwd=REPO)


def main() -> int:
    if not SUUNTOOL.exists():
        raise FileNotFoundError(f"Missing suuntool at {SUUNTOOL}")
    pull_workouts()
    distances, elevations, paces, activities = load_running_totals()
    bedtimes, bedtime_labels = load_bedtimes()
    changed = update_index(distances, elevations, paces, activities, bedtimes, bedtime_labels)
    stretch_changed = update_stretch_streaks()
    health_changed = write_health_chart_data()
    print(f"Loaded {len(distances)} run-distance days, {len(elevations)} elevation days, {len(paces)} runs with pace, and {len(bedtimes)} bedtime days for {YEAR}.")
    print(f"Stretch streak badges {'updated' if stretch_changed else 'already up to date'}.")
    print(f"Health chart data {'updated' if health_changed else 'already up to date'}.")
    if changed or stretch_changed or health_changed:
        git_commit_push()
    else:
        print("index.html already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
