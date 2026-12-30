/* 접수 마감 전에 — v10 계산기 + 주간 변동 워치리스트 (바닐라 JS, 같은 출처의 스냅샷 메타 data/week_meta.json만 확인)
   데이터: index.html 안의 <script type="application/json" id="site-data">
   판별 규칙은 index.html·e/ 페이지에 적힌 것과 동일하게 계산합니다.
   상태 처리: 5초 타임아웃(fetchWithTimeout) · API/네트워크 오류 + 재시도 · 빈 결과 + 초기화 · 8일 경과 스냅샷 만료 배너 */
(function () {
  "use strict";

  var DATA_EL = document.getElementById("site-data");
  if (!DATA_EL) return;
  var DATA;
  try { DATA = JSON.parse(DATA_EL.textContent); } catch (e) { DATA = null; }

  var BADGE_LABEL = { ok: "추천", warn: "주의", next: "다음 회차", pre: "공고 전" };
  var GR = "https://www.genrank.com/ko-kr";
  var GR_ENC = GR;

  // ── 날짜 (Asia/Seoul 기준 오늘, 날짜는 UTC 자정으로 계산)
  function todayKST() {
    try {
      var parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
      return parts;
    } catch (e) {
      var d = new Date(); var m = String(d.getMonth() + 1).padStart(2, "0"); var dd = String(d.getDate()).padStart(2, "0");
      return d.getFullYear() + "-" + m + "-" + dd;
    }
  }
  function toUTC(iso) { var p = iso.split("-"); return Date.UTC(+p[0], +p[1] - 1, +p[2]); }
  function diffDays(a, b) { return Math.round((toUTC(a) - toUTC(b)) / 86400000); }
  function addDays(iso, n) { var t = toUTC(iso) + n * 86400000; var d = new Date(t); return d.getUTCFullYear() + "-" + String(d.getUTCMonth() + 1).padStart(2, "0") + "-" + String(d.getUTCDate()).padStart(2, "0"); }
  function wd(iso) { var d = new Date(toUTC(iso)); return ["일", "월", "화", "수", "목", "금", "토"][d.getUTCDay()]; }
  function fmtMD(iso) { var p = iso.split("-"); return (+p[1]) + "/" + (+p[2]) + "(" + wd(iso) + ")"; }
  function fmtKR(iso) { var p = iso.split("-"); return p[0] + "년 " + (+p[1]) + "월 " + (+p[2]) + "일(" + wd(iso) + ")"; }
  function dday(n) { return n === 0 ? "D-DAY" : (n > 0 ? "D-" + n : "D+" + (-n)); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]; }); }
  function encPath(s) { return encodeURIComponent(String(s)); }
  function grE(slug) { return GR_ENC + "/e/" + encPath(slug); }

  if (!DATA) {
    var fb = document.getElementById("calcSummary");
    if (fb) fb.textContent = "계산기 데이터를 읽지 못했습니다. 위의 정적 판별표(" + (DATA.as_of || "") + " 기준)를 이용해 주세요.";
    var st0 = document.getElementById("dataStatus");
    if (st0) { st0.hidden = false; st0.className = "data-status ds-error"; st0.dataset.state = "error"; st0.innerHTML = '<span class="ds-dot" aria-hidden="true"></span><div class="ds-body"><b class="ds-title">계산기 데이터를 읽지 못했습니다</b><span class="ds-detail">위의 정적 판별표(" + (DATA.as_of || "") + " 기준)는 그대로 사용할 수 있습니다. 페이지를 새로 고쳐 다시 시도해 주세요.</span></div>'; }
    return;
  }

  var EXAMS = DATA.exams || [];
  var EXAM_BY_SLUG = {};
  EXAMS.forEach(function (e) { EXAM_BY_SLUG[e.slug] = e; });

  // ── 상태
  var state = {
    today: todayKST(),
    hours: 2,
    group: "all",
    query: "",
    selected: null,
    roundIdx: {},
    watch: []
  };
  try {
    var wq = (typeof URLSearchParams !== "undefined") ? new URLSearchParams(location.search).get("watch") : null;
    if (wq) state.watch = wq.split(",").filter(function (sl) { return !!EXAM_BY_SLUG[sl]; });
    else {
      var wl = JSON.parse(localStorage.getItem("v10_watch") || "[]");
      if (wl instanceof Array) state.watch = wl.filter(function (sl) { return !!EXAM_BY_SLUG[sl]; });
    }
  } catch (e) { state.watch = []; }
  try {
    var saved = parseFloat(localStorage.getItem("v9_hours"));
    if (!isNaN(saved) && saved >= 0.5 && saved <= 6) state.hours = saved;
  } catch (e) { /* 저장소 접근 불가 시 기본값 */ }

  // ── 규칙 (서버 빌드와 동일)
  function nextRoundIndex(exam, today) {
    var rounds = exam.rounds || [];
    for (var i = 0; i < rounds.length; i++) {
      var r = rounds[i];
      var eff = r.alt_reg_end && r.alt_reg_end > r.reg_end ? r.alt_reg_end : r.reg_end;
      if (eff >= today && r.exam_date >= today) return i;
    }
    return null;
  }
  function judge(exam, rnd, today, h) {
    var req = exam.recommended_hours;
    if (exam.date_status === "공고 전" || !rnd) {
      return { badge: "pre", label: BADGE_LABEL.pre, reason: "시행기관 2027년 일정 공고 전 — 공고되면 계산합니다.", days: null, regDays: null, avail: null, req: req, ratio: null, short: 0 };
    }
    var days = diffDays(rnd.exam_date, today);
    var regDays = diffDays(rnd.reg_end, today);
    var eff = rnd.alt_reg_end && rnd.alt_reg_end > rnd.reg_end ? rnd.alt_reg_end : rnd.reg_end;
    var deadlineDays = diffDays(eff, today);
    var avail = Math.round(days * h);
    var ratio = req ? avail / req : 0;
    var badge, reason;
    if (avail < req) {
      badge = "next";
      reason = "확보 " + avail + "h < 권장 " + req + "h — " + (req - avail) + "h 부족";
    } else if (ratio < 1.2) {
      badge = "warn";
      reason = "확보 " + avail + "h ≥ 권장 " + req + "h이지만 여유 20% 미만(" + Math.round(ratio * 100) + "%)";
    } else if (regDays < 0) {
      badge = "warn";
      reason = "정기접수 마감(D" + regDays + ") · 추가접수 D-" + deadlineDays + "만 남음";
    } else if (regDays < 14) {
      badge = "warn";
      reason = "확보 " + avail + "h ≥ 권장×1.2이지만 원서접수 마감이 D-" + regDays + "(14일 미만)";
    } else {
      badge = "ok";
      reason = "확보 " + avail + "h ≥ 권장 " + req + "h×1.2(" + Math.round(req * 1.2) + "h) · 접수 마감 D-" + regDays;
    }
    return { badge: badge, label: BADGE_LABEL[badge], reason: reason, days: days, regDays: regDays, deadlineDays: deadlineDays, avail: avail, req: req, ratio: ratio, short: Math.max(0, req - avail) };
  }

  function badgeHtml(kind, text) { return '<span class="badge badge-' + kind + '">' + esc(text || BADGE_LABEL[kind]) + "</span>"; }

  // ── 워치리스트 (localStorage + ?watch= 공유 링크)
  function isWatched(slug) { return state.watch.indexOf(slug) !== -1; }
  function saveWatch() {
    try { localStorage.setItem("v10_watch", JSON.stringify(state.watch)); } catch (e) {}
    try {
      var u = new URL(location.href);
      if (state.watch.length) u.searchParams.set("watch", state.watch.join(",")); else u.searchParams.delete("watch");
      history.replaceState(null, "", u.toString());
    } catch (e) {}
  }
  function toggleWatch(slug) {
    if (!EXAM_BY_SLUG[slug]) return;
    var i = state.watch.indexOf(slug);
    if (i === -1) state.watch.push(slug); else state.watch.splice(i, 1);
    saveWatch();
    renderTable(); renderWatch(); renderDetail();
    toast(i === -1 ? "워치리스트에 저장했습니다 — 이번 주 변동을 여기에 모아 보여 줍니다" : "워치리스트에서 뺐습니다");
  }

  function weekChangesForExam(e) {
    var out = [];
    var W = DATA.weekly || {};
    var catKey = (e.genrank && e.genrank.category_key) || "";
    (W.ai_changes || []).forEach(function (c) { if (c.cat === catKey) out.push(c.model + ": " + (c.prev || "—") + " → " + c.cur); });
    return out;
  }
  function prepWeekLine(p) {
    var b = [];
    if (p.prev_rank != null && p.prev_rank !== p.rank) b.push("순위 " + p.prev_rank + "→" + p.rank + " (" + (p.rank_delta > 0 ? "▲" : "▼") + Math.abs(p.rank_delta) + ")");
    if (p.mention_delta) b.push("언급률 " + (p.mention_delta > 0 ? "+" : "") + p.mention_delta + "%p");
    if (p.first_gained && p.first_gained.length) b.push("AI 1순위 획득: " + p.first_gained.join(", "));
    if (p.first_lost && p.first_lost.length) b.push("AI 1순위 상실: " + p.first_lost.join(", "));
    return b.length ? "이번 주 변동: " + b.join(" · ") : "이번 주 변동 없음";
  }
  function renderWatch() {
    var panel = document.getElementById("watchPanel"), list = document.getElementById("watchList"), meta = document.getElementById("watchMeta"), empty = document.getElementById("watchEmpty");
    if (!panel || !list) return;
    panel.hidden = false;
    var W = DATA.weekly || {};
    var nextR = W.next_refresh || DATA.next_refresh;
    var w = state.watch;
    meta.textContent = w.length + "개 저장 · 다음 갱신 " + nextR + " (D-" + diffDays(nextR, state.today) + ") · 매주 일요일 새 변동 반영";
    if (empty) empty.hidden = w.length > 0;
    list.innerHTML = w.map(function (slug) {
      var e = EXAM_BY_SLUG[slug]; if (!e) return "";
      var idx = nextRoundIndex(e, state.today); var rnd = idx == null ? null : e.rounds[idx];
      var j = judge(e, rnd, state.today, state.hours);
      var chg = weekChangesForExam(e);
      var prepBits = (e.prep || []).filter(function (p) { return (p.rank_delta || 0) !== 0 || (p.mention_delta || 0) !== 0 || (p.first_gained && p.first_gained.length) || (p.first_lost && p.first_lost.length); }).map(function (p) {
        var b = [];
        if (p.rank_delta) b.push((p.rank_delta > 0 ? "▲" : "▼") + Math.abs(p.rank_delta) + "위");
        if (p.mention_delta) b.push("언급률 " + (p.mention_delta > 0 ? "+" : "") + p.mention_delta + "%p");
        if (p.first_gained && p.first_gained.length) b.push("1순위 획득 " + p.first_gained.join(","));
        if (p.first_lost && p.first_lost.length) b.push("1순위 상실 " + p.first_lost.join(","));
        return esc(p.name) + " " + b.join(" ");
      });
      var chParts = [];
      if (chg.length) chParts.push("AI 1순위 변경 " + chg.join(" / "));
      if (prepBits.length) chParts.push(prepBits.join(" · "));
      var chHtml = chParts.length ? '<span class="wi-chg">이번 주 변동 · ' + esc(chParts.join(" · ")) + '</span>' : '<span class="wi-chg flat">이번 주 변동 없음</span>';
      return '<div class="watch-item">' +
        '<div class="wi-main"><button type="button" class="watch-btn is-on" data-watch="' + slug + '" aria-pressed="true" aria-label="' + esc(e.short) + ' 워치리스트에서 빼기" title="빼기">★</button>' +
        '<a class="wi-name" href="e/' + slug + '/"><b>' + esc(e.short) + '</b></a>' + badgeHtml(j.badge) +
        '<span class="wi-when">' + (rnd ? '접수 마감 ' + fmtMD(rnd.reg_end) + ' ' + dday(j.regDays) + ' · 시험 ' + fmtMD(rnd.exam_date) + ' ' + dday(j.days) + ' · ' + j.avail + 'h/' + j.req + 'h' : '공고 전') + '</span>' +
        '<button type="button" class="row-btn wi-open" data-pick="' + slug + '">상세</button></div>' + chHtml + '</div>';
    }).join("");
  }

  // ── 검색·필터 매칭 (빈 결과 상태까지)
  function matchesQuery(exam, q) {
    if (!q) return true;
    var hay = [exam.short, exam.name, exam.group, exam.issuer].concat((exam.prep || []).map(function (p) { return p.name; })).join(" ").toLowerCase();
    return q.toLowerCase().split(/\s+/).every(function (tok) { return hay.indexOf(tok) !== -1; });
  }

  function resetFilters() {
    state.group = "all";
    state.query = "";
    var input = document.getElementById("examSearch");
    if (input) input.value = "";
    renderAll();
  }

  // ── 현재 회차
  function currentRoundIdx(exam) {
    if (state.roundIdx[exam.slug] != null) return state.roundIdx[exam.slug];
    return nextRoundIndex(exam, state.today);
  }

  // ── 렌더: 요약
  function renderSummary() {
    var el = document.getElementById("calcSummary");
    if (!el) return;
    var c = { ok: 0, warn: 0, next: 0, pre: 0 };
    var shown = 0;
    EXAMS.forEach(function (e) {
      if (state.group !== "all" && e.group_key !== state.group) return;
      if (!matchesQuery(e, state.query)) return;
      shown++;
      var idx = nextRoundIndex(e, state.today);
      var j = judge(e, idx == null ? null : e.rounds[idx], state.today, state.hours);
      c[j.badge]++;
    });
    if (!shown) {
      el.textContent = "조건에 맞는 시험 0개 — 검색어·시험군 필터를 초기화해 보세요.";
      return;
    }
    el.textContent = "하루 " + Number(state.hours).toFixed(1) + "시간 기준 · 오늘 " + state.today + " · " + shown + "개 시험: 추천 " + c.ok + " · 주의 " + c.warn + " · 다음 회차 " + c.next + " · 공고 전 " + c.pre;
  }

  // ── 렌더: 계산기 표
  function renderTable() {
    var watchList = document.getElementById("watchList");
  if (watchList) watchList.addEventListener("click", function (ev) {
    var wb = ev.target.closest ? ev.target.closest("[data-watch]") : null;
    if (wb) { toggleWatch(wb.dataset.watch); return; }
    var pk = ev.target.closest ? ev.target.closest("[data-pick]") : null;
    if (pk) { state.selected = pk.dataset.pick; var ex2 = EXAM_BY_SLUG[state.selected]; if (ex2 && state.roundIdx[ex2.slug] == null) { var ni2 = nextRoundIndex(ex2, state.today); if (ni2 != null) state.roundIdx[ex2.slug] = ni2; } renderTable(); renderDetail(); }
  });
  var btnWatchShare = document.getElementById("btnWatchShare");
  if (btnWatchShare) btnWatchShare.addEventListener("click", function () {
    var u;
    try { u = new URL(location.href); if (state.watch.length) u.searchParams.set("watch", state.watch.join(",")); else u.searchParams.delete("watch"); u.hash = ""; } catch (e) { u = { toString: function () { return location.href; } }; }
    copyText(u.toString(), state.watch.length ? "워치리스트 링크를 복사했습니다 — 링크를 연 사람도 같은 워치리스트를 봅니다" : "워치리스트가 비어 있어 페이지 주소만 복사했습니다");
  });
  var btnWatchClear = document.getElementById("btnWatchClear");
  if (btnWatchClear) btnWatchClear.addEventListener("click", function () {
    state.watch = []; saveWatch(); renderTable(); renderWatch();
    toast("워치리스트를 비웠습니다");
  });
  var tbody = document.getElementById("calcRows");
    if (!tbody) return;
    var rows = [];
    EXAMS.forEach(function (e) {
      if (state.group !== "all" && e.group_key !== state.group) return;
      if (!matchesQuery(e, state.query)) return;
      var idx = nextRoundIndex(e, state.today);
      var rnd = idx == null ? null : e.rounds[idx];
      var j = judge(e, rnd, state.today, state.hours);
      var selected = state.selected === e.slug;
      var prep = (e.prep || []).slice(0, 3).map(function (p) {
        return '<a class="prep-item" href="b/' + p.category_key + "/" + encPath(p.slug) + '/"><b>' + esc(p.name) + "</b><span>#" + p.rank + " · " + p.score.toFixed(1) + "점</span></a>";
      }).join("");
      if (!rnd) {
        rows.push('<tr data-exam="' + e.slug + '" class="' + (selected ? "is-selected" : "") + '"><td class="t-exam"><a class="exam-link" href="e/' + e.slug + '/"><b>' + esc(e.short) + '</b></a><span class="grp">' + esc(e.group) + '</span></td><td class="t-round"><span class="sub">공고 전</span></td><td class="t-deadline"><span class="sub">2026년 참고: 4/1~4/19</span></td><td class="t-examdate"><span class="sub">2026년 참고: 7/5 · 12/6</span></td><td class="t-budget"><span class="sub">공고 후 계산</span></td><td class="t-judge">' + badgeHtml("pre") + '</td><td class="t-prep">' + prep + '</td><td class="t-act"><button type="button" class="watch-btn' + (isWatched(e.slug) ? ' is-on' : '') + '" data-watch="' + e.slug + '" aria-pressed="' + isWatched(e.slug) + '" aria-label="' + esc(e.short) + ' 워치리스트에 저장" title="워치리스트에 저장">' + (isWatched(e.slug) ? '★' : '☆') + '</button><button type="button" class="row-btn" data-pick="' + e.slug + '">상세</button></td></tr>');
        return;
      }
      var ratioW = Math.min(100, Math.round((j.ratio || 0) * 100));
      var alt = rnd.alt_reg_end ? '<span class="sub">' + (rnd.alt_label || "추가") + " " + fmtMD(rnd.alt_reg_end) + " (D-" + diffDays(rnd.alt_reg_end, state.today) + ")</span>" : "";
      var span = rnd.exam_end && rnd.exam_end !== rnd.exam_date ? '<span class="sub">~ ' + fmtMD(rnd.exam_end) + "</span>" : "";
      rows.push('<tr data-exam="' + e.slug + '" data-group="' + e.group_key + '" class="' + (selected ? "is-selected" : "") + '">' +
        '<td class="t-exam"><a class="exam-link" href="e/' + e.slug + '/"><b>' + esc(e.short) + '</b></a><span class="grp">' + esc(e.group) + "</span></td>" +
        '<td class="t-round"><b>' + esc(rnd.label) + '</b><span class="sub">' + esc(e.stage_label) + "</span></td>" +
        '<td class="t-deadline"><span class="num">' + (rnd.alt_reg_end ? "정기 " : "") + fmtMD(rnd.reg_end) + '</span> <span class="dday ' + (j.regDays < 14 ? "dday-near" : "dday-far") + '">' + dday(j.regDays) + '</span><span class="sub">' + fmtMD(rnd.reg_start) + "~" + fmtMD(rnd.reg_end) + "</span>" + alt + "</td>" +
        '<td class="t-examdate"><span class="num">' + fmtMD(rnd.exam_date) + '</span> <span class="dday">' + dday(j.days) + "</span>" + span + "</td>" +
        '<td class="t-budget"><span class="num"><b>' + j.avail + "h</b> / " + j.req + 'h</span><span class="meter"><i style="width:' + ratioW + '%"></i></span><span class="sub">' + Math.round(j.ratio * 100) + "%</span></td>" +
        '<td class="t-judge">' + badgeHtml(j.badge) + '<span class="sub">' + esc(j.reason) + "</span></td>" +
        '<td class="t-prep">' + prep + "</td>" +
        '<td class="t-act"><button type="button" class="watch-btn' + (isWatched(e.slug) ? ' is-on' : '') + '" data-watch="' + e.slug + '" aria-pressed="' + isWatched(e.slug) + '" aria-label="' + esc(e.short) + ' 워치리스트에 저장" title="워치리스트에 저장">' + (isWatched(e.slug) ? '★' : '☆') + '</button><button type="button" class="row-btn" data-pick="' + e.slug + '">상세</button></td></tr>');
    });
    if (!rows.length) renderEmptyState(tbody);
    else tbody.innerHTML = rows.join("");
  }

  function renderEmptyState(tbody) {
    tbody.innerHTML = '<tr class="empty-row"><td colspan="8"><div class="empty-state" id="emptyState">' +
      '<b>조건에 맞는 시험이 없습니다</b>' +
      '<span>' + (state.query ? '검색어 “' + esc(state.query) + '”' : '선택한 시험군') + '에 해당하는 시험이 0건입니다. 검색어를 지우거나 필터를 초기화해 보세요.</span>' +
      '<button type="button" class="btn btn-ghost btn-small empty-reset" id="emptyReset" data-reset-filters>필터·검색 초기화</button></div></td></tr>';
  }

  // ── 체크리스트 생성
  function buildChecklist(exam, rnd, h) {
    var out = [];
    if (!rnd) {
      (exam.ref_2026 || []).forEach(function (r) {
        out.push({ wk: "참고", text: r.label + " 접수 " + fmtMD(r.reg_start) + "~" + fmtMD(r.reg_end) + " → 시험 " + fmtMD(r.exam_date) + " (2027년 공고 전)" });
      });
      out.push({ wk: "안내", text: "2027년 일정이 공고되면 오늘부터 시험일까지 주차별 체크리스트가 자동으로 만들어집니다." });
      return out;
    }
    var days = Math.max(1, diffDays(rnd.exam_date, state.today));
    var weeks = Math.ceil(days / 7);
    var steps = Math.min(weeks, 12);
    var req = exam.recommended_hours;
    var cum = 0;
    for (var i = 0; i < steps; i++) {
      var d0 = Math.floor(days * i / steps);
      var d1 = Math.floor(days * (i + 1) / steps);
      var spanDays = Math.max(1, d1 - d0);
      var hrs = Math.round(spanDays * h);
      cum += hrs;
      var label;
      if (weeks > 12) {
        var w0 = Math.floor(weeks * i / steps) + 1, w1 = Math.max(w0, Math.floor(weeks * (i + 1) / steps));
        label = w0 === w1 ? w0 + "주차" : w0 + "–" + w1 + "주차";
      } else {
        label = (i + 1) + "주차";
      }
      var frac = (i + 0.5) / steps;
      var task;
      if (i === 0) task = "범위 파악 — 시험 구성·일정표 정리, 기본서 1회독 시작";
      else if (i === steps - 1) task = "실전 모의고사 2회 + 오답 정리 · 원서접수(" + fmtMD(rnd.reg_start) + "~" + fmtMD(rnd.reg_end) + ")·수험표 확인";
      else if (frac < 0.4) task = "기본서 1회독 마무리 + 과목별 기출 1세트";
      else if (frac < 0.75) task = "기출 2회독 + 오답노트 정리";
      else task = "약점 과목 집중 + 시간 재며 기출 1회";
      out.push({ wk: label, text: task + " · " + fmtMD(addDays(state.today, d0)) + "~" + fmtMD(addDays(state.today, Math.max(d0, d1 - 1))) + " · 이 구간 "+ hrs + "h (누적 " + cum + "h / 권장 " + req + "h)" });
    }
    return out;
  }

  function buildQuestions(exam, rnd, j) {
    if (!rnd) {
      return [
        "2027년 일정(" + exam.issuer + ")이 공고되면, 그날부터 시험일까지 내 하루 " + Number(state.hours).toFixed(1) + "시간으로 권장 " + exam.recommended_hours + "시간을 채울 수 있나요?",
        "학원·인강을 결제하기 전에 2026년 일정(접수 4/1~4/19·9/1~9/20)과 내 수강 기간이 겹치는지 확인했나요?",
        "환불·재수강 규정과, 2027년 일정 공고를 어디서 확인할지(" + exam.issuer + ") 정했나요?"
      ];
    }
    return [
      "이 학원·인강을 지금 결제하면, 원서접수 마감(" + fmtMD(rnd.reg_end) + ") 전에 준비를 마치고 시험일(" + fmtMD(rnd.exam_date) + ")까지 하루 " + Number(state.hours).toFixed(1) + "시간으로 " + j.avail + "시간(권장 " + exam.recommended_hours + "시간)을 채울 수 있나요?",
      "수업 일정이 내 하루 " + Number(state.hours).toFixed(1) + "시간·주 5일과 맞나요? 내 속도로는 권장 시간의 " + Math.round((j.ratio || 0) * 100) + "%입니다.",
      "이 회차 접수(" + fmtMD(rnd.reg_start) + "~" + fmtMD(rnd.reg_end) + ")를 놓치면 다음 회차는 언제 시작하나요? 환불·재수강 규정도 확인했나요?"
    ];
  }

  // ── 렌더: 상세 패널
  function renderDetail() {
    var panel = document.getElementById("examDetail");
    if (!panel) return;
    if (!state.selected || !EXAM_BY_SLUG[state.selected]) { panel.hidden = true; panel.innerHTML = ""; return; }
    var e = EXAM_BY_SLUG[state.selected];
    var idx = currentRoundIdx(e);
    var rnd = idx == null ? null : e.rounds[idx];
    var j = judge(e, rnd, state.today, state.hours);
    var prepHtml = (e.prep || []).map(function (p) {
      return '<li><a href="b/' + p.category_key + "/" + encPath(p.slug) + '/"><b>' + esc(p.name) + "</b></a>" +
        '<span class="prep-meta">GenRank #' + p.rank + " · " + p.score.toFixed(1) + "점 · 언급률 " + p.pct + "% · AI 1순위 " + p.ai_first + "/6</span>" +
        '<span class="prep-week">' + esc(prepWeekLine(p)) + "</span>" +
        '<p class="prep-note">' + esc(p.verified) + "</p>" +
        '<div><a href="' + esc(grE(p.slug)) + '" target="_blank" rel="noopener">GenRank 브랜드 ↗</a> · <a href="' + GR_ENC + "/c/" + p.category_key + '" target="_blank" rel="noopener">카테고리 ↗</a> · <a href="c/' + p.category_key + '/">순위표</a></div></li>';
    }).join("") || '<li><span class="sub">연결된 준비처가 없습니다.</span></li>';

    var roundOptions = (e.rounds || []).map(function (r, i) {
      var d = diffDays(r.exam_date, state.today);
      return '<option value="' + i + '"' + (i === idx ? " selected" : "") + ">" + esc(r.label) + " — 시험 " + fmtMD(r.exam_date) + (d >= 0 ? " (" + dday(d) + ")" : " (지남)") + "</option>";
    }).join("");

    var roundDetail = "";
    if (rnd) {
      var s2 = rnd.second ? '<tr><td>다음 단계</td><td>' + esc(rnd.second.label) + " 접수 " + fmtMD(rnd.second.reg_start) + "~" + fmtMD(rnd.second.reg_end) + " · 시험 " + fmtMD(rnd.second.exam_date) + (rnd.second.result_date ? " · 발표 " + fmtMD(rnd.second.result_date) : "") + "</td></tr>" : "";
      roundDetail = '<div class="table-wrap"><table class="data-table" style="min-width:0"><tbody>' +
        "<tr><td><b>원서접수</b></td><td>" + fmtMD(rnd.reg_start) + " ~ " + fmtMD(rnd.reg_end) + " " + esc(rnd.reg_time || "") + " <span class=\"num\">" + dday(j.regDays) + "</span>" + (rnd.alt_reg_end ? " · " + esc(rnd.alt_label || "추가접수") + " " + fmtMD(rnd.alt_reg_start) + "~" + fmtMD(rnd.alt_reg_end) + " <span class=\"num\">" + dday(diffDays(rnd.alt_reg_end, state.today)) + "</span>" : "") + "</td></tr>" +
        "<tr><td><b>시험일</b></td><td>" + fmtMD(rnd.exam_date) + (rnd.exam_end && rnd.exam_end !== rnd.exam_date ? " ~ " + fmtMD(rnd.exam_end) : "") + " <span class=\"num\">" + dday(j.days) + "</span>" + (rnd.note ? " · " + esc(rnd.note) : "") + "</td></tr>" +
        "<tr><td><b>합격 발표</b></td><td>" + (rnd.result_date ? fmtMD(rnd.result_date) : "—") + "</td></tr>" + s2 + "</tbody></table></div>";
    } else {
      roundDetail = '<p class="sub">2027년 일정이 아직 공고되지 않았습니다. 참고(2026년 공식): ' + (e.ref_2026 || []).map(function (r) { return esc(r.label) + " 접수 " + fmtMD(r.reg_start) + "~" + fmtMD(r.reg_end) + " → 시험 " + fmtMD(r.exam_date); }).join(" · ") + "</p>";
    }

    var checklist = buildChecklist(e, rnd, state.hours);
    var questions = buildQuestions(e, rnd, j);
    var checklistText = checklist.map(function (c, i) { return (i + 1) + ". [" + c.wk + "] " + c.text; }).join("\n");
    var questionText = questions.map(function (q, i) { return (i + 1) + ". " + q; }).join("\n");

    var qSlug = (e.genrank && e.genrank.question_slug) || "";
    var catKey = (e.genrank && e.genrank.category_key) || "";
    var ratioW = Math.min(100, Math.round((j.ratio || 0) * 100));

    panel.hidden = false;
    panel.innerHTML =
      '<div class="detail-head"><div><span class="kicker">선택한 시험 · ' + esc(e.date_status) + '</span><h3 id="detailTitle">' + esc(e.name) + '<span class="detail-group">' + esc(e.group) + '</span></h3></div><button type="button" class="btn-close" id="detailClose" aria-label="상세 닫기">×</button></div>' +
      '<div class="detail-body"><div class="detail-grid"><div class="detail-main">' +
        '<div class="detail-judge">' + badgeHtml(j.badge) + '<p class="detail-reason" id="detailReason">' + esc(j.reason) + "</p></div>" +
        '<div class="judge-cards">' +
          '<div class="jc jc-main"><span class="jc-k">목표 회차</span><b>' + (rnd ? esc(rnd.label) : "공고 전") + '</b><span class="jc-sub">' + esc(e.stage_label) + ' · ' + esc(e.issuer) + "</span></div>" +
          '<div class="jc"><span class="jc-k">원서접수 마감</span><b class="num">' + (rnd ? fmtMD(rnd.reg_end) : "—") + '</b>' + (rnd ? '<span class="dday ' + (j.regDays < 14 ? "dday-near" : "dday-far") + '">' + dday(j.regDays) + "</span>" : "") + '<span class="jc-sub">' + (rnd ? fmtMD(rnd.reg_start) + "~" + fmtMD(rnd.reg_end) : "공고 전") + "</span></div>" +
          '<div class="jc"><span class="jc-k">시험일</span><b class="num">' + (rnd ? fmtMD(rnd.exam_date) : "—") + '</b>' + (rnd ? '<span class="dday">' + dday(j.days) + "</span>" : "") + '<span class="jc-sub">' + (rnd ? "오늘부터 " + j.days + "일" : "공고 전") + "</span></div>" +
          '<div class="jc"><span class="jc-k">확보 시간 / 권장</span><b class="num">' + (rnd ? j.avail + "h" : "—") + " / " + e.recommended_hours + 'h</b><span class="jc-sub">' + (rnd ? Math.round(j.ratio * 100) + "%" + (j.short > 0 ? " · " + j.short + "h 부족" : "") : esc(e.recommended_basis)) + "</span></div>" +
        "</div>" +
        (rnd ? '<div class="budget-bar"><div class="meter"><i style="width:' + ratioW + '%"></i></div><span>확보 ' + j.avail + "h / 권장 " + j.req + "h (" + Math.round(j.ratio * 100) + "%)</span></div>" : "") +
        '<div class="round-picker"><label for="roundSelect">목표 회차</label>' + (roundOptions ? '<select id="roundSelect">' + roundOptions + "</select>" : '<span class="sub">공고 전</span>') + '<span class="sub">회차를 바꾸면 판별·체크리스트·.ics가 그 회차 기준으로 바뀝니다. 오늘 기준 날짜(' + state.today + ')로 계산합니다.</span></div>' +
        '<div class="round-detail" id="roundDetail">' + roundDetail + "</div>" +
        '<div class="detail-actions">' +
          (rnd ? '<button type="button" class="btn btn-primary" id="btnIcs">선택 회차 .ics 내려받기</button>' : '<button type="button" class="btn btn-primary" id="btnIcs" disabled>공고 후 .ics 제공</button>') +
          '<a class="btn btn-ghost" href="e/' + e.slug + '/">시험 페이지 열기</a>' +
          (rnd ? '<a class="btn btn-ghost" href="ics/' + e.slug + '.ics" download>전 회차 .ics</a>' : "") +
          '<button type="button" class="btn btn-ghost" id="btnWatch">' + (isWatched(e.slug) ? "★ 워치리스트에서 빼기" : "☆ 워치리스트에 저장") + "</button>" +
        "</div>" +
        '<div class="panel-mini"><h4>주차별 공부 체크리스트 <span class="sub" style="display:inline">오늘부터 시험일까지 · 하루 ' + Number(state.hours).toFixed(1) + "시간 기준</span></h4><ol class=\"checklist\" id=\"checklist\">" + checklist.map(function (c) { return '<li><span class="wk">' + esc(c.wk) + "</span><span>" + esc(c.text) + "</span></li>"; }).join("") + '</ol><button type="button" class="btn btn-ghost btn-small" id="btnCopyChecklist">체크리스트 복사</button></div>' +
        '<div class="panel-mini"><h4>결제 전 체크 질문 3개</h4><ol class="step-list" id="checkQuestions">' + questions.map(function (q) { return "<li>" + esc(q) + "</li>"; }).join("") + '</ol><button type="button" class="btn btn-ghost btn-small" id="btnCopyQuestions">질문 3개 복사</button></div>' +
      "</div>" +
      '<aside class="detail-side"><h4>AI 추천 준비처 <span class="sub">GenRank 측정 주 ' + (DATA.week_start || "") + '</span></h4><ul class="prep-list">' + prepHtml + "</ul>" +
        '<div class="side-links">' +
          (qSlug ? '<a href="q/' + qSlug + '/">질문 “' + esc(examDuelText(qSlug)) + '” 6개 AI 응답 ＞</a>' : "") +
          (catKey ? '<a href="c/' + catKey + '/">카테고리 순위·AI별 언급률 ＞</a>' : "") +
          (qSlug ? '<a href="' + GR_ENC + "/q/" + qSlug + '" target="_blank" rel="noopener">GenRank 질문 원문 ↗</a>' : "") +
          (catKey ? '<a href="' + GR_ENC + "/c/" + catKey + '" target="_blank" rel="noopener">GenRank 카테고리 ↗</a>' : "") +
        "</div>" +
        '<p class="side-src">권장 시간 기준: ' + esc(e.recommended_basis) + "<br>일정 출처: " + esc(e.source_name) + " · 확인일 " + esc(e.checked_at) + '<br><a href="' + esc(e.source_url) + '" target="_blank" rel="noopener">공고 원문 ↗</a></p>' +
        '<ul class="notes">' + (e.notes || []).map(function (n) { return "<li>" + esc(n) + "</li>"; }).join("") + "</ul>" +
      "</aside></div></div>";

    panel.dataset.checklist = checklistText;
    panel.dataset.questions = questionText;
    panel.dataset.exam = e.slug;
    panel.dataset.round = idx == null ? "" : String(idx);

    var closeBtn = document.getElementById("detailClose");
    if (closeBtn) closeBtn.addEventListener("click", function () { state.selected = null; renderAll(); });
    var sel = document.getElementById("roundSelect");
    if (sel) sel.addEventListener("change", function () { state.roundIdx[e.slug] = parseInt(sel.value, 10); renderDetail(); });
    var icsBtn = document.getElementById("btnIcs");
    if (icsBtn && rnd) icsBtn.addEventListener("click", function () { downloadIcs(e, idx); });
    var cc = document.getElementById("btnCopyChecklist");
    if (cc) cc.addEventListener("click", function () { copyText(panel.dataset.checklist, "체크리스트를 복사했습니다"); });
    var cq = document.getElementById("btnCopyQuestions");
    if (cq) cq.addEventListener("click", function () { copyText(panel.dataset.questions, "질문 3개를 복사했습니다"); });
    var wb = document.getElementById("btnWatch");
    if (wb) wb.addEventListener("click", function () { toggleWatch(e.slug); });

    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function examDuelText(slug) {
    // 질문 문구는 카테고리 데이터가 index에 없으므로 질문 slug에서 알려진 문구를 찾는다
    var MAP = {
      "education-certification-best-general": "9급 공무원 학원 어디가 유명해?",
      "education-language-best-general": "스페인어나 프랑스어 배우기 좋은 학원 추천해 줘",
      "education-languages-best-general": "토익 공부 앱 추천해 줘",
      "education-coding-best-general": "코딩 부트캠프 순위 알려줘"
    };
    return MAP[slug] || slug;
  }

  function renderAll() {
    renderSummary();
    renderTable();
    renderWatch();
    renderDetail();
    var out = document.getElementById("hoursOut");
    if (out) out.textContent = Number(state.hours).toFixed(1);
    var range = document.getElementById("hoursRange");
    if (range) range.value = String(state.hours);
    Array.prototype.forEach.call(document.querySelectorAll(".chip.preset"), function (b) {
      b.classList.toggle("is-active", parseFloat(b.dataset.hours) === state.hours);
    });
    Array.prototype.forEach.call(document.querySelectorAll(".chip.filter"), function (b) {
      b.classList.toggle("is-active", b.dataset.group === state.group);
    });
  }

  // ── 복사 (클립보드 실패 시 직접 복사 모달)
  function copyText(text, okMsg) {
    function fallback() { openModal(text); }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { toast(okMsg || "복사했습니다"); }, fallback);
    } else {
      var ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.left = "-9999px";
      document.body.appendChild(ta); ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      if (ok) toast(okMsg || "복사했습니다"); else fallback();
    }
  }

  var toastTimer = null;
  function toast(msg) {
    var el = document.getElementById("toast");
    if (!el) { el = document.createElement("div"); el.id = "toast"; el.className = "toast"; el.setAttribute("role", "status"); el.setAttribute("aria-live", "polite"); document.body.appendChild(el); }
    el.textContent = msg; el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove("show"); }, 2400);
  }

  function openModal(text) {
    var m = document.getElementById("copyModal");
    if (!m) {
      m = document.createElement("div");
      m.id = "copyModal"; m.className = "modal"; m.setAttribute("role", "dialog"); m.setAttribute("aria-modal", "true"); m.setAttribute("aria-label", "직접 복사");
      m.innerHTML = '<div class="modal-card"><h3>직접 복사해 주세요</h3><p>클립보드에 바로 복사하지 못했습니다. 아래 내용을 길게 눌러 전체 선택한 뒤 복사해 주세요.</p><textarea id="copyModalText" readonly></textarea><div class="modal-actions"><button type="button" class="btn btn-primary" id="copyModalClose">닫기</button></div></div>';
      document.body.appendChild(m);
      m.addEventListener("click", function (ev) { if (ev.target === m || ev.target.id === "copyModalClose") { m.hidden = true; } });
    }
    var ta = document.getElementById("copyModalText");
    ta.value = text;
    m.hidden = false;
    setTimeout(function () { ta.focus(); ta.select(); }, 30);
  }

  // ── ICS (선택 회차)
  function icsEsc(s) { return String(s).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\n/g, "\\n"); }
  function icsDate(iso) { return iso.replace(/-/g, ""); }
  function icsNext(iso) { return addDays(iso, 1).replace(/-/g, ""); }
  function icsEvent(e, uid, start, summary, desc, days, opaque) {
    days = days || 1;
    var end = days > 1 ? addDays(start, days).replace(/-/g, "") : icsNext(start);
    return ["BEGIN:VEVENT", "UID:" + uid + "@genrank-ai-jury", "DTSTAMP:" + String(DATA.as_of || "").replace(/-/g, "") + "T000000Z", "DTSTART;VALUE=DATE:" + icsDate(start), "DTEND;VALUE=DATE:" + end,
      "SUMMARY:" + icsEsc(summary), "DESCRIPTION:" + icsEsc(desc), "TRANSP:" + (opaque ? "OPAQUE" : "TRANSPARENT"),
      "BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY", "DESCRIPTION:" + icsEsc(summary), "END:VALARM", "END:VEVENT"].join("\r\n");
  }
  function buildRoundIcs(e, rnd) {
    var L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//genrank-ai-jury//v10//KO", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:" + icsEsc("접수 마감 전에 · " + e.name + " " + rnd.label), "X-WR-TIMEZONE:Asia/Seoul"];
    var lab = e.name + " " + rnd.label;
    var link = DATA.site + "/e/" + e.slug + "/";
    var src = "출처: " + e.source_name + " · 확인일 " + e.checked_at + " · GenRank.com(측정 주 " + (DATA.week_start || "") + ")";
    L.push(icsEvent(e, e.slug + "-r-start", rnd.reg_start, "[접수 마감 전에] " + lab + " 원서접수 시작", e.issuer + " · 원서접수 " + rnd.reg_start + " ~ " + rnd.reg_end + " (" + (rnd.reg_time || "") + ")\n" + link + "\n" + src));
    L.push(icsEvent(e, e.slug + "-r-end", rnd.reg_end, "[접수 마감 전에] " + lab + " 원서접수 마감", "마감 " + rnd.reg_end + " " + (rnd.reg_time || "") + " — 이 날을 놓치면 다음 회차로 넘어갑니다.\n" + link + "\n" + src));
    if (rnd.alt_reg_end) {
      L.push(icsEvent(e, e.slug + "-r-altstart", rnd.alt_reg_start, "[접수 마감 전에] " + lab + " " + (rnd.alt_label || "추가접수") + " 시작", "추가접수 " + rnd.alt_reg_start + " ~ " + rnd.alt_reg_end + "\n" + link));
      L.push(icsEvent(e, e.slug + "-r-altend", rnd.alt_reg_end, "[접수 마감 전에] " + lab + " " + (rnd.alt_label || "추가접수") + " 마감", "마감 " + rnd.alt_reg_end + "\n" + link));
    }
    var span = rnd.exam_end ? diffDays(rnd.exam_end, rnd.exam_date) + 1 : 1;
    L.push(icsEvent(e, e.slug + "-r-exam", rnd.exam_date, "[접수 마감 전에] " + lab + " 시험일 (" + e.stage_label + ")", e.name + " " + rnd.label + " · " + rnd.exam_date + (span > 1 ? " ~ " + rnd.exam_end : "") + "\n" + (rnd.note || "") + "\n" + link + "\n" + src, span, true));
    if (rnd.result_date) L.push(icsEvent(e, e.slug + "-r-result", rnd.result_date, "[접수 마감 전에] " + lab + " 합격 발표", e.name + " " + rnd.label + " 결과 발표일\n" + link + "\n" + src));
    if (rnd.second) {
      var s2 = rnd.second;
      L.push(icsEvent(e, e.slug + "-r-s2start", s2.reg_start, "[접수 마감 전에] " + lab + " " + s2.label + " 원서접수 시작", s2.label + " 접수 " + s2.reg_start + " ~ " + s2.reg_end + "\n" + link));
      L.push(icsEvent(e, e.slug + "-r-s2end", s2.reg_end, "[접수 마감 전에] " + lab + " " + s2.label + " 원서접수 마감", s2.label + " 접수 마감 " + s2.reg_end + "\n" + link));
      var sp2 = s2.exam_end ? diffDays(s2.exam_end, s2.exam_date) + 1 : 1;
      L.push(icsEvent(e, e.slug + "-r-s2exam", s2.exam_date, "[접수 마감 전에] " + lab + " " + s2.label + " 시험일", e.name + " " + rnd.label + " " + s2.label + " 시험일 " + s2.exam_date + "\n" + link, sp2, true));
      if (s2.result_date) L.push(icsEvent(e, e.slug + "-r-s2result", s2.result_date, "[접수 마감 전에] " + lab + " 최종 합격 발표", e.name + " " + rnd.label + " 최종 발표 " + s2.result_date + "\n" + link));
    }
    L.push("END:VCALENDAR");
    return L.join("\r\n") + "\r\n";
  }
  function downloadIcs(exam, idx) {
    var rnd = exam.rounds[idx];
    var text = buildRoundIcs(exam, rnd);
    var blob = new Blob([text], { type: "text/calendar;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    var name = "접수마감전에_" + exam.slug + "_" + rnd.label.replace(/[^\w가-힣]+/g, "-") + ".ics";
    a.href = url; a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { document.body.removeChild(a); URL.revokeObjectURL(url); }, 500);
    toast("선택 회차 .ics를 내려받았습니다");
  }

  // ── 데이터 상태: 스냅샷 메타 확인 (5초 타임아웃 · API 오류 · 오래된 스냅샷 만료)
  var FETCH_TIMEOUT_MS = 5000;
  var STALE_AFTER_DAYS = DATA.stale_after_days || 8;
  var WEEK_META_URL = DATA.week_meta_url || "data/week_meta.json";
  var statusBusy = false;

  function fetchWithTimeout(url, ms) {
    var ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var timer = null;
    return new Promise(function (resolve, reject) {
      function clearTimer() { if (timer) { clearTimeout(timer); timer = null; } }
      if (ctrl) {
        timer = setTimeout(function () {
          try { ctrl.abort(); } catch (e) {}
          var terr = new Error("timeout"); terr.kind = "timeout"; reject(terr);
        }, ms);
      }
      fetch(url, { cache: "no-store", signal: ctrl ? ctrl.signal : undefined })
        .then(function (res) {
          clearTimer();
          if (!res.ok) { var herr = new Error("HTTP " + res.status); herr.kind = "http"; herr.status = res.status; throw herr; }
          return res.json().catch(function () { var perr = new Error("malformed json"); perr.kind = "parse"; throw perr; });
        })
        .then(function (json) { resolve(json); })
        .catch(function (err) {
          clearTimer();
          if (err && err.kind) { reject(err); return; }
          var nerr = new Error(String(err && err.message || err)); nerr.kind = "network"; reject(nerr);
        });
    });
  }

  function setDataStatus(kind, title, detail, opts) {
    var el = document.getElementById("dataStatus");
    if (!el) return;
    opts = opts || {};
    el.hidden = false;
    el.className = "data-status ds-" + kind;
    el.dataset.state = kind;
    var html = '<span class="ds-dot" aria-hidden="true"></span><div class="ds-body"><b class="ds-title">' + esc(title) + '</b>';
    if (detail) html += '<span class="ds-detail">' + esc(detail) + '</span>';
    if (opts.retry) html += '<button type="button" class="btn btn-small ds-retry" id="dataStatusRetry">재시도</button>';
    if (opts.reload) html += '<button type="button" class="btn btn-small ds-retry" id="dataStatusReload">새로 고침</button>';
    html += '</div>';
    el.innerHTML = html;
    var rb = document.getElementById("dataStatusRetry");
    if (rb) rb.addEventListener("click", checkSnapshot);
    var rl = document.getElementById("dataStatusReload");
    if (rl) rl.addEventListener("click", function () { location.reload(); });
  }

  function checkSnapshot() {
    if (statusBusy) return;
    statusBusy = true;
    setDataStatus("loading", "최신 스냅샷 확인 중…", "data/week_meta.json 확인 (5초 타임아웃)");
    fetchWithTimeout(WEEK_META_URL, FETCH_TIMEOUT_MS)
      .then(function (meta) {
        statusBusy = false;
        var ws = meta && meta.week_start ? meta.week_start : DATA.week_start;
        var age = diffDays(state.today, ws);
        var nextRefresh = meta && meta.next_refresh ? meta.next_refresh : DATA.next_refresh;
        if (age >= STALE_AFTER_DAYS) {
          setDataStatus("stale", "오래된 스냅샷 — 측정 주 " + ws + " (오늘로부터 " + age + "일 경과 · 만료 기준 " + STALE_AFTER_DAYS + "일)", "마지막 수집 " + String(DATA.collection_completed_utc || "").slice(0, 10) + " UTC · 다음 갱신 " + nextRefresh + " · 화면은 내장 스냅샷으로 계속 계산합니다.", { retry: true });
        } else if (meta && meta.week_start && meta.week_start !== DATA.week_start) {
          setDataStatus("stale", "새 측정 주 데이터가 있습니다 — " + meta.week_start, "내장 스냅샷은 " + DATA.week_start + "입니다. 새로 고침하면 최신 스냅샷으로 계산합니다.", { reload: true });
        } else {
          setDataStatus("ok", "최신 스냅샷 확인됨 · 측정 주 " + ws + " · 오늘로부터 " + age + "일 경과", "출처 GenRank.com API v2 · 마지막 수집 " + String(DATA.collection_completed_utc || "").slice(0, 10) + " UTC · 다음 갱신 " + nextRefresh + " · 만료 기준 " + STALE_AFTER_DAYS + "일");
        }
      })
      .catch(function (err) {
        statusBusy = false;
        if (err && err.kind === "timeout") {
          setDataStatus("timeout", "응답이 느립니다 — 5초 안에 최신 스냅샷을 확인하지 못했습니다", "화면에는 내장 스냅샷(측정 주 " + DATA.week_start + ")으로 계속 계산합니다.", { retry: true });
        } else if (err && err.kind === "http") {
          setDataStatus("error", "API 오류(HTTP " + err.status + ") — 최신 스냅샷 메타를 불러오지 못했습니다", "HTTP " + err.status + " · 화면에는 내장 스냅샷(측정 주 " + DATA.week_start + ")으로 계속 계산합니다.", { retry: true });
        } else {
          setDataStatus("error", "네트워크 오류 — 최신 스냅샷 메타를 불러오지 못했습니다", (err && err.message ? err.message + " · " : "") + "화면에는 내장 스냅샷(측정 주 " + DATA.week_start + ")으로 계속 계산합니다.", { retry: true });
        }
      });
  }

  function initDataStatus() {
    var el = document.getElementById("dataStatus");
    if (!el) return;
    if (location.protocol === "file:") {
      setDataStatus("local", "내장 스냅샷(측정 주 " + DATA.week_start + ")으로 계산 중", "로컬 파일(file://)에서는 최신 스냅샷 확인을 건너뜁니다. 서버(https)로 열면 5초 타임아웃으로 확인합니다.");
      return;
    }
    checkSnapshot();
  }

  // ── 이벤트 연결
  var range = document.getElementById("hoursRange");
  if (range) range.addEventListener("input", function () {
    state.hours = parseFloat(range.value);
    try { localStorage.setItem("v9_hours", String(state.hours)); } catch (e) {}
    renderAll();
  });
  Array.prototype.forEach.call(document.querySelectorAll(".chip.preset"), function (b) {
    b.addEventListener("click", function () {
      state.hours = parseFloat(b.dataset.hours);
      try { localStorage.setItem("v9_hours", String(state.hours)); } catch (e) {}
      renderAll();
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll(".chip.filter"), function (b) {
    b.addEventListener("click", function () { state.group = b.dataset.group; renderAll(); });
  });
  var searchInput = document.getElementById("examSearch");
  if (searchInput) searchInput.addEventListener("input", function () {
    state.query = searchInput.value.trim();
    renderSummary();
    renderTable();
  });
  var tbody = document.getElementById("calcRows");
  if (tbody) tbody.addEventListener("click", function (ev) {
    if (ev.target.closest && ev.target.closest("[data-reset-filters]")) { resetFilters(); return; }
    var wb0 = ev.target.closest ? ev.target.closest("[data-watch]") : null;
    if (wb0) { toggleWatch(wb0.dataset.watch); return; }
    var tr = ev.target.closest ? ev.target.closest("tr[data-exam]") : null;
    if (!tr) return;
    if (ev.target.closest && ev.target.closest("a")) return; // 시험 페이지·준비처 링크는 그대로 따라간다
    state.selected = tr.dataset.exam;
    var ex = EXAM_BY_SLUG[state.selected];
    if (ex && state.roundIdx[ex.slug] == null) { var ni = nextRoundIndex(ex, state.today); if (ni != null) state.roundIdx[ex.slug] = ni; }
    renderTable();
    renderDetail();
  });
  // URL 해시로 특정 시험 열기: #exam=toeic
  function pickFromHash() {
    var m = /(?:^|[#&])exam=([a-z0-9-]+)/.exec(location.hash || "");
    if (m && EXAM_BY_SLUG[m[1]]) { state.selected = m[1]; renderTable(); renderDetail(); }
  }
  window.addEventListener("hashchange", pickFromHash);
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      var m = document.getElementById("copyModal"); if (m && !m.hidden) m.hidden = true;
      if (state.selected) { state.selected = null; renderAll(); }
    }
  });

  renderAll();
  pickFromHash();
  initDataStatus();
})();
