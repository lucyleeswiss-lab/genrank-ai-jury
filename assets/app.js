/* =========================================================================
   AI 취향 블라인드 월드컵 (v7) — assets/app.js
   외부 라이브러리 없음. data/jury_data.json 의 duels[] (질문 60 × AI 6 응답)만으로 동작.

   흐름: 홈(오늘의 6경기 / 자유 6경기 / 주제 칩 · 도전장) → 6라운드 1:1 블라인드 선택
         → 즉시 정체·브랜드 Top3·인용 수 공개 → 결과(닮은 AI·파생 지표·공유 카드·도전장)
   ========================================================================= */
(function () {
  'use strict';

  /* ------------------------------ utils ------------------------------ */
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ESC[c]);
  const GENRANK_Q = (slug) => 'https://www.genrank.com/ko-kr/q/' + encodeURIComponent(slug);
  const GENRANK_C = (key) => 'https://www.genrank.com/ko-kr/c/' + encodeURIComponent(key);
  const STORE_KEY = 'gr_wc_v7_store';
  const B36 = '0123456789abcdefghijklmnopqrstuvwxyz';

  const PACKS = [
    { id: 'media', label: '미디어·게임', groups: ['미디어·콘텐츠', '게임'] },
    { id: 'money', label: '금융·통신', groups: ['금융', '통신'] },
    { id: 'travel', label: '여행·공간', groups: ['여행·숙박', '공간'] },
    { id: 'apps', label: '앱·AI·전자', groups: ['앱·AI', '전자기기', '자동차'] },
    { id: 'kids', label: '키즈·교육', groups: ['키즈·장난감', '교육·학습'] },
    { id: 'beauty', label: '뷰티·건강', groups: ['뷰티·패션', '건강', '피트니스'] },
    { id: 'living', label: '외식·반려동물·생활', groups: ['외식·카페', '식품·음료', '반려동물', '홈·리빙', '쇼핑·플랫폼', '생활 서비스'] },
  ];

  /* ------------------------------ state ------------------------------ */
  const S = {
    ready: false,
    week: '2026-12-20',
    categoriesCount: 0,
    surfaces: [],
    duels: [],
    duelBySlug: new Map(),
    screen: 'home',
    selectedPack: null,
    cup: null,
    result: null,
    challenge: null,      // {desc, sides}
    challengeInvalid: false,
    store: { today: null, history: [] },
  };

  /* ------------------------------ prng ------------------------------ */
  function hashSeed(str) {
    let h = 2166136261 >>> 0;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function shuffled(arr, rng) {
    const a = arr.slice();
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(rng() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  }
  function todayKST() {
    try {
      return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
    } catch (e) {
      const d = new Date(Date.now() + 9 * 3600 * 1000);
      return d.toISOString().slice(0, 10);
    }
  }
  function daysBetween(a, b) {
    const pa = Date.parse(a + 'T00:00:00Z'), pb = Date.parse(b + 'T00:00:00Z');
    if (isNaN(pa) || isNaN(pb)) return null;
    return Math.round((pb - pa) / 86400000);
  }
  function addDays(dateStr, n) {
    const d = new Date(dateStr + 'T00:00:00Z');
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }

  /* ------------------------------ brand match ------------------------------ */
  function normBrand(s) {
    let t = String(s == null ? '' : s).toLowerCase();
    t = t.replace(/\([^)]*\)|\[[^\]]*\]/g, ' ').replace(/[^0-9a-z가-힣]+/g, '');
    for (const w of ['주식회사', '브랜드', 'brand']) t = t.split(w).join('');
    return t;
  }
  function brandMatch(a, b) {
    const na = normBrand(a), nb = normBrand(b);
    if (!na || !nb) return false;
    if (na === nb) return true;
    if (na.length >= 3 && nb.length >= 3 && (na.includes(nb) || nb.includes(na))) return true;
    return false;
  }

  /* ------------------------------ pair encoding ------------------------------ */
  function encPair(l, r) { return B36[l * 6 + r]; }
  function decPair(ch) {
    const v = B36.indexOf(ch);
    if (v < 0 || v >= 36) return null;
    const l = Math.floor(v / 6), r = v % 6;
    if (l === r || l > 5 || r > 5) return null;
    return [l, r];
  }

  /* ------------------------------ data prep ------------------------------ */
  function prepare(raw) {
    const surfaces = (raw.surfaces || []).map((s, i) => ({
      idx: i,
      model_id: s.model_id,
      name: s.name,
      short: s.short,
      provider: s.provider || '',
      collection: s.collection || 'api',
      weight: s.weight,
      group: s.group,
      display: s.collection === 'serp' ? s.short : s.name,
      slug: String(s.model_id).split('/').pop(),
    }));
    const byId = new Map(surfaces.map((s) => [s.model_id, s]));
    const duels = (raw.duels || [])
      .filter((d) => d && d.slug && d.text && Array.isArray(d.responses))
      .map((d) => {
        const responses = d.responses
          .map((r) => {
            const surf = byId.get(r.model_id);
            if (!surf) return null;
            const ok = r.status === 'ok' && !!r.excerpt;
            const ents = (r.entities || []).slice().sort((a, b) => (a.rank == null ? 99 : a.rank) - (b.rank == null ? 99 : b.rank));
            const seen = new Set();
            const top3 = [];
            for (const e of ents) {
              const k = String(e.name || '').trim().toLowerCase();
              if (!e.name || seen.has(k)) continue;
              seen.add(k);
              top3.push(e);
              if (top3.length === 3) break;
            }
            const nEnt = new Set(ents.map((e) => String(e.name || '').trim().toLowerCase())).size;
            const citN = (typeof r.citations_total === 'number') ? r.citations_total
              : (Array.isArray(r.citation_domains) ? r.citation_domains.length : (r.citations || []).length);
            return Object.assign({}, r, { surf, ok, ents, top3, nEnt, citN });
          })
          .filter(Boolean);
        const okResp = responses.filter((r) => r.ok);
        return Object.assign({}, d, { responses, ok: okResp, nOk: okResp.length });
      })
      .filter((d) => d.nOk >= 2);
    return { surfaces, duels };
  }

  function pairCandidates(duel) {
    const out = [];
    for (const a of duel.ok) for (const b of duel.ok) if (a.surf.idx !== b.surf.idx) out.push([a.surf.idx, b.surf.idx]);
    return out;
  }

  /* ------------------------------ store ------------------------------ */
  function loadStore() {
    try {
      const raw = localStorage.getItem(STORE_KEY);
      if (!raw) return { today: null, history: [] };
      const st = JSON.parse(raw);
      return { today: st && st.today ? st.today : null, history: st && Array.isArray(st.history) ? st.history : [] };
    } catch (e) { return { today: null, history: [] }; }
  }
  function saveStore() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(S.store)); } catch (e) { /* 저장 불가 환경 무시 */ }
  }

  /* ------------------------------ descriptor ------------------------------ */
  function buildDescriptor(mode, opts) {
    opts = opts || {};
    const pack = opts.pack ? PACKS.find((p) => p.id === opts.pack) : null;
    let pool = pack ? S.duels.filter((d) => pack.groups.includes(d.category_group)) : S.duels.slice();
    if (!pool.length) pool = S.duels.slice();
    const count = mode === 'single' ? 1 : Math.min(6, pool.length);
    let seed;
    if (mode === 'today') seed = hashSeed('v7-today|' + todayKST() + '|' + (pack ? pack.id : 'all'));
    else if (mode === 'single') seed = hashSeed('v7-single|' + (opts.slug || ''));
    else seed = ((Math.random() * 0xffffffff) >>> 0) ^ (Date.now() & 0xffff);
    const rng = mulberry32(seed);
    let qs;
    if (mode === 'single' && opts.slug) {
      const d = S.duelBySlug.get(opts.slug);
      qs = d ? [d] : [];
    } else {
      qs = shuffled(pool, rng).slice(0, count);
    }
    const pChars = [];
    let prev = null;
    for (const d of qs) {
      const order = shuffled(pairCandidates(d), rng);
      let best = null, bestScore = -1;
      for (const c of order) {
        let sc = 2;
        if (prev) {
          const shared = (c[0] === prev[0] || c[0] === prev[1] ? 1 : 0) + (c[1] === prev[0] || c[1] === prev[1] ? 1 : 0);
          sc = shared === 0 ? 3 : (shared === 1 ? 1 : 0);
        }
        if (sc > bestScore) { bestScore = sc; best = c; if (prev && sc === 3) break; }
      }
      pChars.push(encPair(best[0], best[1]));
      prev = best;
    }
    return { v: 7, mode: mode, pack: pack ? pack.id : null, q: qs.map((d) => d.slug), p: pChars.join(''), s: '' };
  }

  function cupFromDescriptor(desc) {
    if (!desc || !Array.isArray(desc.q) || !desc.q.length || typeof desc.p !== 'string' || desc.p.length !== desc.q.length) return null;
    const rounds = [];
    for (let i = 0; i < desc.q.length; i++) {
      const duel = S.duelBySlug.get(desc.q[i]);
      if (!duel) return null;
      const pr = decPair(desc.p[i]);
      if (!pr) return null;
      const leftResp = duel.ok.find((r) => r.surf.idx === pr[0]);
      const rightResp = duel.ok.find((r) => r.surf.idx === pr[1]);
      if (!leftResp || !rightResp) return null;
      rounds.push({ duel: duel, left: pr[0], right: pr[1], leftResp: leftResp, rightResp: rightResp, side: null, revealed: false });
    }
    return { desc: desc, rounds: rounds, idx: 0, fromChallenge: false, challengeSides: null };
  }

  function applySides(cup, s) {
    if (typeof s !== 'string' || s.length !== cup.rounds.length) return false;
    let any = false;
    cup.rounds.forEach((r, i) => {
      if (s[i] === '0' || s[i] === '1') { r.side = Number(s[i]); r.revealed = true; any = true; }
    });
    return any;
  }

  function modeLabel(desc) {
    const pack = desc.pack ? PACKS.find((p) => p.id === desc.pack) : null;
    const base = desc.mode === 'today' ? '오늘의 6경기'
      : desc.mode === 'free' ? '자유 6경기'
      : desc.mode === 'challenge' ? '친구 도전장'
      : desc.mode === 'single' ? '한 질문 대결' : '월드컵';
    return (pack ? pack.label + ' · ' : '') + base;
  }

  function challengeUrl(desc) {
    const params = 'c=1&q=' + desc.q.map(encodeURIComponent).join(',') + '&p=' + encodeURIComponent(desc.p) + (desc.s ? '&s=' + encodeURIComponent(desc.s) : '');
    return location.origin + location.pathname + '#' + params;
  }

  /* ------------------------------ result calc ------------------------------ */
  function computeResult(cup, sidesOverride) {
    const rounds = cup.rounds;
    const sides = sidesOverride || rounds.map((r) => r.side);
    const counts = S.surfaces.map(() => 0);
    const picks = rounds.map((rd, i) => {
      const side = sides[i] === 1 ? 1 : 0;
      const chosenIdx = side === 0 ? rd.left : rd.right;
      const otherIdx = side === 0 ? rd.right : rd.left;
      counts[chosenIdx]++;
      const chosen = side === 0 ? rd.leftResp : rd.rightResp;
      const other = side === 0 ? rd.rightResp : rd.leftResp;
      const top1 = chosen.ents.length ? chosen.ents[0].name : null;
      const off = rd.duel.official_top && rd.duel.official_top.name ? rd.duel.official_top.name : null;
      let offState = 'na';
      if (off && top1) offState = brandMatch(top1, off) ? 'match' : 'deviate';
      return { i: i, duel: rd.duel, side: side, chosenIdx: chosenIdx, otherIdx: otherIdx, chosen: chosen, other: other, top1: top1, off: off, offState: offState };
    });
    const max = Math.max.apply(null, counts);
    const winners = [];
    counts.forEach((c, i) => { if (c === max) winners.push(i); });
    const counted = picks.filter((p) => p.offState !== 'na');
    const matched = counted.filter((p) => p.offState === 'match').length;
    const matchRate = counted.length ? matched / counted.length : null;
    const n = picks.length;
    const avgBrands = n ? picks.reduce((a, p) => a + p.chosen.nEnt, 0) / n : 0;
    const avgCites = n ? picks.reduce((a, p) => a + p.chosen.citN, 0) / n : 0;

    const loyalty = max === n ? (n > 1 ? '한 우물 파는 충성파' : '한 방에 고른 직진형')
      : (max >= Math.ceil(n / 2) ? '취향이 또렷한 편' : '오픈 마인드 탐험가');
    const basisPersona = avgCites >= 3 ? '근거를 따지는 신중파' : (avgCites >= 1.5 ? '두루 살피는 탐색파' : '끌리면 고르는 직감파');
    const basisAdj = avgCites >= 3 ? '근거를 따지는' : (avgCites >= 1.5 ? '두루 살피는' : '끌리면 고르는');
    const officialLabel = matchRate == null ? '공식 순위 비교 불가' : (matchRate >= 0.5 ? '공식 1위 추종형' : '숨은 보석 발굴형');
    const officialNoun = matchRate == null ? '자유 탐험형' : (matchRate >= 0.5 ? '공식 1위 추종형' : '숨은 보석 발굴형');
    const nickname = basisAdj + ' ' + officialNoun;
    return {
      rounds: picks, counts: counts, max: max, winners: winners, n: n,
      counted: counted.length, matched: matched, matchRate: matchRate,
      avgBrands: avgBrands, avgCites: avgCites,
      loyalty: loyalty, basisPersona: basisPersona, officialLabel: officialLabel, nickname: nickname,
      personas: [loyalty, basisPersona, officialLabel],
    };
  }

  function buildChallengeResult(cup, senderSides) {
    const senderCounts = S.surfaces.map(() => 0);
    const rows = cup.rounds.map((rd, i) => {
      const ss = senderSides[i] === 1 ? 1 : 0;
      const mySide = rd.side === 1 ? 1 : 0;
      const senderIdx = ss === 0 ? rd.left : rd.right;
      const myIdx = mySide === 0 ? rd.left : rd.right;
      senderCounts[senderIdx]++;
      return {
        i: i, duel: rd.duel, senderIdx: senderIdx, myIdx: myIdx, same: ss === mySide,
        senderSide: ss, mySide: mySide,
        senderResp: ss === 0 ? rd.leftResp : rd.rightResp,
        myResp: mySide === 0 ? rd.leftResp : rd.rightResp,
      };
    });
    const smax = Math.max.apply(null, senderCounts);
    const swinners = [];
    senderCounts.forEach((c, i) => { if (c === smax) swinners.push(i); });
    return {
      senderSides: senderSides, senderCounts: senderCounts, senderWinners: swinners, senderMax: smax,
      rows: rows, sameCount: rows.filter((r) => r.same).length, n: rows.length,
    };
  }

  /* ------------------------------ screens ------------------------------ */
  function showScreen(name) {
    S.screen = name;
    document.body.classList.toggle('is-playing', name !== 'home');
    ['home', 'game', 'result'].forEach((k) => {
      const el = $('#screen-' + k);
      if (el) el.hidden = (k !== name);
    });
    const main = $('#main');
    if (main && name === 'game') {
      const h = $('#roundQuestion');
      if (h) { try { h.focus({ preventScroll: true }); } catch (e) { /* noop */ } }
    }
  }

  function showHome() {
    showScreen('home');
    renderHome();
    window.scrollTo(0, 0);
  }

  function showError(title, detail) {
    const home = $('#screen-home');
    if (home) home.hidden = true;
    const game = $('#screen-game'); if (game) game.hidden = true;
    const result = $('#screen-result'); if (result) result.hidden = true;
    const empty = $('#emptyPanel'); if (empty) empty.hidden = true;
    $('#errorTitle').textContent = title;
    $('#errorDetail').textContent = detail;
    $('#errorPanel').hidden = false;
  }
  function hideError() { const el = $('#errorPanel'); if (el) el.hidden = true; }
  function showEmpty() {
    $('#screen-home').hidden = true;
    $('#screen-game').hidden = true;
    $('#screen-result').hidden = true;
    $('#errorPanel').hidden = true;
    $('#emptyPanel').hidden = false;
  }
  function hideEmpty() { const el = $('#emptyPanel'); if (el) el.hidden = true; }

  /* ------------------------------ home ------------------------------ */
  function renderHome() {
    if (!S.ready) return;
    $$('.js-week').forEach((el) => { el.textContent = S.week; });
    // stats
    const totalResp = S.duels.reduce((a, d) => a + d.nOk, 0);
    const stats = $('#homeStats');
    if (stats) {
      stats.innerHTML =
        '<span class="stat-pill"><b>' + S.duels.length + '</b>개 질문</span>' +
        '<span class="stat-pill"><b>' + S.surfaces.length + '</b>개 AI</span>' +
        '<span class="stat-pill"><b>' + totalResp + '</b>개 실제 답변</span>' +
        '<span class="stat-pill"><b>' + S.categoriesCount + '</b>개 카테고리</span>' +
        '<span class="stat-pill">측정 주 <b>' + esc(S.week) + '</b></span>' +
        '<span class="stat-pill">출처 <b>GenRank.com</b></span>';
    }
    const fresh = $('#homeFresh');
    if (fresh) {
      const today = todayKST();
      const dPlus = daysBetween(S.week, today);
      const next = addDays(S.week, 7);
      const dNext = daysBetween(today, next);
      fresh.textContent = '측정 주 ' + S.week + (dPlus == null ? '' : ' (D+' + dPlus + ')') +
        ' · 다음 측정 주 ' + (dNext == null ? next : next + ' (D' + (dNext >= 0 ? '-' + dNext : '+' + (-dNext)) + ')') +
        ' · 매주 새 질문·답변으로 교체됩니다.';
    }
    renderChallengeSlot();
    renderTopicChips();
    updateStartButtons();
    renderMyRecord();
    updateFooterMeta();
  }

  function packPool(packId) {
    const pack = PACKS.find((p) => p.id === packId);
    if (!pack) return [];
    return S.duels.filter((d) => pack.groups.includes(d.category_group));
  }

  function renderTopicChips() {
    const box = $('#topicChips');
    if (!box) return;
    box.innerHTML = PACKS.map((p) => {
      const n = packPool(p.id).length;
      if (n < 2) return '';
      const pressed = S.selectedPack === p.id ? 'true' : 'false';
      return '<button type="button" class="chip" data-action="chip" data-pack="' + esc(p.id) + '" aria-pressed="' + pressed + '">' +
        esc(p.label) + ' <span class="chip-n">' + n + '질문</span></button>';
    }).join('');
  }

  function updateStartButtons() {
    const pack = S.selectedPack ? PACKS.find((p) => p.id === S.selectedPack) : null;
    const b1 = $('#btnStartToday'), b2 = $('#btnStartFree');
    if (b1) {
      const t = $('span', b1), sm = $('small', b1);
      if (t) t.textContent = pack ? pack.label + ' 월드컵' : '월드컵 시작';
      if (sm) sm.textContent = pack ? pack.label + ' · 오늘의 6경기' : '오늘의 6경기';
    }
    if (b2) {
      const t = $('span', b2), sm = $('small', b2);
      if (t) t.textContent = '자유 6경기';
      if (sm) sm.textContent = pack ? pack.label + ' · 무작위 6경기' : '무작위 6경기';
    }
  }

  function updateTopicUI() {
    $$('#topicChips .chip').forEach((c) => {
      c.setAttribute('aria-pressed', c.dataset.pack === S.selectedPack ? 'true' : 'false');
    });
    updateStartButtons();
  }

  function renderChallengeSlot() {
    const slot = $('#challengeSlot');
    if (!slot) return;
    slot.innerHTML = '';
    if (S.challenge) {
      const n = S.challenge.desc.q.length;
      slot.innerHTML =
        '<div class="challenge-banner" id="challengeBanner">' +
          '<div><p class="cb-k">도전장 도착</p>' +
          '<p class="cb-t">친구가 같은 ' + n + '경기로 도전장을 보냈습니다</p>' +
          '<p class="cb-s">같은 질문·같은 A/B 배치로 겨루고, ' + n + '경기 중 몇 경기를 똑같이 골랐는지 비교해 보세요.</p></div>' +
          '<div><button type="button" class="btn btn-primary btn-lg" id="btnChallengePlay" data-action="challenge-play">도전장 받기</button> ' +
          '<button type="button" class="btn btn-link" data-action="challenge-dismiss">무시하고 새 월드컵</button></div>' +
        '</div>';
    } else if (S.challengeInvalid) {
      slot.innerHTML =
        '<div class="challenge-banner" id="challengeBanner" style="background:#5a1f18;border-color:#e3b6ad">' +
          '<div><p class="cb-k">도전장 링크 오류</p>' +
          '<p class="cb-t">도전장 링크를 읽을 수 없습니다</p>' +
          '<p class="cb-s">링크가 잘렸거나 질문이 바뀌었을 수 있습니다. 친구에게 다시 복사해 달라고 요청하거나 새 월드컵을 시작하세요.</p></div>' +
          '<div><button type="button" class="btn btn-primary btn-lg" data-action="challenge-dismiss">새 월드컵 시작</button></div>' +
        '</div>';
    }
  }

  function renderMyRecord() {
    const el = $('#myRecord');
    if (!el) return;
    const today = todayKST();
    const cards = [];
    if (S.store.today && S.store.today.date === today && S.store.today.desc) cards.push({ key: 'today', rec: S.store.today, isToday: true });
    const prev = (S.store.history || []).find((h) => h && h.desc && h.date < today);
    if (prev) cards.push({ key: 'prev', rec: prev, isToday: false });
    if (!cards.length) { el.hidden = true; el.innerHTML = ''; return; }
    el.hidden = false;
    el.innerHTML = cards.map((c) => {
      const cup = cupFromDescriptor(c.rec.desc);
      if (!cup) return '';
      applySides(cup, c.rec.desc.s);
      const res = computeResult(cup);
      const nm = res.winners.map((i) => S.surfaces[i].display).join(' · ');
      const dLabel = c.isToday ? '오늘' : c.rec.date.slice(5).replace('-', '.');
      return '<div class="record-card' + (c.isToday ? ' is-today' : '') + '">' +
        '<div><p class="rc-k">' + (c.isToday ? '오늘의 6경기 완료' : '지난 결과') + '</p>' +
        '<p class="rc-v">나는 <b>' + esc(nm) + '</b>파<span class="rc-sub">' + esc(dLabel) + ' · ' + esc(modeLabel(c.rec.desc)) + '</span></p></div>' +
        '<button type="button" class="btn btn-small ' + (c.isToday ? 'btn-primary' : 'btn-ghost') + '" data-action="open-record" data-key="' + c.key + '">결과 보기</button>' +
        '</div>';
    }).join('');
  }

  function updateFooterMeta() {
    const el = $('#footerMeta');
    if (el) el.textContent = '질문 ' + S.duels.length + '개 · AI ' + S.surfaces.length + '곳 · 실제 응답 ' + S.duels.reduce((a, d) => a + d.nOk, 0) + '개 · 측정 주 ' + S.week + ' · 방법론 ' + (S.methodology || '7.2');
  }

  /* ------------------------------ game flow ------------------------------ */
  function clearHash() {
    if (location.hash) {
      try { history.replaceState(null, '', location.pathname + location.search); } catch (e) { /* noop */ }
    }
  }

  function startCup(desc, opts) {
    opts = opts || {};
    const cup = cupFromDescriptor(desc);
    if (!cup) { toast('경기를 준비할 수 없습니다. 새 월드컵을 시작해 주세요.'); return; }
    cup.fromChallenge = !!opts.fromChallenge;
    cup.challengeSides = opts.challengeSides || null;
    S.cup = cup;
    S.result = null;
    S.challengeInvalid = false;
    S.lastOpts = {};
    clearHash();
    showScreen('game');
    renderRound();
    window.scrollTo(0, 0);
  }

  function startSingle(slug) {
    const desc = buildDescriptor('single', { slug: slug });
    if (!desc.q.length) { showHome(); toast('질문을 찾을 수 없습니다.'); return; }
    startCup(desc, {});
  }

  function renderRound() {
    const cup = S.cup;
    const rd = cup.rounds[cup.idx];
    const n = cup.rounds.length;
    // track
    const track = $('#roundTrack');
    if (track) {
      let h = '';
      for (let i = 0; i < n; i++) h += '<span class="rt-seg' + (i < cup.idx ? ' is-done' : (i === cup.idx ? ' is-now' : '')) + '"></span>';
      track.innerHTML = h;
    }
    $('#roundCount').textContent = (cup.idx + 1) + ' / ' + n;
    $('#roundMeta').textContent = modeLabel(cup.desc) + ' · ' + rd.duel.category_group + ' › ' + rd.duel.category_short;
    const q = $('#roundQuestion');
    q.textContent = rd.duel.text;
    const gl = $('#roundGenrank');
    gl.href = GENRANK_Q(rd.duel.slug);
    gl.textContent = 'GenRank.com 질문 원문 ↗';

    const ca = $('#cardA'), cb = $('#cardB');
    ca.classList.remove('is-chosen', 'is-other');
    cb.classList.remove('is-chosen', 'is-other');
    ca.disabled = false; cb.disabled = false;
    ca.setAttribute('aria-pressed', 'false'); cb.setAttribute('aria-pressed', 'false');
    $('#textA').textContent = rd.leftResp.excerpt;
    $('#textB').textContent = rd.rightResp.excerpt;
    $('#ctaA').textContent = '이 답변 고르기';
    $('#ctaB').textContent = '이 답변 고르기';
    ca.setAttribute('aria-label', 'A 답변 선택');
    cb.setAttribute('aria-label', 'B 답변 선택');
    $('#reveal').hidden = true;
    $('#revealChosen').innerHTML = '';
    $('#revealOther').innerHTML = '';
    $('#blindNote').hidden = false;
    $('#blindNote').textContent = '두 답변 모두 실제 GenRank.com 측정 응답입니다. AI 이름은 지금은 가려 두었습니다 — 고르면 바로 공개됩니다.';
    $('#btnNext').textContent = cup.idx === n - 1 ? '결과 보기 →' : '다음 라운드 →';
    const DP = $('#roundDuelPage');
    DP.href = 'g/' + rd.duel.slug + '/';
    try { q.focus({ preventScroll: true }); } catch (e) { /* noop */ }
  }

  function top3Chips(resp) {
    if (!resp.top3.length) return '<span class="muted" style="font-size:.78rem">뽑은 브랜드 없음</span>';
    return resp.top3.map((e, i) =>
      '<span class="brand-chip' + (i === 0 ? ' is-one' : '') + '"><span class="rk">' + (i + 1) + '</span>' + esc(e.name) + '</span>'
    ).join('');
  }

  function officialLine(resp, duel) {
    const off = duel.official_top && duel.official_top.name;
    if (!off) return '<p class="official-line">이 카테고리는 공식 순위 데이터가 없습니다.</p>';
    if (!resp.ents.length) return '<p class="official-line">공식 1위 ‘' + esc(off) + '’ · 이 답변은 1순위 브랜드를 꼽지 않았습니다.</p>';
    if (brandMatch(resp.ents[0].name, off)) {
      return '<p class="official-line is-match">공식 1위 ‘' + esc(off) + '’와 1순위 추천이 일치합니다.</p>';
    }
    return '<p class="official-line is-deviate">공식 1위 ‘' + esc(off) + '’ · 이 답변의 1순위는 ‘' + esc(resp.ents[0].name) + '’</p>';
  }

  function selectSide(side) {
    const cup = S.cup;
    if (!cup) return;
    const rd = cup.rounds[cup.idx];
    if (rd.revealed) return;
    rd.side = side; rd.revealed = true;
    const chosenResp = side === 0 ? rd.leftResp : rd.rightResp;
    const otherResp = side === 0 ? rd.rightResp : rd.leftResp;
    const ca = $('#cardA'), cb = $('#cardB');
    const chosenCard = side === 0 ? ca : cb;
    const otherCard = side === 0 ? cb : ca;
    chosenCard.classList.add('is-chosen');
    otherCard.classList.add('is-other');
    chosenCard.setAttribute('aria-pressed', 'true');
    ca.disabled = true; cb.disabled = true;
    const chosenCta = side === 0 ? $('#ctaA') : $('#ctaB');
    const otherCta = side === 0 ? $('#ctaB') : $('#ctaA');
    chosenCta.textContent = '내 선택 · 정체 공개';
    otherCta.textContent = '다른 쪽';
    $('#blindNote').hidden = true;

    // reveal
    $('#revealLead').innerHTML = '당신이 고른 ' + (side === 0 ? 'A' : 'B') + '는 <b>' + esc(chosenResp.surf.display) + '</b> · ' + esc(chosenResp.surf.provider) + '의 답이었습니다.';
    const sub = $('#revealSub');
    if (sub) {
      sub.textContent = chosenResp.nEnt
        ? '이 답변은 추천 브랜드 ' + chosenResp.nEnt + '개와 인용 출처 ' + chosenResp.citN + '곳을 들었습니다.'
        : '이 답변은 추천 브랜드를 꼽지 않고 기준부터 설명했습니다.';
    }
    const colInner = (resp, tag) =>
      '<h3>' + esc(resp.surf.display) + ' <span class="tag">' + tag + '</span></h3>' +
      '<p class="prov">' + esc(resp.surf.provider) + '</p>' +
      '<div class="brand-line" aria-label="추천 브랜드 Top 3">' + top3Chips(resp) + '</div>' +
      '<p class="stat-line">추천 브랜드 <b>' + resp.nEnt + '</b>개 · 인용 출처 <b>' + resp.citN + '</b>곳</p>' +
      officialLine(resp, rd.duel);
    const chosenCol = $('#revealChosen'), otherCol = $('#revealOther');
    chosenCol.className = 'reveal-col is-chosen';
    chosenCol.innerHTML = colInner(chosenResp, '내 선택 · ' + (side === 0 ? 'A' : 'B'));
    otherCol.className = 'reveal-col';
    otherCol.innerHTML = colInner(otherResp, '다른 쪽 · ' + (side === 0 ? 'B' : 'A'));
    $('#reveal').hidden = false;
    const n = cup.rounds.length;
    $('#btnNext').textContent = cup.idx === n - 1 ? '결과 보기 →' : '다음 라운드 →';
    try { $('#btnNext').focus({ preventScroll: true }); } catch (e) { /* noop */ }
  }

  function nextRound() {
    const cup = S.cup;
    if (!cup) return;
    const rd = cup.rounds[cup.idx];
    if (!rd.revealed) return;
    if (cup.idx < cup.rounds.length - 1) {
      cup.idx++;
      renderRound();
      window.scrollTo(0, 0);
    } else {
      finishCup();
    }
  }

  function finishCup() {
    const cup = S.cup;
    const sides = cup.rounds.map((r) => r.side);
    cup.desc.s = sides.join('');
    const res = computeResult(cup);
    S.result = res;

    // 저장 (오늘의 경기 · 히스토리)
    const rec = { date: todayKST(), mode: cup.desc.mode, pack: cup.desc.pack, desc: JSON.parse(JSON.stringify(cup.desc)), ts: Date.now() };
    if (cup.desc.mode === 'today') S.store.today = rec;
    const key = (h) => h.date + '|' + h.mode + '|' + (h.pack || '') + '|' + (h.desc && h.desc.q ? h.desc.q.join(',') : '');
    S.store.history = [rec].concat((S.store.history || []).filter((h) => key(h) !== key(rec))).slice(0, 14);
    saveStore();

    let challenge = null;
    if (cup.fromChallenge && Array.isArray(cup.challengeSides)) challenge = buildChallengeResult(cup, cup.challengeSides);
    S.currentChallenge = challenge;
    showScreen('result');
    renderResult({ challenge: challenge });
    window.scrollTo(0, 0);
    try { $('#resultTitle').focus({ preventScroll: true }); } catch (e) { /* noop */ }
  }

  /* ------------------------------ result render ------------------------------ */
  function winnersLabel(idxs) {
    if (!idxs.length) return '';
    if (idxs.length === 1) return S.surfaces[idxs[0]].display;
    if (idxs.length === 2) return idxs.map((i) => S.surfaces[i].display).join(' · ');
    return '공동 1위 ' + idxs.length + '곳';
  }
  function sideLabel(idxs) {
    const names = idxs.map((i) => S.surfaces[i].display);
    if (names.length <= 2) return names.join(' · ');
    return names[0] + ' 외 ' + (names.length - 1) + '곳';
  }
  function fanLabel(idxs) {
    if (idxs.length === 1) return S.surfaces[idxs[0]].display + '파';
    if (idxs.length === 2) return idxs.map((i) => S.surfaces[i].display).join(' · ') + ' 공동파';
    return sideLabel(idxs);
  }

  function xIntentUrl() {
    const res = S.result;
    const label = winnersLabel(res.winners);
    const text = res.n === 1
      ? 'AI 취향 블라인드 월드컵 — 이 질문에서 내 선택은 ' + label + '편!'
      : (res.winners.length === 1
        ? '나는 ' + label + '파! AI 취향 블라인드 월드컵 ' + res.n + '경기 — 너는 어떤 AI파?'
        : res.n + '경기 뒤 내 소비 취향과 닮은 AI는 ‘' + label + '’! AI 취향 블라인드 월드컵 — 너는 어떤 AI파?');
    const url = challengeUrl(S.cup.desc);
    return 'https://twitter.com/intent/tweet?text=' + encodeURIComponent(text) + '&url=' + encodeURIComponent(url);
  }

  function challengePanelHTML(ch, res) {
    const senderLabel = sideLabel(ch.senderWinners);
    const myLabel = sideLabel(res.winners);
    const myCount = res.counts[res.winners[0]];
    const senderCount = ch.senderCounts[ch.senderWinners[0]];
    const rows = ch.rows.map((r) =>
      '<li>' +
        '<span class="crn">' + (r.i + 1) + '</span>' +
        '<span class="crq">' + esc(r.duel.text) + '<small>나: ' + esc(r.myResp.surf.display) + ' · 상대: ' + esc(r.senderResp.surf.display) + '</small></span>' +
        '<span class="same ' + (r.same ? 'is-same' : 'is-diff') + '">' + (r.same ? '같음' : '다름') + '</span>' +
      '</li>'
    ).join('');
    return '<div class="challenge-result" id="challengeResult">' +
      '<p class="kicker">도전장 결과 · 같은 ' + ch.n + '경기</p>' +
      '<h2 class="cr-title">나 ' + esc(fanLabel(res.winners)) + ' <span class="vs">VS</span> 상대 ' + esc(fanLabel(ch.senderWinners)) + '</h2>' +
      '<p class="cr-line">' + ch.n + '경기 중 <b>' + ch.sameCount + '경기</b>가 같은 선택이었습니다.</p>' +
      '<div class="cr-grid">' +
        '<div class="cr-side"><p class="cs-k">나</p><p class="cs-v">' + esc(myLabel) + '</p><p class="cs-c">' + (res.winners.length > 1 ? '공동 1위 ' + res.winners.length + '곳 · ' + myCount + '표씩' : myCount + '표') + ' · ' + esc(res.nickname) + '</p></div>' +
        '<div class="cr-side"><p class="cs-k">상대 · 도전장 보낸 사람</p><p class="cs-v">' + esc(senderLabel) + '</p><p class="cs-c">' + (ch.senderWinners.length > 1 ? '공동 1위 ' + ch.senderWinners.length + '곳 · ' + senderCount + '표씩' : senderCount + '표') + '</p></div>' +
      '</div>' +
      '<ol class="cr-rounds">' + rows + '</ol>' +
      '<div class="cr-actions">' +
        '<button type="button" class="btn btn-primary" data-action="copy-challenge">내 도전장 링크 복사</button>' +
        '<button type="button" class="btn btn-ghost" data-action="replay">같은 도전장 다시 받기</button>' +
      '</div>' +
    '</div>';
  }

  function renderResult(opts) {
    opts = opts || {};
    const res = S.result;
    const desc = S.cup.desc;
    const root = $('#resultBody');
    const n = res.n;
    const wLabel = winnersLabel(res.winners);
    const wProvs = Array.from(new Set(res.winners.map((i) => S.surfaces[i].provider)));
    const isTie = res.winners.length > 1;
    const isSingle = n === 1;

    let html = '';
    if (opts.challenge) html += challengePanelHTML(opts.challenge, res);

    html += '<div class="result">';
    html += '<div class="result-head">' +
      '<p class="kicker">' + n + '라운드 완료 · ' + esc(modeLabel(desc)) + ' · 측정 주 ' + esc(S.week) + ' · 출처 GenRank.com</p>' +
      '<p class="result-lead">' + (isSingle ? '이 질문에서 당신이 고른 답은' : '당신의 소비 취향과 닮은 AI는') + '</p>' +
      '<h1 class="result-ai' + (isTie ? ' is-tie-multi' : '') + '" id="resultTitle" tabindex="-1">' + esc(wLabel) + '</h1>' +
      '<p class="result-prov">' + esc(wProvs.join(' · ')) + '</p>' +
      (isTie ? '<p class="tie-note">공동 1위 — ' + res.winners.map((i) => esc(S.surfaces[i].display) + ' ' + res.counts[i] + '표').join(' · ') + ' · 동률은 모두 표시합니다.</p>' : '') +
      (isSingle
        ? '<p class="tie-note">한 질문 대결입니다 — 6경기 월드컵에서 내 취향과 닮은 AI를 찾아보세요.</p>'
        : '<p class="result-nick"><span class="nick-label">취향 별명</span> <b>' + esc(res.nickname) + '</b></p>' +
          '<p class="result-share-note">선택 성향: ' + esc(res.personas[0]) + ' · 근거 성향: ' + esc(res.personas[1]) + ' · 공식 순위: ' + esc(res.personas[2]) + '</p>') +
      '<div class="result-actions">' +
        '<button type="button" class="btn btn-primary btn-lg" id="btnCard" data-action="card">공유 카드 만들기</button>' +
        '<button type="button" class="btn btn-ghost btn-lg" id="btnCopyChallenge" data-action="copy-challenge">도전장 링크 복사</button>' +
        '<a class="btn btn-link" href="' + esc(xIntentUrl()) + '" target="_blank" rel="noopener">X에 공유 ↗</a>' +
        '<button type="button" class="btn btn-link" data-action="replay">같은 경기 다시 하기</button>' +
        '<button type="button" class="btn btn-link" data-action="home">새 월드컵 시작</button>' +
      '</div>' +
      '<p class="result-share-note">도전장 링크를 친구에게 보내면 같은 ' + n + '경기·같은 A/B 배치로 겨루고, 몇 경기를 똑같이 골랐는지 비교해 줄 수 있습니다.</p>' +
    '</div>';

    // 분포 + 지표
    const order = S.surfaces.map((s, i) => ({ i: i, c: res.counts[i] })).sort((a, b) => (b.c - a.c) || (a.i - b.i));
    const distRows = order.map((o) => {
      const s = S.surfaces[o.i];
      const pct = n ? Math.round((o.c / n) * 100) : 0;
      const isTop = o.c === res.max && o.c > 0;
      return '<div class="dist-row' + (isTop ? ' is-top' : '') + '">' +
        '<div class="dn"><span>' + esc(s.display) + '</span><small>' + esc(s.provider) + '</small></div>' +
        '<div class="dist-bar" role="img" aria-label="' + esc(s.display) + ' ' + o.c + '표"><i style="width:' + pct + '%;' + (o.c === 0 ? 'background:transparent' : '') + '"></i></div>' +
        '<div class="dc">' + o.c + '표</div>' +
      '</div>';
    }).join('');

    const matchPct = res.matchRate == null ? null : Math.round(res.matchRate * 100);
    const metrics =
      '<div class="metric-cards">' +
        '<div class="metric-card"><p class="mk">공식 1위 일치</p><p class="mv">' + (matchPct == null ? '—' : matchPct + '<small>%</small>') + '</p>' +
          '<p class="md">' + (res.counted ? res.matched + ' / ' + res.counted + '경기 · ' + esc(res.officialLabel) : '공식 순위와 비교할 수 있는 경기가 없습니다') + '</p></div>' +
        '<div class="metric-card"><p class="mk">평균 제시 브랜드</p><p class="mv">' + res.avgBrands.toFixed(1) + '<small>개</small></p>' +
          '<p class="md">고른 답변 ' + n + '개가 꼽은 브랜드 수 평균</p></div>' +
        '<div class="metric-card"><p class="mk">평균 인용 출처</p><p class="mv">' + res.avgCites.toFixed(1) + '<small>곳</small></p>' +
          '<p class="md">고른 답변 ' + n + '개가 밝힌 인용 출처 수 평균</p></div>' +
      '</div>' +
      '<p class="rule-note">공식 1위 일치 = 고른 답변의 1순위 추천 브랜드가 그 카테고리 GenRank 공식 1위(측정 주 ' + esc(S.week) + ')와 같은 경기 수(브랜드명 정규화 비교: 대소문자·공백·괄호 속 표기 제거 후 같거나 포함). 절반 이상이면 ‘공식 1위 추종형’, 못 미치면 ‘숨은 보석 발굴형’입니다. 평균 제시 브랜드 수·인용 출처 수는 고른 답변의 entities·citations 개수 평균입니다.</p>';

    const roundItems = res.rounds.map((p) => {
      const tagCls = p.offState === 'match' ? 'is-match' : (p.offState === 'deviate' ? 'is-deviate' : 'is-na');
      const tagTxt = p.offState === 'match' ? '공식 1위 일치' : (p.offState === 'deviate' ? '발굴' : '비교 불가');
      return '<li class="round-item">' +
        '<span class="rn">' + (p.i + 1) + '</span>' +
        '<div><p class="rq">' + esc(p.duel.text) + '<a class="rlink" href="g/' + esc(p.duel.slug) + '/">6개 답변 비교 →</a></p>' +
          '<p class="rm">내 선택 <b>' + esc(p.chosen.surf.display) + '</b> · 다른 쪽 ' + esc(p.other.surf.display) + ' · 브랜드 ' + p.chosen.nEnt + '개 · 인용 ' + p.chosen.citN + '곳</p></div>' +
        '<span class="rtag ' + tagCls + '">' + tagTxt + '</span>' +
      '</li>';
    }).join('');

    html +=
      '<div class="result-grid">' +
        '<section class="rpanel" aria-label="AI별 선택 수"><h2>AI별 선택 수 <small>' + n + '경기 중</small></h2>' + distRows + '</section>' +
        '<section class="rpanel" aria-label="내 선택 파생 지표"><h2>내 선택 파생 지표 <small>실제 데이터로만 계산</small></h2>' + metrics + '</section>' +
      '</div>' +
      '<section class="rpanel result-rounds" aria-label="라운드별 선택 요약"><h2>라운드별 선택 <small>내 선택 vs 다른 쪽</small></h2><ol class="round-list">' + roundItems + '</ol></section>' +
      '<p class="result-foot">측정 주 ' + esc(S.week) + ' · GenRank.com 주간 인덱스(API v2) · GenRank 개발 트랙 출품작 0151 · 응답 발췌는 실제 GenRank.com 응답 원문에서 마크다운만 정리한 것입니다. 파생 지표와 ‘취향 별명’은 이 앱이 계산한 재미용 지표이며 GenRank.com의 공식 판정이 아닙니다.</p>' +
    '</div>';

    root.innerHTML = html;
    const c = opts.challenge;
    if (c) {
      const cr = $('#challengeResult');
      if (cr) cr.dataset.same = String(c.sameCount);
    }
  }

  /* ------------------------------ share card ------------------------------ */
  function fitText(ctx, text, maxW) {
    let t = String(text == null ? '' : text);
    if (ctx.measureText(t).width <= maxW) return t;
    while (t.length > 1 && ctx.measureText(t + '…').width > maxW) t = t.slice(0, -1);
    return t + '…';
  }
  function rr(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  function drawShareCard(ctx, res, opts) {
    opts = opts || {};
    const W = 1080, H = 1350;
    const ink = '#14213d', ink2 = '#2d3a5c', ink3 = '#5a6684', cream = '#f4ecda', gold = '#b98f2e', gold2 = '#e2c26d', paper = '#fdf9ef';
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = cream; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = 'rgba(20,33,61,.045)'; ctx.lineWidth = 2;
    for (let y = 64; y < H; y += 46) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
    ctx.strokeStyle = ink; ctx.lineWidth = 8; ctx.strokeRect(28, 28, W - 56, H - 56);
    ctx.strokeStyle = gold; ctx.lineWidth = 2; ctx.strokeRect(44, 44, W - 88, H - 88);

    // header
    ctx.fillStyle = gold2; ctx.fillRect(84, 82, 98, 98);
    ctx.fillStyle = ink; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.font = '900 30px "Noto Serif KR", serif';
    ctx.fillText('월드컵', 133, 134);
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = ink; ctx.font = '900 44px "Noto Serif KR", serif';
    ctx.fillText('AI 취향 블라인드 월드컵', 206, 126);
    ctx.fillStyle = ink3; ctx.font = '700 25px "Noto Sans KR", sans-serif';
    ctx.fillText('측정 주 ' + S.week + ' · 출처 GenRank.com · 개발 트랙 출품작 0151', 206, 166);
    ctx.strokeStyle = gold; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(84, 208); ctx.lineTo(W - 84, 208); ctx.stroke();

    // headline
    let y = 278;
    const wLabel = winnersLabel(res.winners);
    const wProvs = Array.from(new Set(res.winners.map((i) => S.surfaces[i].provider))).join(' · ');
    const ch = opts.challenge;
    let lead, big, sub;
    if (ch) {
      const senderLabel = sideLabel(ch.senderWinners);
      lead = '도전장 결과 — ' + ch.n + '경기 중 ' + ch.sameCount + '경기 같은 선택';
      big = '나 ' + fanLabel(res.winners);
      sub = '상대 ' + fanLabel(ch.senderWinners) + ' · 내 취향 별명: ' + res.nickname;
    } else {
      lead = '나의 소비 취향과 닮은 AI는';
      big = wLabel;
      sub = wProvs + ' · 취향 별명: ' + res.nickname;
    }
    ctx.fillStyle = ink3; ctx.font = '700 36px "Noto Sans KR", sans-serif';
    ctx.fillText(fitText(ctx, lead, W - 168), 84, y);
    y += 20;
    let size = 122;
    do { ctx.font = '900 ' + size + 'px "Noto Serif KR", serif'; if (ctx.measureText(big).width <= W - 168) break; size -= 6; } while (size > 44);
    y += size; ctx.fillStyle = ink; ctx.fillText(fitText(ctx, big, W - 168), 84, y);
    y += 46; ctx.fillStyle = gold; ctx.font = '800 27px "Noto Sans KR", sans-serif';
    ctx.fillText(fitText(ctx, sub, W - 168), 84, y);

    // nickname badge
    y += 92;
    const badgeH = 68;
    const badgeW = Math.min(W - 168, Math.max(420, ctx.measureText(res.nickname).width + 300));
    ctx.fillStyle = ink; rr(ctx, 84, y - 50, badgeW, badgeH, 5); ctx.fill();
    ctx.fillStyle = gold2; ctx.font = '800 22px "Noto Sans KR", sans-serif'; ctx.textBaseline = 'middle';
    ctx.fillText('취향 별명', 106, y - 16);
    ctx.fillStyle = '#fff7e2'; ctx.font = '700 31px "Noto Serif KR", serif';
    ctx.fillText(fitText(ctx, res.nickname, badgeW - 190), 210, y - 15);
    ctx.textBaseline = 'alphabetic';

    // round summary
    y += 66;
    ctx.fillStyle = ink; ctx.font = '900 32px "Noto Serif KR", serif';
    ctx.fillText(ch ? ch.n + '경기 선택 요약' : res.n + '경기 선택 요약', 84, y);
    y += 16;
    const rows = ch ? ch.rows.map((r, i) => ({ i: i, duel: r.duel, model: r.myResp.surf.display, sender: r.senderResp.surf.display, same: r.same })) : null;
    const count = Math.min(6, res.rounds.length);
    for (let i = 0; i < count; i++) {
      const p = res.rounds[i];
      ctx.fillStyle = (i % 2) ? 'rgba(20,33,61,.05)' : 'rgba(253,249,239,.85)';
      rr(ctx, 76, y, W - 152, 60, 4); ctx.fill();
      ctx.fillStyle = gold; ctx.font = '900 28px "Noto Serif KR", serif';
      ctx.fillText(String(i + 1), 96, y + 39);
      ctx.fillStyle = ink; ctx.font = '700 23px "Noto Sans KR", sans-serif';
      ctx.fillText(fitText(ctx, p.duel.category_short + ' — ' + p.duel.text, 540), 134, y + 39);
      ctx.textAlign = 'right'; ctx.fillStyle = ink2; ctx.font = '800 23px "Noto Sans KR", sans-serif';
      if (rows) {
        ctx.fillText(fitText(ctx, (rows[i].same ? '같음 · ' : '다름 · ') + rows[i].model + ' / ' + rows[i].sender, 330), W - 96, y + 39);
      } else {
        ctx.fillText(fitText(ctx, p.chosen.surf.display, 320), W - 96, y + 39);
      }
      ctx.textAlign = 'left';
      y += 66;
    }

    // footer
    const fy = H - 196;
    ctx.strokeStyle = gold; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(84, fy - 44); ctx.lineTo(W - 84, fy - 44); ctx.stroke();
    ctx.fillStyle = ink; ctx.font = '900 54px "Noto Serif KR", serif';
    ctx.fillText(opts.url ? fitText(ctx, '너는 어떤 AI파?', W - 168) : '너는 어떤 AI파?', 84, fy + 6);
    ctx.fillStyle = ink2; ctx.font = '700 27px "Noto Sans KR", sans-serif';
    ctx.fillText(fitText(ctx, opts.url || '', W - 168), 84, fy + 58);
    ctx.fillStyle = ink3; ctx.font = '600 22px "Noto Sans KR", sans-serif';
    ctx.fillText('측정 주 ' + S.week + ' · GenRank.com 주간 인덱스(API v2) · GenRank 개발 트랙 출품작 0151', 84, fy + 100);
    ctx.fillStyle = gold; ctx.font = '700 22px "Noto Sans KR", sans-serif';
    ctx.fillText('6개 AI의 실제 답변을 이름만 가려 겨루는 취향 게임 · 모든 질문·답변 출처 GenRank.com', 84, fy + 130);
  }

  async function openShareCard() {
    const res = S.result;
    if (!res) return;
    try { if (document.fonts && document.fonts.ready) await document.fonts.ready; } catch (e) { /* noop */ }
    const cv = $('#shareCanvas');
    const ctx = cv.getContext('2d');
    const ch = S.currentChallenge || null;
    const siteUrl = location.host + location.pathname;
    drawShareCard(ctx, res, { challenge: ch, url: siteUrl });
    let dataUrl;
    try { dataUrl = cv.toDataURL('image/png'); } catch (e) { toast('공유 카드를 만들지 못했습니다.'); return; }
    const img = $('#sharePreview');
    img.src = dataUrl;
    img.alt = '공유 카드 미리보기 — ' + winnersLabel(res.winners);
    const a = $('#btnDownloadCard');
    a.href = dataUrl;
    a.download = 'ai-taste-worldcup-' + res.winners.map((i) => S.surfaces[i].slug).join('-') + '.png';
    $('#cardModal').hidden = false;
    try { $('#btnCloseModal').focus(); } catch (e) { /* noop */ }
  }

  function closeModal() {
    const m = $('#cardModal'); if (m) m.hidden = true;
    const f = $('#fallbackModal'); if (f) f.hidden = true;
  }

  /* ------------------------------ clipboard / toast ------------------------------ */
  let toastTimer = null;
  function toast(msg) {
    const el = $('#toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('is-on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('is-on'), 2800);
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) { /* fallback */ }
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '-1000px';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }

  function openCopyFallback(text) {
    const m = $('#fallbackModal');
    const ta = $('#fallbackText');
    if (!m || !ta) return;
    ta.value = text;
    m.hidden = false;
    setTimeout(() => { try { ta.focus(); ta.select(); } catch (e) { /* noop */ } }, 30);
  }

  async function copyChallenge() {
    if (!S.cup) return;
    const url = challengeUrl(S.cup.desc);
    const ok = await copyText(url);
    if (ok) toast('도전장 링크를 복사했습니다 — 친구에게 보내 보세요.');
    else openCopyFallback(url);
  }

  /* ------------------------------ actions ------------------------------ */
  function guardedStart(fn) {
    if (!S.ready) { toast('데이터를 불러오는 중입니다…'); return; }
    fn();
  }

  function openRecord(key) {
    let rec = null;
    if (key === 'today') rec = S.store.today;
    else if (key === 'prev') rec = (S.store.history || []).find((h) => h && h.desc && h.date < todayKST());
    if (!rec) return;
    const cup = cupFromDescriptor(rec.desc);
    if (!cup) return;
    applySides(cup, rec.desc.s);
    S.cup = cup;
    S.result = computeResult(cup);
    S.currentChallenge = null;
    showScreen('result');
    renderResult({});
    window.scrollTo(0, 0);
  }

  function doAction(act, el) {
    switch (act) {
      case 'start-today':
        guardedStart(() => startCup(buildDescriptor('today', { pack: S.selectedPack || null }), {}));
        break;
      case 'start-free':
        guardedStart(() => startCup(buildDescriptor('free', { pack: S.selectedPack || null }), {}));
        break;
      case 'chip': {
        const id = el.dataset.pack;
        S.selectedPack = S.selectedPack === id ? null : id;
        updateTopicUI();
        break;
      }
      case 'challenge-play':
        if (S.challenge) startCup(S.challenge.desc, { fromChallenge: true, challengeSides: S.challenge.sides });
        break;
      case 'challenge-dismiss':
        S.challenge = null;
        S.challengeInvalid = false;
        clearHash();
        showHome();
        break;
      case 'quit':
        clearHash();
        showHome();
        break;
      case 'select':
        selectSide(Number(el.dataset.side));
        break;
      case 'next':
        nextRound();
        break;
      case 'card':
        openShareCard();
        break;
      case 'copy-challenge':
        copyChallenge();
        break;
      case 'replay':
        if (S.cup) {
          const desc = Object.assign({}, S.cup.desc, { s: '' });
          const wasChallenge = S.cup.fromChallenge;
          const cs = S.cup.challengeSides;
          startCup(desc, wasChallenge ? { fromChallenge: true, challengeSides: cs } : {});
        }
        break;
      case 'home':
        clearHash();
        showHome();
        break;
      case 'open-record':
        openRecord(el.dataset.key);
        break;
      case 'retry':
        loadData();
        break;
      case 'close-modal':
        closeModal();
        break;
      case 'close-fallback':
        closeModal();
        break;
      default:
        break;
    }
  }

  /* ------------------------------ hash routing ------------------------------ */
  function parseChallenge(hash) {
    const h = String(hash || '').replace(/^#/, '');
    if (!h) return null;
    let params;
    try { params = new URLSearchParams(h.replace(/\+/g, ' ')); } catch (e) { return { invalid: true }; }
    if (params.get('c') !== '1') return null;
    const q = (params.get('q') || '').split(',').map((s) => s.trim()).filter(Boolean);
    const p = (params.get('p') || '').trim();
    const s = (params.get('s') || '').trim();
    if (!q.length || q.length > 6 || p.length !== q.length || !/^[01]+$/.test(s) || s.length !== q.length) return { invalid: true };
    return { valid: true, desc: { v: 7, mode: 'challenge', pack: null, q: q, p: p, s: '' }, sides: s.split('').map((c) => (c === '1' ? 1 : 0)) };
  }

  function routeFromHash() {
    const h = location.hash || '';
    S.challenge = null;
    S.challengeInvalid = false;
    if (h.indexOf('#q=') === 0) {
      const slug = decodeURIComponent(h.slice(3));
      if (S.duelBySlug.has(slug)) { startSingle(slug); return; }
      showHome();
      toast('질문을 찾을 수 없습니다.');
      return;
    }
    if (h.indexOf('#c=') === 0) {
      const parsed = parseChallenge(h);
      if (parsed && parsed.valid) {
        const cup = cupFromDescriptor(parsed.desc);
        if (cup) { S.challenge = { desc: parsed.desc, sides: parsed.sides }; showHome(); return; }
      }
      S.challengeInvalid = true;
      showHome();
      return;
    }
    showHome();
  }

  /* ------------------------------ load ------------------------------ */
  async function loadData() {
    hideError(); hideEmpty();
    const banner = $('#loadBanner');
    if (banner) banner.hidden = false;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    let raw;
    try {
      const res = await fetch('data/jury_data.json', { signal: ctrl.signal, cache: 'no-cache' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      try { raw = await res.json(); } catch (e) { throw new Error('JSON_PARSE'); }
    } catch (err) {
      clearTimeout(timer);
      if (banner) banner.hidden = true;
      S.ready = false;
      if (err && err.name === 'AbortError') {
        showError('데이터 응답이 너무 늦어 중단했습니다', '8초 안에 GenRank 주간 데이터(jury_data.json)를 받지 못했습니다. 네트워크가 느리거나 서버가 응답하지 않았을 수 있습니다.');
      } else if (err && String(err.message) === 'JSON_PARSE') {
        showError('데이터를 읽지 못했습니다', 'jury_data.json 파일 형식이 올바르지 않습니다. 데이터를 다시 수집해 주세요.');
      } else {
        showError('데이터를 불러오지 못했습니다', '요청이 실패했습니다 (' + ((err && err.message) || '네트워크 오류') + ').');
      }
      return;
    }
    clearTimeout(timer);
    if (banner) banner.hidden = true;

    const prepared = prepare(raw || {});
    S.surfaces = prepared.surfaces;
    S.duels = prepared.duels;
    S.duelBySlug = new Map(S.duels.map((d) => [d.slug, d]));
    S.week = (raw && raw.week_start) || '2026-12-20';
    S.methodology = (raw && raw.methodology_version) || '7.2';
    S.categoriesCount = (raw && Array.isArray(raw.categories)) ? raw.categories.length : 0;
    S.store = loadStore();
    S.ready = true;

    if (!S.duels.length) { showEmpty(); return; }
    routeFromHash();
  }

  /* ------------------------------ init ------------------------------ */
  function init() {
    $$('.js-week').forEach((el) => { el.textContent = S.week; });
    document.addEventListener('click', function (e) {
      const t = e.target.closest ? e.target.closest('[data-action]') : null;
      if (!t) return;
      const act = t.dataset.action;
      if (act === 'select' && t.disabled) return;
      doAction(act, t);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        const m = $('#cardModal'), f = $('#fallbackModal');
        if ((m && !m.hidden) || (f && !f.hidden)) { e.preventDefault(); closeModal(); }
        return;
      }
      if (S.screen === 'game' && S.cup) {
        const rd = S.cup.rounds[S.cup.idx];
        if (!rd.revealed && (e.key === 'a' || e.key === 'A' || e.key === '1')) { selectSide(0); }
        else if (!rd.revealed && (e.key === 'b' || e.key === 'B' || e.key === '2')) { selectSide(1); }
        else if (rd.revealed && e.key === 'Enter' && document.activeElement && document.activeElement.id !== 'btnNext') { /* 버튼 기본 동작에 맡김 */ }
      }
    });
    window.addEventListener('hashchange', function () { if (S.ready && S.screen !== 'game') routeFromHash(); });
    loadData();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
