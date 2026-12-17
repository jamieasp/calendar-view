// Coach cap overlay for ClawjCal — Training Tilt activities from Matt Buck.
//
// Data file: coach-plan.json (refreshed daily by the sync job, never edited
// by hand). Shape:
//   {
//     "updated": "2026-10-28T07:00:00Z",
//     "source": "Training Tilt — Matt Buck, Running Adventures",
//     "days": {
//       "2026-10-29": [
//         { "title": "Easy run 45 min", "detail": "Coach notes…",
//           "url": "https://runningadventures.trainingtiltapp.com/…" }
//       ]
//     }
//   }
//
// Running sessions also carry "rpe" (Planned Perceived Exertion, out of 10),
// rendered in the modal as "PPE: 3/10". Other session types omit it.
//
// Any day with one or more activities gets a 🧢 in its calendar tile.
// Planned "X km" running titles are compared against actual Suunto runs exposed
// on window.clawjcalActuals (runActivities / runDistances / absStreaks) to show
// adherence (✓ / partial / missed) on the tile and inside the modal.
// Tapping the cap opens a modal with what Matt scheduled, actual vs. planned
// progress, the coach's extra info, and a link to Training Tilt.
// This deliberately does NOT duplicate the plan into the events array:
// Training Tilt stays the system of record; the calendar only marks the day.
(function () {
  var DATA_URL = "coach-plan.json";
  var plan = null;
  var lastTrigger = null;
  var cachedActualsRef = null;
  var cachedRunsByDate = null;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function safeHttpUrl(url) {
    var s = String(url == null ? "" : url).trim();
    return /^https?:\/\//i.test(s) ? s : "";
  }

  function localTodayIso() {
    var d = new Date();
    var m = String(d.getMonth() + 1).padStart(2, "0");
    var day = String(d.getDate()).padStart(2, "0");
    return d.getFullYear() + "-" + m + "-" + day;
  }

  function prettyDate(iso) {
    try {
      var parts = iso.split("-");
      var d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]), 12);
      return d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
    } catch (e) {
      return iso;
    }
  }

  function fmtKm(n) {
    if (!Number.isFinite(n)) return "0";
    var rounded = Math.round(n * 10) / 10;
    return rounded % 1 === 0 ? String(rounded) : rounded.toFixed(1);
  }

  function fmtPace(minPerKm) {
    if (!Number.isFinite(minPerKm) || minPerKm <= 0) return "";
    var totalSec = Math.round(minPerKm * 60);
    var mins = Math.floor(totalSec / 60);
    var secs = totalSec % 60;
    return mins + ":" + String(secs).padStart(2, "0") + "/km";
  }

  function parsePlannedKm(title) {
    var s = String(title || "");
    var m = s.match(/(\d+(?:\.\d+)?)(?:\s*[-–]\s*(\d+(?:\.\d+)?))?\s*k(?:m)?\b/i);
    if (!m) return 0;
    var low = parseFloat(m[1]);
    return Number.isFinite(low) && low > 0 ? low : 0;
  }

  function isStrengthTitle(title) {
    return /strength|core|gym|abs|mobility|conditioning|pilates/i.test(String(title || ""));
  }

  function getActuals() {
    return (typeof window !== "undefined" && window.clawjcalActuals) || null;
  }

  function getRunsByDate() {
    var actuals = getActuals();
    if (!actuals) return {};
    if (actuals === cachedActualsRef && cachedRunsByDate) return cachedRunsByDate;
    var map = {};
    var acts = Array.isArray(actuals.runActivities) ? actuals.runActivities : [];
    for (var i = 0; i < acts.length; i++) {
      var r = acts[i];
      if (!r || !r.date) continue;
      var dist = Number(r.distance);
      if (!Number.isFinite(dist) || dist <= 0) continue;
      var elev = Number(r.elevation);
      var pace = Number(r.pace);
      if (!map[r.date]) {
        map[r.date] = { distance: 0, elevation: 0, paceWeighted: 0, paceDist: 0, count: 0 };
      }
      map[r.date].distance += dist;
      if (Number.isFinite(elev) && elev > 0) map[r.date].elevation += elev;
      if (Number.isFinite(pace) && pace > 0 && pace < 40) {
        map[r.date].paceWeighted += pace * dist;
        map[r.date].paceDist += dist;
      }
      map[r.date].count += 1;
    }
    Object.keys(map).forEach(function (k) {
      var entry = map[k];
      entry.pace = entry.paceDist > 0 ? entry.paceWeighted / entry.paceDist : 0;
    });
    var rd = actuals.runDistances || {};
    var re = actuals.runElevations || {};
    Object.keys(rd).forEach(function (k) {
      if (!map[k]) {
        var dVal = Number(rd[k]);
        if (Number.isFinite(dVal) && dVal > 0) {
          var eVal = Number(re[k]);
          map[k] = {
            distance: dVal,
            elevation: Number.isFinite(eVal) && eVal > 0 ? eVal : 0,
            pace: 0,
            count: 1
          };
        }
      }
    });
    cachedActualsRef = actuals;
    cachedRunsByDate = map;
    return map;
  }

  function evaluateAdherence(iso, plannedKm, todayIso) {
    var runs = getRunsByDate();
    var run = runs[iso] || null;
    var actualKm = run ? run.distance : 0;
    var ratio = plannedKm > 0 ? actualKm / plannedKm : 0;
    if (plannedKm <= 0) {
      return { status: "none", symbol: "", label: "", plannedKm: 0, actualKm: actualKm, ratio: 0, run: run };
    }
    if (ratio >= 0.9) {
      return { status: "done", symbol: "✓", label: "Done", plannedKm: plannedKm, actualKm: actualKm, ratio: ratio, run: run };
    }
    if (actualKm > 0) {
      return { status: "partial", symbol: "◐", label: "Partial", plannedKm: plannedKm, actualKm: actualKm, ratio: ratio, run: run };
    }
    if (iso < todayIso) {
      return { status: "missed", symbol: "✕", label: "Missed", plannedKm: plannedKm, actualKm: 0, ratio: 0, run: null };
    }
    return {
      status: "pending",
      symbol: "",
      label: iso === todayIso ? "Planned today" : "",
      plannedKm: plannedKm,
      actualKm: 0,
      ratio: 0,
      run: null
    };
  }

  function evaluateDay(iso, acts) {
    var todayIso = localTodayIso();
    var totalPlanned = 0;
    var plannedRunCount = 0;
    var hasStrength = false;
    for (var i = 0; i < acts.length; i++) {
      var km = parsePlannedKm(acts[i].title);
      if (km > 0) {
        totalPlanned += km;
        plannedRunCount += 1;
      } else if (isStrengthTitle(acts[i].title)) {
        hasStrength = true;
      }
    }
    var actuals = getActuals();
    var strengthDone = Boolean(actuals && actuals.absStreaks && actuals.absStreaks[iso]);
    if (totalPlanned > 0) {
      var res = evaluateAdherence(iso, totalPlanned, todayIso);
      res.plannedRunCount = plannedRunCount;
      res.strengthDone = strengthDone;
      return res;
    }
    if (hasStrength && strengthDone) {
      return {
        status: "done",
        symbol: "✓",
        label: "Strength logged",
        plannedKm: 0,
        actualKm: 0,
        ratio: 1,
        run: null,
        plannedRunCount: 0,
        strengthDone: true
      };
    }
    return {
      status: "none",
      symbol: "",
      label: "",
      plannedKm: 0,
      actualKm: 0,
      ratio: 0,
      run: null,
      plannedRunCount: 0,
      strengthDone: strengthDone
    };
  }

  function renderAdherenceHtml(ev, isMultiRunDay) {
    if (!ev || ev.status === "none") return "";
    if (ev.status === "pending" && !ev.label) return "";
    var pct = ev.plannedKm > 0 ? Math.round(ev.ratio * 100) : 0;
    var fillPct = Math.min(100, Math.max(0, pct));
    var bits = [];
    if (ev.actualKm > 0) {
      bits.push(fmtKm(ev.actualKm) + " / " + fmtKm(ev.plannedKm) + " km");
      if (ev.status === "partial") bits.push(pct + "%");
      if (ev.run && ev.run.elevation >= 10) bits.push("↗ " + Math.round(ev.run.elevation).toLocaleString("en-GB") + " m");
      if (ev.run && ev.run.pace > 0) bits.push(fmtPace(ev.run.pace));
      if (isMultiRunDay) bits.push("day total");
      else if (ev.run && ev.run.count > 1) bits.push(ev.run.count + " runs");
    } else if (ev.status === "missed") {
      bits.push("0 / " + fmtKm(ev.plannedKm) + " km logged");
    } else if (ev.status === "pending") {
      bits.push(fmtKm(ev.plannedKm) + " km · awaiting Suunto sync");
    }
    var pill = '<span class="coach-adh-pill is-' + ev.status + '">' +
      (ev.symbol ? '<span aria-hidden="true">' + ev.symbol + "</span> " : "") +
      esc(ev.label) + "</span>";
    var stats = bits.length ? '<span class="coach-adh-stats">' + esc(bits.join(" · ")) + "</span>" : "";
    var bar = ev.plannedKm > 0 && ev.status !== "pending"
      ? '<div class="coach-adh-bar" aria-hidden="true"><div class="coach-adh-fill is-' + ev.status + '" style="width:' + fillPct + '%"></div></div>'
      : "";
    return '<div class="coach-adh"><div class="coach-adh-row">' + pill + stats + "</div>" + bar + "</div>";
  }

  function ensureStyles() {
    if (document.getElementById("coach-cap-styles")) return;
    var st = document.createElement("style");
    st.id = "coach-cap-styles";
    st.textContent =
      ".coach-cap{position:relative;background:none;border:0;min-width:28px;min-height:28px;padding:4px 6px;margin:-4px -4px -4px 0;display:inline-flex;align-items:center;justify-content:center;font-size:1rem;line-height:1;cursor:pointer;-webkit-tap-highlight-color:transparent;border-radius:6px;}" +
      ".coach-cap:active{transform:scale(0.9);}" +
      ".coach-cap-badge{position:absolute;right:1px;top:1px;width:13px;height:13px;border-radius:999px;display:flex;align-items:center;justify-content:center;font-size:0.55rem;font-weight:900;line-height:1;color:#fff;border:1.5px solid var(--paper,#fffdf8);pointer-events:none;box-shadow:0 1px 2px rgba(0,0,0,0.18);}" +
      ".coach-cap-badge.is-done{background:#1b7f4b;}" +
      ".coach-cap-badge.is-partial{background:#b76e00;}" +
      ".coach-cap-badge.is-missed{background:#b83b3b;}" +
      ".coach-modal-backdrop{position:fixed;inset:0;background:rgba(23,32,42,0.55);z-index:9998;display:flex;align-items:flex-end;justify-content:center;padding:16px;}" +
      "@media(min-width:500px){.coach-modal-backdrop{align-items:center;}}" +
      ".coach-modal{background:var(--paper,#fffdf8);color:var(--ink,#17202a);border:1px solid var(--line,#ded6c8);border-radius:16px;width:min(100%,430px);max-height:80vh;overflow:auto;padding:20px;box-shadow:0 12px 40px rgba(0,0,0,0.25);}" +
      ".coach-modal-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:4px;}" +
      ".coach-modal-head h2{margin:0;font-size:1.05rem;}" +
      ".coach-modal-close{background:none;border:0;font-size:1.4rem;line-height:1;cursor:pointer;color:var(--muted,#5e584e);padding:2px 6px;}" +
      ".coach-modal-sub{color:var(--muted,#5e584e);font-size:0.85rem;margin:0 0 14px;}" +
      ".coach-modal-act{border-top:1px solid var(--line,#ded6c8);padding:12px 0;}" +
      ".coach-modal-act:first-of-type{border-top:0;padding-top:4px;}" +
      ".coach-modal-act h3{margin:0 0 6px;font-size:0.98rem;}" +
      ".coach-modal-rpe{margin:0 0 8px;font-size:0.9rem;font-weight:700;}" +
      ".coach-adh{margin:0 0 10px;}" +
      ".coach-adh-row{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;}" +
      ".coach-adh-pill{display:inline-flex;align-items:center;gap:3px;padding:2px 8px;border-radius:999px;font-size:0.78rem;font-weight:800;line-height:1.35;}" +
      ".coach-adh-pill.is-done{background:rgba(27,127,75,0.14);color:#14633a;}" +
      ".coach-adh-pill.is-partial{background:rgba(183,110,0,0.15);color:#8a5200;}" +
      ".coach-adh-pill.is-missed{background:rgba(184,59,59,0.14);color:#912a2a;}" +
      ".coach-adh-pill.is-pending{background:rgba(23,32,42,0.07);color:var(--muted,#5e584e);}" +
      ".coach-adh-stats{font-size:0.82rem;color:var(--muted,#5e584e);font-weight:600;}" +
      ".coach-adh-bar{height:5px;border-radius:999px;background:rgba(23,32,42,0.08);overflow:hidden;margin-top:6px;}" +
      ".coach-adh-fill{height:100%;border-radius:999px;}" +
      ".coach-adh-fill.is-done{background:#1b7f4b;}" +
      ".coach-adh-fill.is-partial{background:#b76e00;}" +
      ".coach-adh-fill.is-missed{background:#b83b3b;}" +
      ".coach-modal-act p{margin:0 0 10px;white-space:pre-wrap;font-size:0.92rem;line-height:1.45;}" +
      ".coach-modal-link{display:inline-block;padding:9px 14px;border-radius:999px;background:rgba(255,226,77,0.38);color:var(--ink,#17202a);font-weight:800;font-size:0.9rem;text-decoration:none;}" +
      ".coach-modal-link:active{transform:translateY(1px);}";
    document.head.appendChild(st);
  }

  function closeModal() {
    var el = document.getElementById("coach-modal-backdrop");
    if (el) el.remove();
    document.removeEventListener("keydown", onKey);
    if (lastTrigger && typeof lastTrigger.focus === "function" && lastTrigger.isConnected) {
      lastTrigger.focus();
    }
    lastTrigger = null;
  }

  function onKey(e) {
    if (e.key === "Escape") closeModal();
  }

  function openModal(iso, acts, triggerEl) {
    ensureStyles();
    closeModal();
    lastTrigger = triggerEl || document.activeElement;
    var todayIso = localTodayIso();
    var dayEval = evaluateDay(iso, acts);
    var isMultiRunDay = dayEval.plannedRunCount > 1;
    var blocks = acts.map(function (a) {
      var km = parsePlannedKm(a.title);
      var adhHtml = "";
      if (km > 0) {
        var ev = isMultiRunDay ? dayEval : evaluateAdherence(iso, km, todayIso);
        adhHtml = renderAdherenceHtml(ev, isMultiRunDay);
      } else if (isStrengthTitle(a.title) && dayEval.strengthDone) {
        adhHtml = '<div class="coach-adh"><div class="coach-adh-row">' +
          '<span class="coach-adh-pill is-done"><span aria-hidden="true">✓</span> Strength logged</span>' +
          "</div></div>";
      }
      var rpe = (a.rpe !== undefined && a.rpe !== null && a.rpe !== "")
        ? '<p class="coach-modal-rpe">PPE: ' + esc(a.rpe) + '/10</p>'
        : "";
      var detail = a.detail ? "<p>" + esc(a.detail) + "</p>" : "";
      var url = safeHttpUrl(a.url);
      var link = url
        ? '<a class="coach-modal-link" href="' + esc(url) + '" target="_blank" rel="noopener">Open in Training Tilt ↗</a>'
        : "";
      return '<div class="coach-modal-act"><h3>' + esc(a.title || "Coach session") + "</h3>" + adhHtml + rpe + detail + link + "</div>";
    }).join("");
    var wrap = document.createElement("div");
    wrap.id = "coach-modal-backdrop";
    wrap.className = "coach-modal-backdrop";
    wrap.innerHTML =
      '<div class="coach-modal" role="dialog" aria-modal="true" aria-label="Coach session">' +
      '<div class="coach-modal-head"><h2>🧢 Coach session</h2>' +
      '<button class="coach-modal-close" type="button" aria-label="Close">×</button></div>' +
      '<p class="coach-modal-sub">' + esc(prettyDate(iso)) + " · planned by Matt</p>" +
      blocks +
      "</div>";
    wrap.addEventListener("click", function (e) {
      if (e.target === wrap) closeModal();
    });
    var closeBtn = wrap.querySelector(".coach-modal-close");
    closeBtn.addEventListener("click", closeModal);
    document.body.appendChild(wrap);
    document.addEventListener("keydown", onKey);
    closeBtn.focus();
  }

  function applyBadge(cap, iso, acts) {
    var ev = evaluateDay(iso, acts);
    var suffix = "";
    if (ev.status === "done" && ev.plannedKm > 0) {
      suffix = " — Done: " + fmtKm(ev.actualKm) + " / " + fmtKm(ev.plannedKm) + " km";
    } else if (ev.status === "done" && ev.strengthDone) {
      suffix = " — Strength logged";
    } else if (ev.status === "partial") {
      suffix = " — Partial: " + fmtKm(ev.actualKm) + " / " + fmtKm(ev.plannedKm) + " km";
    } else if (ev.status === "missed") {
      suffix = " — Missed: 0 / " + fmtKm(ev.plannedKm) + " km";
    }
    var summary = "Coach session: " + acts.map(function (a) { return a.title; }).join(", ") + suffix;
    cap.title = summary;
    cap.setAttribute("aria-label", summary);
    var badge = cap.querySelector(".coach-cap-badge");
    if (ev.symbol) {
      if (!badge) {
        badge = document.createElement("span");
        badge.setAttribute("aria-hidden", "true");
        cap.appendChild(badge);
      }
      badge.className = "coach-cap-badge is-" + ev.status;
      badge.textContent = ev.symbol;
    } else if (badge) {
      badge.remove();
    }
  }

  function decorate() {
    if (!plan || !plan.days) return;
    var cells = document.querySelectorAll('#calendar .day[data-iso]');
    cells.forEach(function (cell) {
      var iso = cell.getAttribute("data-iso");
      var acts = plan.days[iso];
      var row = cell.querySelector(".date-row");
      if (!row) return;
      var existing = row.querySelector(".coach-cap");
      if (acts && acts.length) {
        if (!existing) {
          var cap = document.createElement("button");
          cap.className = "coach-cap";
          cap.type = "button";
          cap.textContent = "🧢";
          cap.addEventListener("click", function (ev) {
            ev.stopPropagation();
            openModal(iso, plan.days[iso] || acts, cap);
          });
          row.appendChild(cap);
          applyBadge(cap, iso, acts);
        } else {
          applyBadge(existing, iso, acts);
        }
      } else if (existing) {
        existing.remove();
      }
    });
  }

  function load() {
    fetch(DATA_URL, { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (json) {
        if (json && json.days) {
          plan = json;
          decorate();
        }
      })
      .catch(function () { /* no coach data yet — tiles simply show no caps */ });
  }

  function init() {
    ensureStyles();
    var grid = document.getElementById("calendar");
    if (grid && "MutationObserver" in window) {
      // renderCalendar rebuilds the grid (view switches, history expand);
      // re-decorate whenever its direct children change.
      new MutationObserver(function () { decorate(); }).observe(grid, { childList: true });
    }
    load();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
