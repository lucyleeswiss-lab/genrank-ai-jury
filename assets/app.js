/* ==========================================================================
   AI 출처 에코 감사관 — 인용 편향 · 주간 급변 · 블라인드 근거 검증기
   - 데이터: data/jury_data.json (GenRank.com API v2 주간 스냅샷, 출처 표기)
   - ① 인용 출처 에코 감사(출처 독립성 지수)  ② 주간 급변 이상치 레이더
   - ③ 블라인드 근거 원문 검증  ④ 출처 독립성 순위 · 주간 급변 이상치 요약
   - 순수 바닐라 JS. 빌드 도구 없음.
   ========================================================================== */
(function () {
  'use strict';

  /* ------------------------------ 유틸 ------------------------------ */
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const sum = (arr) => arr.reduce((a, b) => a + b, 0);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const pct1 = (x) => (x * 100).toFixed(1);
  const pct0 = (x) => Math.round(x * 100);
  const SERIF = '"Noto Serif KR","Noto Serif CJK KR","Nanum Myeongjo",Georgia,serif';
  const SANS = '"Noto Sans KR","Noto Sans CJK KR","Apple SD Gothic Neo",system-ui,sans-serif';

  /* ------------------------------ GenRank.com 원본 링크 ------------------------------ */
  // 실제 동작하는 주소만 사용: /ko-kr/c/{category key}, /ko-kr/q/{question slug}, /ko-kr/e/{brand slug}
  const GR = 'https://www.genrank.com/ko-kr';
  const catUrl = (key) => `${GR}/c/${encodeURIComponent(key)}`;
  const qUrl = (slug) => `${GR}/q/${encodeURIComponent(slug)}`;
  const eUrl = (slug) => `${GR}/e/${encodeURIComponent(slug)}`;
  const ext = '<span class="gr-ext" aria-hidden="true">↗</span>';
  const grA = (href, label, cls) => `<a class="${cls || 'gr-link'}" href="${esc(href)}" target="_blank" rel="noopener">${esc(label)}${ext}</a>`;
  const catLink = (cat, label) => grA(catUrl(cat.key), label || `GenRank ‘${cat.short}’ 원본 보기`, 'gr-link');
  const qLink = (slug, label) => grA(qUrl(slug), label || 'GenRank 질문 원본 보기', 'gr-link');
  const brandAnchor = (cat, name) => {
    const r = ((cat && cat.rankings) || []).find((x) => x.name === name || x.slug === name);
    return (r && r.slug) ? grA(eUrl(r.slug), name, 'gr-brand') : esc(name);
  };

  /* ------------------------------ 상태 ------------------------------ */
  let DATA = null;
  let SURF = [];          // 6개 AI 표면
  let CATS = [];          // 60개 카테고리
  const CATMAP = {};
  const STATS = {};
  const ECHO_CACHE = {};

  const state = {
    tab: 'audit',      // audit(기본) | wow | blind | rank
    cat: 'services-restaurant-brands',
    wowQuery: '',      // 주간 급변 검색어
    wowDir: 'all',     // all | up | down
    wowSig: 'all',     // all | single | big | new | audited
    wowCat: 'all',     // 카테고리 key 또는 all
    blindPick: null,   // 블라인드에서 고른 답변의 model_id
    blindOrder: null,  // 섞인 답변 순서(model_id 배열)
    blindCat: null,    // blindOrder가 만들어진 카테고리 key
    blindSeed: 0,      // 다시 하기용 시드
  };

  const ANOM = 5;                 // 주간 급변 기준: 전주 대비 공식 순위 ±5위 이상
  const BIG = 10;                 // 대폭 변동 기준: ±10위 이상
  const SINGLE_AI_SHARE = 0.6;    // 단일 AI 쏠림 신호: 한 AI가 언급의 60% 이상(2건 이상)
  const SLOW_MS = 1200;           // 이보다 늦으면 로딩 배너 표시
  const FETCH_TIMEOUT_MS = 8000;  // AbortController 타임아웃

  let loadTimer = null;
  let loadAbort = null;
  let loadInFlight = false;

  /* ------------------------------ 계산 ------------------------------ */
  function isAudited(cat) {
    return !!(cat && cat.witness && Array.isArray(cat.witness.responses) &&
      cat.witness.responses.some((r) => r && r.status === 'ok' && r.excerpt));
  }

  function auditedCats() { return CATS.filter(isAudited); }

  function buildStats(cat) {
    const rankById = {};
    (cat.rankings || []).forEach((r) => { rankById[r.id] = r; });
    const rows = ((cat.matrix && cat.matrix.rows) || []).map((row) => {
      const rk = rankById[row.id];
      const officialRank = row.rank != null ? row.rank : (rk ? rk.rank : null);
      const prevRank = rk && rk.previous_rank != null ? rk.previous_rank : null;
      const rankDelta = (prevRank != null && officialRank != null) ? (prevRank - officialRank) : null;
      const cells = {};
      const counts = {};
      let mentions = 0, trials = 0, topSurf = null;
      for (const s of SURF) {
        const c = (row.cells && row.cells[s.model_id]) || {};
        const m = c.mentions || 0, t = c.trials || 0;
        cells[s.model_id] = t > 0 ? m / t : 0;
        counts[s.model_id] = { mentions: m, trials: t };
        mentions += m; trials += t;
        if (!topSurf || m > counts[topSurf.model_id].mentions) topSurf = s;
      }
      const totMentions = (row.total && row.total.mentions != null) ? row.total.mentions : mentions;
      const totTrials = (row.total && row.total.trials != null) ? row.total.trials : trials;
      const topMentions = topSurf ? counts[topSurf.model_id].mentions : 0;
      const topShare = mentions > 0 ? topMentions / mentions : 0;
      const rate = totTrials > 0 ? totMentions / totTrials : 0;

      // 일시적 바이럴·캠페인 개입 의심 신호 (휴리스틱)
      const signals = [];
      if (rankDelta != null && Math.abs(rankDelta) >= ANOM) {
        if (Math.abs(rankDelta) >= BIG) {
          signals.push({ key: 'big', cls: 'sig-big', text: `대폭 급변 ${rankDelta > 0 ? '▲' : '▼'}${Math.abs(rankDelta)}위` });
        }
        if (rankDelta > 0 && prevRank != null && prevRank > 15 && officialRank != null && officialRank <= 15) {
          signals.push({ key: 'new', cls: 'sig-new', text: `전주 ${prevRank}위(15위 밖) → 이번 주 ${officialRank}위 진입` });
        }
        if (mentions >= 2 && topShare >= SINGLE_AI_SHARE) {
          signals.push({ key: 'single', cls: 'sig-single', text: `단일 AI 쏠림 — ${topSurf.short} ${topMentions}/${mentions}건 (${pct0(topShare)}%)` });
        }
      }
      return {
        id: row.id, slug: row.slug, name: row.name, officialRank, prevRank, rankDelta,
        cells, counts, mentions, trials, totMentions, totTrials, rate, topSurf, topMentions, topShare, signals,
      };
    });
    return { rows };
  }

  /* ------------------------------ 출처 에코 감사 (Citation Echo & Independence Audit) ------------------------------ */
  // 6개 AI 원문 응답(witness.responses)의 citations를 도메인 단위로 집계.
  // 출처 독립성 지수 = 100 × (1 − 최다 인용 도메인 점유율). 높을수록 여러 출처로 분산(독립 교차검증), 낮을수록 특정 도메인 쏠림(에코).
  function buildEcho(cat) {
    const w = cat && cat.witness;
    if (!w || !Array.isArray(w.responses) || !w.responses.length) return null;
    const byModel = {};
    w.responses.forEach((r) => { if (r && r.model_id) byModel[r.model_id] = r; });
    const inst = [];
    const perModelInst = {};
    SURF.forEach((s) => {
      const r = byModel[s.model_id];
      if (!r || r.status !== 'ok') return;
      const seen = new Set();
      perModelInst[s.model_id] = [];
      (r.citations || []).forEach((c) => {
        const dom = String((c && c.domain) || '').trim();
        if (!dom) return;
        const url = c.url || dom;
        if (seen.has(url)) return; // 응답 안에서 같은 링크 중복 제거
        seen.add(url);
        const x = { model: s.model_id, domain: dom, url, title: c.title || dom };
        inst.push(x); perModelInst[s.model_id].push(x);
      });
    });
    const total = inst.length;
    const domMap = new Map();
    inst.forEach((x) => {
      let d = domMap.get(x.domain);
      if (!d) { d = { domain: x.domain, count: 0, ais: new Set(), urls: [] }; domMap.set(x.domain, d); }
      d.count++; d.ais.add(x.model); d.urls.push(x.url);
    });
    const domains = Array.from(domMap.values()).sort((a, b) => (b.count - a.count) || (b.ais.size - a.ais.size) || a.domain.localeCompare(b.domain));
    const distinctDomains = domains.length;
    if (!total || !distinctDomains) {
      return {
        empty: true, total: 0, distinctDomains: 0, domains: [],
        perAI: SURF.map((s) => {
          const r = byModel[s.model_id];
          const ok = !!(r && r.status === 'ok' && r.excerpt);
          return { surface: s, ok, excerpt: r && r.excerpt ? r.excerpt : '', count: 0, uniqueDomains: 0, domains: [], overlapCount: 0, concentration: 0, topDomain: null, topCount: 0, flag: { cls: 'muted', text: '인용 출처 없음' } };
        }),
        top: null, topShare: 0, independence: 0, sharedCount: 0, sharedDomains: 0, sharedShare: 0, singleCount: 0,
        level: '인용 출처 없음', levelCls: 'echo-mid',
        verdictText: '이 질문의 응답에는 인용 출처가 없어 출처 감사를 계산할 수 없습니다.',
      };
    }
    const top = domains[0];
    const topShare = top.count / total;
    const independence = Math.round(100 * (1 - topShare));
    const shared = domains.filter((d) => d.ais.size >= 2);
    const sharedCount = sum(shared.map((d) => d.count));
    const sharedShare = sharedCount / total;
    const singleCount = total - sharedCount;
    let level, levelCls;
    if (independence >= 78) { level = '독립 출처 교차검증 우수'; levelCls = 'echo-good'; }
    else if (independence >= 68) { level = '일부 쏠림 — 원문 확인 권장'; levelCls = 'echo-mid'; }
    else { level = '특정 도메인 쏠림 — 에코 주의'; levelCls = 'echo-bad'; }

    const perAI = SURF.map((s) => {
      const r = byModel[s.model_id];
      const ok = !!(r && r.status === 'ok' && r.excerpt);
      const myInst = perModelInst[s.model_id] || [];
      const localCnt = {};
      myInst.forEach((x) => { localCnt[x.domain] = (localCnt[x.domain] || 0) + 1; });
      const myDomSet = Array.from(new Set(myInst.map((x) => x.domain))).sort((a, b) => localCnt[b] - localCnt[a]);
      const myTopDom = myDomSet[0] || null;
      const topCount = myTopDom ? localCnt[myTopDom] : 0;
      const overlapCount = myDomSet.filter((d) => domMap.get(d) && domMap.get(d).ais.size >= 2).length;
      const concentration = myInst.length ? topCount / myInst.length : 0;
      let flag = { cls: 'ok', text: '여러 출처로 분산' };
      if (!myInst.length) flag = { cls: 'muted', text: '인용 출처 없음' };
      else if (concentration >= 0.999 && myInst.length >= 2) flag = { cls: 'warn', text: `단일 도메인 집중 — ${myTopDom} ${topCount}건` };
      else if (concentration >= 0.75 && myInst.length >= 2) flag = { cls: 'warn', text: `한 도메인에 집중 (${pct0(concentration)}%)` };
      else if (myDomSet.length === 1) flag = { cls: 'muted', text: `단일 출처 — ${myTopDom}` };
      return {
        surface: s, ok, excerpt: r && r.excerpt ? r.excerpt : '', count: myInst.length, uniqueDomains: myDomSet.length,
        domains: myDomSet, overlapCount, concentration, topDomain: myTopDom, topCount, flag,
      };
    });

    let verdictText;
    if (levelCls === 'echo-bad') {
      verdictText = `6개 AI가 인용한 ${total}건 중 ${top.count}건(${pct1(topShare)}%)이 ${top.domain} 한 곳에 쏠려 있습니다. 출처 독립성 지수 ${independence}/100 — ‘특정 도메인 쏠림(에코 주의)’ 단계입니다. 같은 사이트의 정보가 여러 AI의 답에 반복 반영됐을 가능성이 있어, 이 추천을 그대로 옮기기 전에 원문과 다른 출처를 직접 확인하세요.`;
    } else if (levelCls === 'echo-mid') {
      verdictText = `${total}건 중 ${top.count}건(${pct1(topShare)}%)이 ${top.domain}에 모여 일부 쏠림이 있습니다. 출처 독립성 지수 ${independence}/100 — 6개 AI가 ${distinctDomains}개 도메인을 근거로 삼았고, 두 명 이상의 AI가 함께 인용한 출처는 ${pct1(sharedShare)}%입니다. 원문 확인을 권장합니다.`;
    } else {
      verdictText = `가장 많이 인용된 ${top.domain}도 ${pct1(topShare)}%(${top.count}/${total}건)에 그쳤습니다. 6개 AI가 서로 다른 ${distinctDomains}개 도메인을 근거로 삼았고, 두 명 이상의 AI가 함께 인용한 출처는 ${pct1(sharedShare)}%입니다. 출처 독립성 지수 ${independence}/100 — 독립 출처 교차검증이 잘 된 편입니다.`;
    }
    return { empty: false, total, distinctDomains, domains, perAI, top, topShare, independence, sharedCount, sharedDomains: shared.length, sharedShare, singleCount, level, levelCls, verdictText };
  }

  function getEcho(cat) {
    if (!cat) return null;
    if (!Object.prototype.hasOwnProperty.call(ECHO_CACHE, cat.key)) ECHO_CACHE[cat.key] = buildEcho(cat);
    return ECHO_CACHE[cat.key];
  }

  /* ------------------------------ 주간 급변 (WoW Anomaly Radar) ------------------------------ */
  function globalAnomalies() {
    const out = [];
    CATS.forEach((cat) => {
      const st = STATS[cat.key];
      if (!st) return;
      const echo = isAudited(cat) ? getEcho(cat) : null;
      st.rows.forEach((r) => {
        if (r.rankDelta != null && Math.abs(r.rankDelta) >= ANOM) {
          out.push({ cat, r, audited: !!(echo && !echo.empty), echo });
        }
      });
    });
    return out;
  }

  function anomalySummary() {
    const all = globalAnomalies();
    const ups = all.filter((x) => x.r.rankDelta > 0);
    const downs = all.filter((x) => x.r.rankDelta < 0);
    const catSet = new Set(all.map((x) => x.cat.key));
    const cnt = (key) => all.filter((x) => x.r.signals.some((s) => s.key === key)).length;
    const catCounts = {};
    all.forEach((x) => { catCounts[x.cat.key] = (catCounts[x.cat.key] || 0) + 1; });
    return {
      all, ups, downs, cats: catSet.size, catCounts,
      single: cnt('single'), big: cnt('big'), fresh: cnt('new'),
      audited: all.filter((x) => x.audited).length,
      topUp: [...all].sort((a, b) => b.r.rankDelta - a.r.rankDelta)[0] || null,
      topDown: [...all].sort((a, b) => a.r.rankDelta - b.r.rankDelta)[0] || null,
    };
  }

  /* ------------------------------ 블라인드 근거 검증 (Blind Witness Test) ------------------------------ */
  function hashStr(s) { let h = 2166136261; const t = String(s); for (let i = 0; i < t.length; i++) { h ^= t.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
  function mulberry32(a) { return function () { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  function shuffleWith(arr, rnd) { const a = arr.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const tmp = a[i]; a[i] = a[j]; a[j] = tmp; } return a; }
  function escapeReg(s) { return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function blurMaskList(cat) {
    const set = new Set();
    const GENERIC_HEADS = new Set(['하나', '우리', '미소', '처음', '오늘', '진짜', '모두', '가장', '그냥', '정말']);
    const add = (n) => {
      const t = String(n == null ? '' : n).trim();
      if (t.length < 2) return;
      set.add(t);
      const noParen = t.replace(/\s*\([^)]*\)\s*/g, ' ').replace(/\s+/g, ' ').trim();
      if (noParen.length >= 2) set.add(noParen);
      // 괄호 안은 라틴·숫자가 있는 고유명일 때만 가림 (예: “힐스 (Hill's)”의 Hill's)
      const m = t.match(/\(([^)]+)\)/);
      if (m && /[A-Za-z0-9]/.test(m[1]) && m[1].trim().length >= 2) set.add(m[1].trim());
      for (const base of [t, noParen]) {
        if (base.includes('카드')) {
          const bare = base.replace(/\s*카드/g, '').replace(/\s+/g, ' ').trim();
          if (bare.length >= 2 && bare !== base) set.add(bare);
        }
      }
      // 업종 접미사가 붙은 브랜드명은 줄임형도 가림 (예: “교촌치킨” → “교촌”, “메가커피” → “메가”)
      const SUFFIXES = ['치킨', '커피', '카드', '은행', '호텔', '리조트', '펜션', '병원', '약국', '마트', '캠핑장', '야영장', '필라테스', '미용실', '헤어', '학원', '베이커리', '프랜차이즈'];
      for (const suf of SUFFIXES) {
        if (t.length > suf.length + 1 && t.endsWith(suf)) {
          const stem = t.slice(0, -suf.length).trim();
          if (stem.length >= 2 && !GENERIC_HEADS.has(stem)) set.add(stem);
        }
      }
      // 한글 접두 브랜드명 + 라틴 제품명 (예: “KB국민 WE:SH All 카드”의 “KB국민”)
      const parts = noParen.split(/\s+/);
      if (parts.length >= 2 && /[A-Za-z]/.test(noParen)) {
        const head = parts[0];
        if (head.length >= 2 && /[가-힣]/.test(head) && !GENERIC_HEADS.has(head)) set.add(head);
      }
    };
    (cat.rankings || []).forEach((r) => add(r.name));
    ((cat.witness && cat.witness.responses) || []).forEach((r) => (r.entities || []).forEach((e) => add(e.name)));
    return Array.from(set).sort((a, b) => b.length - a.length); // 긴 이름 우선
  }

  function maskExcerpt(text, maskList) {
    if (!maskList.length) return esc(text);
    const labels = new Map();
    const labelOf = (key) => { if (!labels.has(key)) labels.set(key, '브랜드' + String.fromCharCode(65 + labels.size)); return labels.get(key); };
    const re = new RegExp(maskList.map(escapeReg).join('|'), 'gi');
    const out = String(text || '').replace(re, (m) => labelOf(m.toLowerCase()));
    return esc(out).replace(/브랜드[A-Z]/g, '<mark>$&</mark>');
  }

  function blindItems(cat) {
    const w = cat && cat.witness;
    if (!w || !Array.isArray(w.responses)) return [];
    const byModel = {};
    w.responses.forEach((r) => { if (r && r.model_id) byModel[r.model_id] = r; });
    const items = [];
    SURF.forEach((s) => {
      const r = byModel[s.model_id];
      if (!r || r.status !== 'ok' || !r.excerpt) return;
      const doms = Array.from(new Set((r.citations || []).map((c) => c && c.domain).filter(Boolean)));
      const ents = (r.entities || []).slice().sort((a, b) => (a.rank || 99) - (b.rank || 99)).slice(0, 3).map((e) => e.name);
      items.push({ surface: s, modelId: s.model_id, excerpt: r.excerpt, domains: doms, entities: ents });
    });
    return items;
  }

  function ensureBlindOrder(cat) {
    const w = cat && cat.witness;
    const ids = blindItems(cat).map((x) => x.modelId);
    if (state.blindCat !== cat.key || !state.blindOrder || state.blindOrder.length !== ids.length) {
      state.blindCat = cat.key;
      state.blindSeed = 0;
      state.blindPick = null;
      const rnd = mulberry32(hashStr(cat.key + '|' + ((w && w.question && w.question.slug) || '')));
      state.blindOrder = shuffleWith(ids, rnd);
    }
    return state.blindOrder;
  }

  /* ------------------------------ 공통 렌더 ------------------------------ */
  function applyWeek() {
    $$('.js-week').forEach((el) => { el.textContent = DATA.week_start; });
    const ft = $('#footerWeek'); if (ft) ft.textContent = `측정 주: ${DATA.week_start}`;
  }

  function renderHero() {
    const ids = new Set();
    CATS.forEach((c) => c.rankings.forEach((r) => ids.add(r.id)));
    $('#heroStats').innerHTML =
      `<span class="stat-pill"><b>${CATS.length}</b>개 카테고리</span>` +
      `<span class="stat-pill"><b>${ids.size}</b>개 브랜드</span>` +
      `<span class="stat-pill"><b>${auditedCats().length}</b>곳 인용 출처 감사</span>` +
      `<span class="stat-pill">측정 주: <b>${esc(DATA.week_start)}</b></span>` +
      `<span class="stat-pill">방법론 <b>${esc(DATA.methodology_version)}</b></span>` +
      `<span class="stat-pill">출처: <b>GenRank.com</b></span>`;
    $('#footerMeta').textContent = `데이터 생성 ${DATA.generated_at} · GenRank API v2 · 측정 주 ${DATA.week_start} (전주 ${DATA.previous_week || '-'}) · 원본 data/jury_data.json`;
  }

  function renderPickChips(container) {
    const el = $(container); if (!el) return;
    el.innerHTML = auditedCats().map((c) => `<button type="button" class="pchip${c.key === state.cat ? ' is-active' : ''}" data-cat="${esc(c.key)}">${esc(c.short)}</button>`).join('');
  }

  /* ------------------------------ ① 출처 감사 탭 ------------------------------ */
  function aiTagsHtml(domObj) {
    return SURF.filter((s) => domObj.ais.has(s.model_id)).map((s) => `<span class="dd-ai" title="${esc(s.name)}">${esc(s.short)}</span>`).join('');
  }

  function snippetsHtml(cat) {
    const w = cat.witness;
    const byModel = {};
    (w.responses || []).forEach((r) => { if (r && r.model_id) byModel[r.model_id] = r; });
    return SURF.map((s) => {
      const r = byModel[s.model_id];
      const prov = `${esc(s.name)}${s.provider ? ' · ' + esc(s.provider) : ''}`;
      if (!r || r.status !== 'ok' || !r.excerpt) {
        return `<div class="snip-card">
          <div class="snip-head"><b>${esc(s.short)}</b><span class="ai-prov">${prov}</span></div>
          <p class="snip-excerpt snip-none">이 질문에 대한 응답이 없습니다.</p>
        </div>`;
      }
      const seen = new Set();
      const uniq = [];
      (r.citations || []).forEach((c) => {
        if (!c || !c.url || !c.domain) return;
        if (seen.has(c.url)) return;
        seen.add(c.url); uniq.push(c);
      });
      const domSet = new Set(uniq.map((c) => c.domain));
      const list = uniq.length
        ? uniq.map((c) => `<li><a href="${esc(c.url)}" target="_blank" rel="noopener"><span class="sc-dom">${esc(c.domain)}</span><span class="sc-title">${esc(c.title || c.domain)}</span></a></li>`).join('')
        : `<li class="sc-none"><span class="sc-dom">인용 출처 없음</span></li>`;
      return `<div class="snip-card">
        <div class="snip-head"><b>${esc(s.short)}</b><span class="ai-prov">${prov}</span><span class="snip-cnt">인용 ${uniq.length}건 · 도메인 ${domSet.size}개</span></div>
        <p class="snip-excerpt">“${esc(r.excerpt)}”</p>
        <ul class="snip-cits">${list}</ul>
      </div>`;
    }).join('');
  }

  function renderAudit() {
    const cat = CATMAP[state.cat];
    if (!cat) return;
    renderPickChips('#auditPicker');
    const body = $('#auditBody');
    const echo = getEcho(cat);
    if (!echo || echo.empty) {
      body.innerHTML = `<div class="empty-state" id="auditEmpty" role="status">
        <span class="es-mark" aria-hidden="true">0</span>
        <b>‘${esc(cat.short)}’ 주제는 인용 출처 감사 자료가 없습니다. (0건)</b>
        <p>출처 에코 감사는 6개 AI의 실제 원문 응답과 인용 출처가 함께 공개된 <b>인기 주제 10곳</b>(외식 프랜차이즈, 영상 스트리밍, 신용카드, 쇼핑·오픈마켓, 은행, 스터디카페, 카페·베이커리, 고양이 사료·간식, 커피, 호텔·숙박)에서만 계산할 수 있습니다. 위의 주제 칩에서 하나를 고르거나, 아래 버튼을 눌러 감사 가능한 첫 주제로 돌아가세요.</p>
        <div class="es-actions">
          <button type="button" class="btn btn-gold btn-sm" id="btnAuditReset">필터 초기화 — 감사 가능한 주제로</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btnAuditToRank">독립성 순위 보기</button>
        </div>
        <p class="es-src">${catLink(cat, `GenRank ‘${cat.short}’ 카테고리 원본 보기`)}</p>
      </div>`;
      return;
    }
    const maxDom = Math.max(...echo.domains.map((d) => d.count), 1);
    const domRows = echo.domains.map((d, i) => `<div class="dd-row${i === 0 ? ' is-top' : ''}">
      <div class="dd-dom" title="${esc(d.domain)}">${i + 1}. ${esc(d.domain)}<small>${d.ais.size >= 2 ? `AI ${d.ais.size}명이 함께 인용 (교차 인용)` : `AI ${d.ais.size}명만 인용 (단독 출처)`}</small></div>
      <div class="dd-mid"><div class="dd-track"><i style="width:${(d.count / maxDom * 100).toFixed(0)}%"></i></div><div class="dd-ais">${aiTagsHtml(d)}</div></div>
      <div class="dd-val">${d.count}건<small>${pct1(d.count / echo.total)}%</small></div>
    </div>`).join('');

    const aiCards = echo.perAI.map((x) => {
      const s = x.surface;
      const stateCls = x.flag.cls === 'warn' ? ' is-warn' : (x.flag.cls === 'ok' ? ' is-ok' : '');
      return `<div class="ai-card${stateCls}">
        <div class="ai-card-head"><span class="ai-card-name">${esc(s.short)}</span><span class="ai-prov">${esc(s.name)}${s.provider ? ' · ' + esc(s.provider) : ''}</span></div>
        ${x.ok ? `<div class="ai-card-body">인용 <b>${x.count}건</b> · 도메인 <b>${x.uniqueDomains}개</b> · 다른 AI도 인용한 도메인 <b>${x.overlapCount}/${x.uniqueDomains}</b>${x.topDomain ? ` · 최다 <b>${esc(x.topDomain)}</b> ${x.topCount}건` : ''}</div>
          <div class="ai-cits">${x.domains.length ? x.domains.slice(0, 8).map((d) => `<span class="w-cit">${esc(d)}</span>`).join('') : '<span class="w-cit">인용 출처 없음</span>'}</div>
          <div class="ai-flag ${x.flag.cls}">${esc(x.flag.text)}</div>`
        : `<div class="ai-card-body">이 질문에 응답이 없습니다.</div>`}
      </div>`;
    }).join('');

    const singleShare = echo.total ? echo.singleCount / echo.total : 0;
    const qSlug = cat.witness.question.slug;
    body.innerHTML = `
      <div class="audit-verdict ${echo.levelCls}" id="auditVerdict">
        <div class="av-meta">
          <span class="av-cat">${esc(cat.group)} · ${esc(cat.name)}</span>
          ${catLink(cat, `GenRank ‘${cat.short}’ 카테고리 원본 보기`)}
        </div>
        <div class="av-top">
          <div class="av-score">
            <span class="av-k">출처 독립성 지수</span>
            <span class="av-v" id="echoIndependence">${echo.independence}<small>/100</small></span>
            <span class="echo-pill" id="echoLevel">${esc(echo.level)}</span>
          </div>
          <div class="av-body">
            <h3>Q. ${esc(cat.witness.question.text)} ${grA(qUrl(qSlug), 'GenRank 질문 원본', 'gr-inline')}</h3>
            <p id="echoVerdictText">${esc(echo.verdictText)}</p>
            <div class="av-counts"><span>총 인용 <b>${echo.total}건</b></span><span>도메인 <b>${echo.distinctDomains}개</b></span><span>최다 인용 <b>${esc(echo.top.domain)}</b> ${echo.top.count}건 (${pct1(echo.topShare)}%)</span><span>교차 인용 출처 <b>${pct1(echo.sharedShare)}%</b></span></div>
          </div>
        </div>
      </div>

      <div class="vc-actions">
        <button type="button" class="btn btn-gold" id="btnPng">감사 리포트 카드 PNG 저장</button>
        <button type="button" class="btn btn-ghost" id="btnCopy">링크 복사</button>
        <span class="vc-hint">측정 주 ${esc(DATA.week_start)} · 출처 GenRank.com · 재계산 분석(공식 순위 아님)</span>
      </div>

      <div class="audit-stats">
        <div class="as-box is-lead"><div class="as-k">출처 독립성 지수</div><div class="as-v">${echo.independence}<small style="font-size:.72rem">/100</small></div><div class="as-s">100 × (1 − 최다 인용 도메인 점유율). 높을수록 여러 출처로 분산</div></div>
        <div class="as-box"><div class="as-k">최다 인용 도메인</div><div class="as-v is-text" title="${esc(echo.top.domain)}">${esc(echo.top.domain)}</div><div class="as-s">${echo.top.count}건 · 전체의 ${pct1(echo.topShare)}% · AI ${echo.top.ais.size}명이 인용</div></div>
        <div class="as-box"><div class="as-k">교차 인용 출처 비중</div><div class="as-v">${pct1(echo.sharedShare)}<small style="font-size:.72rem">%</small></div><div class="as-s">2명 이상 AI가 함께 인용한 도메인 ${echo.sharedDomains}/${echo.distinctDomains}개 · ${echo.sharedCount}건</div></div>
        <div class="as-box"><div class="as-k">단독 AI 전용 출처</div><div class="as-v">${pct1(singleShare)}<small style="font-size:.72rem">%</small></div><div class="as-s">한 명의 AI만 인용한 출처 ${echo.singleCount}건 — AI마다 다른 고유 근거</div></div>
      </div>

      <div class="audit-panel">
        <h3>도메인 분포 — 어떤 사이트가 몇 번 인용됐나</h3>
        <p class="ap-sub">전체 ${echo.distinctDomains}개 도메인 · 막대는 인용 건수 기준 · 배지 = 그 도메인을 인용한 AI · 원문 인용 링크는 아래 ‘원문 인용 스니펫’에서 확인 · ${grA(GR + '/sources', 'GenRank 전체 출처 순위 보기', 'gr-link')}</p>
        <div class="dom-dist">${domRows}</div>
      </div>

      <div class="audit-panel">
        <h3>AI별 인용 감사</h3>
        <p class="ap-sub">각 AI가 어느 도메인을 몇 건 인용했고, 다른 AI와 겹치는 출처가 몇 개인지 보여 줍니다. ‘단일 도메인 집중’은 한 AI의 답이 한 사이트만 반복 인용한 경우입니다.</p>
        <div class="ai-audit-grid">${aiCards}</div>
      </div>

      <div class="audit-panel" id="snippetPanel">
        <h3>원문 인용 스니펫 — 각 AI가 실제로 인용한 링크와 발췌</h3>
        <p class="ap-sub">GenRank.com이 공개한 6개 AI 원문 응답 발췌(최대 180자)와 그 응답에 붙은 인용 링크입니다. 링크를 눌러 원문을 직접 확인하세요. · ${catLink(cat, '카테고리 원본')} · ${grA(qUrl(qSlug), '질문 원본', 'gr-link')}</p>
        <div class="snip-grid">${snippetsHtml(cat)}</div>
      </div>

      <p class="audit-note">계산 기준 — 화면에 실린 6개 AI 원문 응답(witness.responses)의 인용 링크 ${echo.total}건(응답별 같은 URL 중복 제거)을 도메인 단위로 집계했습니다. 출처 독립성 지수 78 이상 ‘독립 출처 교차검증 우수’, 68~77 ‘일부 쏠림 — 원문 확인 권장’, 67 이하 ‘특정 도메인 쏠림 — 에코 주의’로 분류합니다. 측정 주 ${esc(DATA.week_start)} · 이 분석은 GenRank.com이 공개한 citations를 바탕으로 이 앱이 재계산한 결과이며 GenRank.com의 공식 순위·공식 판정이 아닙니다. · ${grA(qUrl(qSlug), 'GenRank에서 질문 원본 보기', 'gr-link')}</p>`;
  }

  /* ------------------------------ ② 주간 급변 탭 ------------------------------ */
  function wowRowHtml(item) {
    const cat = item.cat, r = item.r;
    const up = r.rankDelta > 0;
    const sigBadges = r.signals.map((s) => `<span class="badge sig-badge ${s.cls}">${esc(s.text)}</span>`).join('');
    const auditBadge = (item.audited && item.echo && !item.echo.empty)
      ? `<span class="badge sig-badge sig-audit">출처 감사 가능 — 독립성 ${item.echo.independence}점 · ${esc(item.echo.level)}</span>`
      : '';
    const aiTxt = r.topSurf && r.mentions > 0 ? `최다 언급 AI ${esc(r.topSurf.short)} ${r.topMentions}/${r.mentions}건(${pct0(r.topShare)}%)` : '';
    const action = item.audited
      ? `<button type="button" class="btn btn-ghost btn-sm" data-audit-cat="${esc(cat.key)}" title="${esc(cat.short)} 출처 감사 보기">출처 감사 보기 →</button>`
      : `<span class="wr-noaudit">원문 응답·인용 출처 비공개 카테고리</span>`;
    const brandName = r.slug ? grA(eUrl(r.slug), r.name, 'wr-name gr-brand') : `<span class="wr-name">${esc(r.name)}</span>`;
    return `<div class="wow-row" data-wow-row>
      <div class="wr-delta ${up ? 'up' : 'down'}">${up ? '▲' + r.rankDelta : '▼' + (-r.rankDelta)}<small>${r.prevRank}→${r.officialRank}위</small></div>
      <div class="wr-main">
        <div class="wr-name-line">${brandName}<span class="badge ${up ? 'badge-spike' : 'badge-drop'}">${up ? '급등' : '급락'}</span>${grA(catUrl(cat.key), cat.short, 'wr-cat gr-cat')}${auditBadge}</div>
        <div class="wr-sig-line">${sigBadges || '<span class="sig-none">의심 신호 없음 — 순위 변동만 관찰</span>'}</div>
        <div class="wr-meta">공식 ${r.officialRank}위 · 4주 언급 <b>${r.totMentions}/${r.totTrials}</b> (${pct1(r.rate)}%) · ${aiTxt}</div>
      </div>
      ${action}
    </div>`;
  }

  function renderWowList() {
    const listEl = $('#wowList'); if (!listEl) return;
    const all = globalAnomalies();
    const q = state.wowQuery.trim().toLowerCase();
    const filtered = all.filter((it) => {
      if (state.wowDir === 'up' && it.r.rankDelta <= 0) return false;
      if (state.wowDir === 'down' && it.r.rankDelta >= 0) return false;
      if (state.wowCat !== 'all' && it.cat.key !== state.wowCat) return false;
      if (state.wowSig === 'audited') { if (!it.audited) return false; }
      else if (state.wowSig !== 'all' && !it.r.signals.some((s) => s.key === state.wowSig)) return false;
      if (q && !(it.r.name.toLowerCase().includes(q) || it.cat.short.toLowerCase().includes(q) || it.cat.name.toLowerCase().includes(q) || it.cat.key.toLowerCase().includes(q))) return false;
      return true;
    });
    const cnt = $('#wowCount'); if (cnt) cnt.textContent = `표시 ${filtered.length} / ${all.length}건`;
    $$('#view-wow [data-wowdir]').forEach((b) => b.classList.toggle('is-active', b.dataset.wowdir === state.wowDir));
    if (!filtered.length) {
      listEl.innerHTML = `<div class="empty-state" id="wowEmpty" role="status">
        <span class="es-mark" aria-hidden="true">0</span>
        <b>조건에 맞는 급변 브랜드가 없습니다. (0건)</b>
        <p>${q ? `검색어 “${esc(state.wowQuery.trim())}”` : '선택한 필터'}와 일치하는 브랜드·카테고리가 이번 주 ±${ANOM}위 이상 급변 목록(${all.length}건)에 없습니다. 필터를 초기화하면 전체 ${all.length}건이 다시 표시됩니다.</p>
        <div class="es-actions"><button type="button" class="btn btn-gold btn-sm" id="btnWowReset">필터 초기화</button></div>
      </div>`;
      return;
    }
    const ups = filtered.filter((it) => it.r.rankDelta > 0).sort((a, b) => b.r.rankDelta - a.r.rankDelta);
    const downs = filtered.filter((it) => it.r.rankDelta < 0).sort((a, b) => a.r.rankDelta - b.r.rankDelta);
    const catSrc = (state.wowCat !== 'all' && CATMAP[state.wowCat])
      ? `<p class="wow-cat-src">선택한 카테고리 — ${catLink(CATMAP[state.wowCat], `GenRank ‘${CATMAP[state.wowCat].short}’ 카테고리 원본 보기`)}</p>` : '';
    let html = catSrc;
    if (ups.length) html += `<div class="wow-panel"><h3>▲ 급등 ${ups.length}건 <small>전주보다 순위가 올라간 브랜드</small></h3><div class="wow-list">${ups.map(wowRowHtml).join('')}</div></div>`;
    if (downs.length) html += `<div class="wow-panel"><h3>▼ 급락 ${downs.length}건 <small>전주보다 순위가 내려간 브랜드</small></h3><div class="wow-list">${downs.map(wowRowHtml).join('')}</div></div>`;
    listEl.innerHTML = html;
  }

  function renderWow() {
    const body = $('#wowBody'); if (!body) return;
    const s = anomalySummary();
    const catKeys = Object.keys(s.catCounts).sort((a, b) => (s.catCounts[b] - s.catCounts[a]) || CATMAP[a].short.localeCompare(CATMAP[b].short, 'ko'));
    const catOpts = `<option value="all">전체 카테고리 (${s.all.length}건)</option>` +
      catKeys.map((k) => `<option value="${esc(k)}">${esc(CATMAP[k].short)} (${s.catCounts[k]}건)</option>`).join('');
    const sigOpts = [
      ['all', `전체 신호 (${s.all.length}건)`],
      ['single', `단일 AI 쏠림 (${s.single}건)`],
      ['big', `±10위 이상 대폭 변동 (${s.big}건)`],
      ['new', `전주 15위 밖 → 진입 (${s.fresh}건)`],
      ['audited', `인용 출처 감사 가능 (${s.audited}건)`],
    ].map(([v, l]) => `<option value="${v}"${state.wowSig === v ? ' selected' : ''}>${l}</option>`).join('');

    body.innerHTML = `
      <div class="audit-stats">
        <div class="as-box is-lead"><div class="as-k">이번 주 ±${ANOM}위 이상 급변</div><div class="as-v">${s.all.length}<small style="font-size:.72rem">건</small></div><div class="as-s">급등 ${s.ups.length}건 · 급락 ${s.downs.length}건 (60개 카테고리 상위 15개 브랜드)</div></div>
        <div class="as-box"><div class="as-k">급변이 나온 카테고리</div><div class="as-v">${s.cats}<small style="font-size:.72rem">/ 60곳</small></div><div class="as-s">나머지 ${Math.max(CATS.length - s.cats, 0)}개 카테고리는 ±${ANOM}위 이상 급변 없음</div></div>
        <div class="as-box"><div class="as-k">최대 급등</div><div class="as-v is-text">${s.topUp ? esc(s.topUp.r.name) : '-'}</div><div class="as-s">${s.topUp ? esc(s.topUp.cat.short) + ' · ' + s.topUp.r.prevRank + '위 → ' + s.topUp.r.officialRank + '위 (▲' + s.topUp.r.rankDelta + ')' : ''}</div></div>
        <div class="as-box"><div class="as-k">최대 급락</div><div class="as-v is-text">${s.topDown ? esc(s.topDown.r.name) : '-'}</div><div class="as-s">${s.topDown ? esc(s.topDown.cat.short) + ' · ' + s.topDown.r.prevRank + '위 → ' + s.topDown.r.officialRank + '위 (▼' + (-s.topDown.r.rankDelta) + ')' : ''}</div></div>
      </div>

      <div class="sig-summary" role="group" aria-label="의심 신호별 보기">
        <button type="button" class="sig-chip${state.wowSig === 'all' ? ' is-active' : ''}" data-wowsig="all">전체 <b>${s.all.length}</b>건</button>
        <button type="button" class="sig-chip sig-single${state.wowSig === 'single' ? ' is-active' : ''}" data-wowsig="single">단일 AI 쏠림 <b>${s.single}</b>건</button>
        <button type="button" class="sig-chip sig-big${state.wowSig === 'big' ? ' is-active' : ''}" data-wowsig="big">±${BIG}위 이상 대폭 변동 <b>${s.big}</b>건</button>
        <button type="button" class="sig-chip sig-new${state.wowSig === 'new' ? ' is-active' : ''}" data-wowsig="new">전주 15위 밖 → 진입 <b>${s.fresh}</b>건</button>
        <button type="button" class="sig-chip sig-audit${state.wowSig === 'audited' ? ' is-active' : ''}" data-wowsig="audited">인용 출처 감사 가능 <b>${s.audited}</b>건</button>
      </div>

      <div class="wow-radar" id="wowRadarGlobal">
        <div class="wow-head">
          <h3>전역 주간 급변 목록 <small>ALL CATEGORIES</small></h3>
          <span>측정 주 ${esc(DATA.week_start)} · 전주 ${esc(DATA.previous_week || '-')} → 이번 주 ${esc(DATA.week_start)} · 공식 순위 기준 · ±${ANOM}위 이상 · ${grA(GR + '/sources', 'GenRank 출처 순위', 'gr-inline')}</span>
        </div>
        <div class="brand-filter-bar wow-filter-bar">
          <label class="sr-only" for="wowQuery">브랜드·카테고리 검색</label>
          <input id="wowQuery" type="search" placeholder="브랜드·카테고리 검색 — 예: 신한, 청소기" value="${esc(state.wowQuery)}" autocomplete="off">
          <label class="sr-only" for="wowCat">카테고리 필터</label>
          <select id="wowCat" class="select">${catOpts}</select>
          <label class="sr-only" for="wowSig">신호 필터</label>
          <select id="wowSig" class="select">${sigOpts}</select>
          <div class="wow-dir-group" role="group" aria-label="유형(급등·급락)">
            <button type="button" class="chip${state.wowDir === 'all' ? ' is-active' : ''}" data-wowdir="all">전체</button>
            <button type="button" class="chip${state.wowDir === 'up' ? ' is-active' : ''}" data-wowdir="up">▲ 급등</button>
            <button type="button" class="chip${state.wowDir === 'down' ? ' is-active' : ''}" data-wowdir="down">▼ 급락</button>
          </div>
          <span class="bf-count" id="wowCount" aria-live="polite"></span>
        </div>
        <p class="wow-notes">의심 신호 기준(휴리스틱) — <b>단일 AI 쏠림</b>: 이 브랜드의 언급 2건 이상 중 한 AI가 ${Math.round(SINGLE_AI_SHARE * 100)}% 이상을 차지(<b>일시적 바이럴·캠페인 개입 의심</b>) · <b>대폭 변동</b>: ±${BIG}위 이상 · <b>표본 밖 진입</b>: 전주 순위 15위 밖에서 이번 주 상위 15위 진입. 공식 순위(previous_rank → rank)와 4주 언급 횟수(mentions/trials)를 바탕으로 한 재계산이며 GenRank.com의 공식 판정이 아닙니다. · 측정 주 ${esc(DATA.week_start)}</p>
      </div>
      <div id="wowList" class="wow-groups"></div>`;

    const catSel = $('#wowCat'); if (catSel) catSel.value = state.wowCat;
    const sigSel = $('#wowSig'); if (sigSel) sigSel.value = state.wowSig;
    renderWowList();
  }

  /* ------------------------------ ③ 블라인드 근거 검증 탭 ------------------------------ */
  function renderBlind() {
    const cat = CATMAP[state.cat];
    if (!cat) return;
    renderPickChips('#blindPicker');
    const body = $('#blindBody');
    const w = cat && cat.witness;
    const items = blindItems(cat);
    if (!w || !items.length) {
      body.innerHTML = `<div class="empty-state" id="blindEmpty" role="status">
        <span class="es-mark" aria-hidden="true">0</span>
        <b>‘${esc(cat.short)}’ 주제는 블라인드 근거 검증 자료가 없습니다. (0건)</b>
        <p>블라인드 근거 검증은 6개 AI의 실제 원문 응답 발췌가 공개된 <b>인기 주제 10곳</b>에서만 할 수 있습니다. 위의 주제 칩에서 하나를 고르세요.</p>
        <div class="es-actions">
          <button type="button" class="btn btn-gold btn-sm" id="btnBlindReset">필터 초기화 — 감사 가능한 주제로</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btnBlindToRank">독립성 순위 보기</button>
        </div>
      </div>`;
      return;
    }
    const order = ensureBlindOrder(cat);
    const byId = {}; items.forEach((x) => { byId[x.modelId] = x; });
    const maskList = blurMaskList(cat);
    const pick = state.blindPick;
    const picked = pick ? byId[pick] : null;
    const intro = `<div class="blind-intro">
      <div class="bi-q">${esc(w.question.text)}</div>
      <p>답변 순서는 섞었고, 브랜드·서비스 이름은 <mark>브랜드A·B…</mark>로 가렸습니다. AI 이름도 숨겼습니다. 근거 문장과 <b>인용 도메인</b>만 읽고 <b>가장 타당한 근거 하나</b>를 고르세요. ${pick ? '고르셨습니다 — 아래에서 정체와 추천 브랜드가 공개됩니다.' : '고르면 정체와 추천 브랜드가 공개됩니다.'}</p>
      <div class="bi-status" id="blindStatus">${pick && picked ? '공개 완료 — 내가 고른 답변: ' + esc(picked.surface.name) + (picked.surface.provider ? ' (' + esc(picked.surface.provider) + ')' : '') : '아직 고르지 않았습니다 — 6개 중 1개를 선택하세요.'}</div>
      <p class="bi-src">${catLink(cat, `GenRank ‘${cat.short}’ 카테고리 원본 보기`)} · ${grA(qUrl(w.question.slug), '질문 원본', 'gr-link')}</p>
    </div>`;

    let resultHtml = '';
    if (pick && picked) {
      const s = picked.surface;
      const counts = items.map((x) => x.domains.length);
      const avg = counts.reduce((a, b) => a + b, 0) / counts.length;
      const diffTxt = picked.domains.length > avg + 1e-9
        ? '많습니다 — 출처 다양성이 평균보다 높은 답변을 골랐습니다.'
        : (picked.domains.length < avg - 1e-9
          ? '적습니다 — 출처 다양성이 평균보다 낮은 답변을 골랐습니다. 이름을 가린 상태에서도 가장 여러 출처를 갖춘 답을 골랐는지 돌아보세요.'
          : '같습니다 — 출처 다양성은 6개 답변의 평균 수준입니다.');
      const entHtml = picked.entities.length ? picked.entities.map((n) => brandAnchor(cat, n)).join(' · ') : '-';
      resultHtml = `<div class="blind-result" id="blindResult" role="status">
        <h3>고른 답변: ${esc(s.name)}${s.provider ? ' (' + esc(s.provider) + ')' : ''} — 추천 브랜드 ${entHtml}</h3>
        <p>이 답변의 <b>인용 도메인 ${picked.domains.length}개</b>는 6개 답변 평균 ${avg.toFixed(1)}개보다 ${esc(diffTxt)}</p>
        <p>정체 공개 — 6개 답변 중 <b>${esc(s.name)}</b>의 답이었습니다. 이 답변이 추천한 브랜드: <b>${entHtml}</b></p>
        <div class="br-actions">
          <button type="button" class="btn btn-gold btn-sm" id="btnBlindAgain">다시 하기 (순서 새로 섞기)</button>
          <button type="button" class="btn btn-ghost btn-sm" data-goto-audit>이 주제 출처 감사 보기</button>
        </div>
      </div>`;
    }

    const cards = order.map((id, i) => {
      const it = byId[id]; if (!it) return '';
      const s = it.surface;
      const domChips = it.domains.length ? it.domains.slice(0, 8).map((d) => `<span class="bc-dom">${esc(d)}</span>`).join('') : '<span class="bc-dom">인용 출처 없음</span>';
      if (!pick) {
        return `<button type="button" class="blind-card" data-pick="${esc(id)}" aria-label="답변 ${i + 1} 고르기">
          <div class="bc-top"><span class="bc-label">답변 ${i + 1}</span><span class="bc-cits">인용 도메인 ${it.domains.length}개</span></div>
          <p class="bc-excerpt">${maskExcerpt(it.excerpt, maskList)}</p>
          <div class="bc-doms">${domChips}</div>
          <div class="bc-cta">이 답변 고르기</div>
        </button>`;
      }
      const isPick = id === pick;
      const entHtml2 = it.entities.length ? it.entities.map((n) => brandAnchor(cat, n)).join(' · ') : '-';
      return `<article class="blind-card is-revealed${isPick ? ' is-picked' : ''}">
        <div class="bc-top"><span class="bc-label">답변 ${i + 1}${isPick ? ' · 내 선택' : ''}</span><span class="bc-ai">${esc(s.name)}${s.provider ? ' · ' + esc(s.provider) : ''}</span></div>
        <p class="bc-excerpt">${esc(it.excerpt)}</p>
        <div class="bc-doms">${domChips}</div>
        <div class="bc-reco"><b>추천 브랜드</b> ${entHtml2} <span class="bc-reco-dom">· 인용 도메인 ${it.domains.length}개</span></div>
        ${isPick ? '<div class="bc-self">내가 고른 답변</div>' : ''}
      </article>`;
    }).join('');

    body.innerHTML = `${intro}${resultHtml}<div class="blind-grid" id="blindGrid">${cards}</div>
      <p class="audit-note">발췌는 GenRank.com이 공개한 6개 AI 원문 응답(최대 180자)이며, 브랜드명은 이 카테고리 상위 15개 브랜드와 응답별 추천 엔티티 이름을 기준으로 가렸습니다. 순서는 주제별로 고정된 난수 시드로 섞었습니다. 측정 주 ${esc(DATA.week_start)} · ${catLink(cat, '카테고리 원본')} · ${grA(qUrl(w.question.slug), 'GenRank에서 질문 원본 보기', 'gr-link')}</p>`;
  }

  /* ------------------------------ ④ 출처 독립성 순위 탭 ------------------------------ */
  function rankRowHtml(item, i) {
    const cat = item.cat, echo = item.echo;
    return `<div class="rank-row">
      <span class="rk-no">${i + 1}</span>
      <span class="rk-main">
        ${grA(catUrl(cat.key), cat.short, 'rk-name gr-cat')}
        <span class="rk-sub">${esc(cat.name)} · 인용 ${echo.total}건 · 도메인 ${echo.distinctDomains}개 · 최다 <b>${esc(echo.top.domain)}</b> ${pct1(echo.topShare)}% · 교차 인용 ${pct1(echo.sharedShare)}% · <a class="gr-local" href="c/${esc(cat.key)}/">정적 감사 페이지</a></span>
      </span>
      <span class="rk-score">${echo.independence}<small>/100</small></span>
      <span class="rk-pill ${echo.levelCls}"><span class="echo-pill">${esc(echo.level)}</span></span>
      <button type="button" class="btn btn-ghost btn-sm" data-audit-cat="${esc(cat.key)}">감사 보기 →</button>
    </div>`;
  }

  function renderRank() {
    const body = $('#rankBody'); if (!body) return;
    const items = auditedCats().map((cat) => ({ cat, echo: getEcho(cat) })).filter((x) => x.echo && !x.echo.empty);
    items.sort((a, b) => (b.echo.independence - a.echo.independence) || (b.echo.distinctDomains - a.echo.distinctDomains) || (b.echo.total - a.echo.total));
    const avg = items.length ? sum(items.map((x) => x.echo.independence)) / items.length : 0;
    const best = items[0], worst = items[items.length - 1];
    const s = anomalySummary();
    const catKeys = Object.keys(s.catCounts).sort((a, b) => (s.catCounts[b] - s.catCounts[a]) || CATMAP[a].short.localeCompare(CATMAP[b].short, 'ko')).slice(0, 6);
    const catChips = catKeys.map((k) => `<button type="button" class="pchip" data-rank-cat="${esc(k)}">${esc(CATMAP[k].short)} <b>${s.catCounts[k]}건</b></button>`).join('');

    body.innerHTML = `
      <div class="audit-stats">
        <div class="as-box is-lead"><div class="as-k">감사 가능 주제</div><div class="as-v">${items.length}<small style="font-size:.72rem"> / 10곳</small></div><div class="as-s">원문 응답·인용 출처가 공개된 인기 주제</div></div>
        <div class="as-box"><div class="as-k">평균 출처 독립성 지수</div><div class="as-v">${avg.toFixed(1)}<small style="font-size:.72rem">/100</small></div><div class="as-s">${items.length}곳 단순 평균</div></div>
        <div class="as-box"><div class="as-k">가장 독립적인 주제</div><div class="as-v is-text">${best ? esc(best.cat.short) + ' · ' + best.echo.independence + '점' : '-'}</div><div class="as-s">${best ? esc(best.echo.level) : ''}</div></div>
        <div class="as-box"><div class="as-k">가장 쏠린 주제</div><div class="as-v is-text">${worst ? esc(worst.cat.short) + ' · ' + worst.echo.independence + '점' : '-'}</div><div class="as-s">${worst ? esc(worst.echo.level) + ' · 최다 ' + esc(worst.echo.top.domain) : ''}</div></div>
      </div>

      <div class="audit-panel">
        <h3>출처 독립성 지수 순위 — 인기 주제 ${items.length}곳</h3>
        <p class="ap-sub">출처 독립성 지수 = 100 × (1 − 최다 인용 도메인 점유율) · 높을수록 여러 출처로 분산된 독립 교차검증 · 측정 주 ${esc(DATA.week_start)} · 출처 GenRank.com · ${grA(GR + '/sources', 'GenRank 전체 출처 순위', 'gr-link')}</p>
        <div class="rank-list">${items.map(rankRowHtml).join('')}</div>
      </div>

      <div class="audit-panel" id="anomalySummary">
        <h3>주간 급변 이상치 요약 — ${s.all.length}건</h3>
        <p class="ap-sub">${esc(DATA.previous_week)} → ${esc(DATA.week_start)} · ±${ANOM}위 이상 · 60개 카테고리 상위 15개 브랜드 · 일시적 바이럴·캠페인 개입 의심 신호 · 측정 주 ${esc(DATA.week_start)}</p>
        <div class="anom-sum-grid">
          <div class="as-box"><div class="as-k">▲ 급등</div><div class="as-v">${s.ups.length}<small style="font-size:.72rem">건</small></div><div class="as-s">전주보다 순위가 올라간 브랜드</div></div>
          <div class="as-box"><div class="as-k">▼ 급락</div><div class="as-v">${s.downs.length}<small style="font-size:.72rem">건</small></div><div class="as-s">전주보다 순위가 내려간 브랜드</div></div>
          <div class="as-box"><div class="as-k">단일 AI 쏠림</div><div class="as-v">${s.single}<small style="font-size:.72rem">건</small></div><div class="as-s">한 AI가 언급의 ${Math.round(SINGLE_AI_SHARE * 100)}% 이상(2건 이상)</div></div>
          <div class="as-box"><div class="as-k">±${BIG}위 이상 대폭 변동</div><div class="as-v">${s.big}<small style="font-size:.72rem">건</small></div><div class="as-s">한 주 만에 10계단 이상 급등·급락</div></div>
          <div class="as-box"><div class="as-k">전주 15위 밖 → 진입</div><div class="as-v">${s.fresh}<small style="font-size:.72rem">건</small></div><div class="as-s">비교 표본(15위) 밖에서 이번 주 상위 15위로</div></div>
          <div class="as-box"><div class="as-k">인용 출처 감사 가능</div><div class="as-v">${s.audited}<small style="font-size:.72rem">건</small></div><div class="as-s">원문 응답·인용 출처가 공개된 카테고리</div></div>
        </div>
        <div class="anom-cat-top"><b>급변이 가장 많은 카테고리</b> ${catChips}</div>
        <div class="vc-actions">
          <button type="button" class="btn btn-gold" id="btnRankToWow">주간 급변 전체 보기 →</button>
        </div>
      </div>`;
  }

  /* ------------------------------ 렌더 오케스트레이션 ------------------------------ */
  function render() {
    $$('.view').forEach((v) => v.classList.add('is-hidden'));
    const view = $('#view-' + state.tab);
    if (view) view.classList.remove('is-hidden');
    $$('.tabs .tab').forEach((t) => {
      const on = t.dataset.tab === state.tab;
      t.classList.toggle('is-active', on);
      t.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    syncUrl();
    if (state.tab === 'audit') { renderAudit(); return; }
    if (state.tab === 'wow') { renderWow(); return; }
    if (state.tab === 'blind') { renderBlind(); return; }
    if (state.tab === 'rank') { renderRank(); return; }
  }

  /* ------------------------------ PNG 감사 리포트 (Canvas API) ------------------------------ */
  const CARD_W = 1080, CARD_H = 1350;
  const C = {
    cream: '#f6eedb', paper: '#fffaf0', ink: '#14213d', ink2: '#2d3a5c', ink3: '#6a7590',
    gold: '#b98f2e', gold2: '#e2c26d', goldSoft: '#f3e6c2', line: '#cdbd99',
    red: '#9d3026', ok: '#1f6f43', white: '#ffffff',
  };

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

  function fitFont(ctx, text, maxWidth, weight, size, serif, minSize) {
    let s = size;
    while (s > (minSize || 14)) {
      ctx.font = `${weight} ${s}px ${serif ? SERIF : SANS}`;
      if (ctx.measureText(text).width <= maxWidth) break;
      s -= 2;
    }
    return s;
  }

  function wrapLines(ctx, text, maxWidth, maxLines) {
    const chars = Array.from(String(text));
    const lines = [];
    let cur = '';
    for (let i = 0; i < chars.length; i++) {
      const ch = chars[i];
      if (ch === '\n') { if (cur) { lines.push(cur); cur = ''; } if (lines.length >= maxLines) break; continue; }
      const test = cur + ch;
      if (ctx.measureText(test).width > maxWidth && cur) {
        lines.push(cur); cur = ch;
        if (lines.length >= maxLines) { cur = ''; break; }
      } else cur = test;
    }
    if (cur && lines.length < maxLines) lines.push(cur);
    if (lines.length === maxLines) {
      const consumed = lines.join('').length;
      if (consumed < chars.length) lines[maxLines - 1] = lines[maxLines - 1].slice(0, -1) + '…';
    }
    return lines;
  }

  function drawBase(ctx, cat) {
    ctx.fillStyle = C.cream;
    ctx.fillRect(0, 0, CARD_W, CARD_H);
    ctx.save();
    ctx.globalAlpha = 0.05;
    ctx.strokeStyle = C.ink;
    ctx.lineWidth = 2;
    for (let i = -CARD_H; i < CARD_W; i += 28) {
      ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i + CARD_H, CARD_H); ctx.stroke();
    }
    ctx.restore();
    ctx.strokeStyle = C.ink; ctx.lineWidth = 8; ctx.strokeRect(26, 26, CARD_W - 52, CARD_H - 52);
    ctx.strokeStyle = C.gold; ctx.lineWidth = 2; ctx.strokeRect(44, 44, CARD_W - 88, CARD_H - 88);

    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = C.ink3;
    ctx.font = `700 20px ${SANS}`;
    ctx.textAlign = 'left';
    ctx.fillText(`측정 주: ${DATA.week_start} · 인용 출처 에코 감사`, 78, 92);
    ctx.textAlign = 'right';
    ctx.fillText(`GenRank 주간 · 방법론 ${DATA.methodology_version}`, CARD_W - 78, 92);
    ctx.textAlign = 'left';

    ctx.save();
    ctx.beginPath(); ctx.arc(CARD_W / 2, 156, 44, 0, Math.PI * 2);
    ctx.fillStyle = C.ink; ctx.fill();
    ctx.lineWidth = 4; ctx.strokeStyle = C.gold2; ctx.stroke();
    ctx.fillStyle = C.gold2; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.font = `900 26px ${SERIF}`;
    ctx.fillText('출처', CARD_W / 2, 158);
    ctx.restore();

    ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = C.ink;
    ctx.font = `900 58px ${SERIF}`;
    ctx.fillText('출처 에코 감사 리포트', CARD_W / 2, 256);
    ctx.font = `700 17px ${SANS}`;
    ctx.fillStyle = C.gold;
    ctx.fillText('S O U R C E   E C H O   A U D I T   R E P O R T', CARD_W / 2, 288);

    const pillText = cat.name || cat.short;
    ctx.font = `800 26px ${SANS}`;
    let tw = Math.min(ctx.measureText(pillText).width + 52, 900);
    rr(ctx, (CARD_W - tw) / 2, 312, tw, 50, 25);
    ctx.fillStyle = C.goldSoft; ctx.fill();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 2; ctx.stroke();
    ctx.fillStyle = C.ink; ctx.textBaseline = 'middle';
    ctx.font = `800 ${fitFont(ctx, pillText, tw - 36, 800, 26, false, 16)}px ${SANS}`;
    ctx.fillText(pillText, CARD_W / 2, 337);

    ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = C.ink;
    const foot1 = `출처: GenRank.com  ·  측정 주: ${DATA.week_start}  ·  genrank.com/ko-kr/q/${(cat.witness && cat.witness.question && cat.witness.question.slug) || ''}`;
    const fs1 = fitFont(ctx, foot1, CARD_W - 160, 900, 22, false, 12);
    ctx.font = `900 ${fs1}px ${SANS}`;
    ctx.fillText(foot1, CARD_W / 2, 1268);
    ctx.fillStyle = C.ink3;
    const foot2 = `GenRank.com 주간 데이터(${DATA.week_start})를 바탕으로 한 재계산 분석 · GenRank.com 공식 순위 아님`;
    const fs2 = fitFont(ctx, foot2, CARD_W - 160, 500, 17, false, 11);
    ctx.font = `500 ${fs2}px ${SANS}`;
    ctx.fillText(foot2, CARD_W / 2, 1296);
    ctx.textAlign = 'left';
  }

  function drawAuditCard() {
    const cat = CATMAP[state.cat];
    const echo = cat ? getEcho(cat) : null;
    if (!echo || echo.empty) return null;
    const canvas = document.createElement('canvas');
    canvas.width = CARD_W; canvas.height = CARD_H;
    const ctx = canvas.getContext('2d');
    drawBase(ctx, cat);

    const levelColor = echo.levelCls === 'echo-bad' ? C.red : (echo.levelCls === 'echo-good' ? C.ok : C.gold);
    // 점수 블록
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = C.ink3; ctx.font = `800 21px ${SANS}`;
    ctx.fillText('출처 독립성 지수', 86, 412);
    ctx.fillStyle = levelColor; ctx.font = `900 150px ${SERIF}`;
    const numTxt = String(echo.independence);
    ctx.fillText(numTxt, 82, 548);
    const numW = ctx.measureText(numTxt).width;
    ctx.fillStyle = C.ink3; ctx.font = `700 28px ${SANS}`;
    ctx.fillText('/100', 82 + numW + 10, 548);
    ctx.fillStyle = levelColor; ctx.font = `900 25px ${SANS}`;
    ctx.fillText(echo.level, 86, 592);

    // 오른쪽 설명
    const qx = 440, qw = 560;
    ctx.fillStyle = C.ink; ctx.font = `700 26px ${SERIF}`;
    const qLines = wrapLines(ctx, 'Q. ' + cat.witness.question.text, qw, 2);
    qLines.forEach((ln, i) => ctx.fillText(ln, qx, 430 + i * 33));
    let vy = 430 + qLines.length * 33 + 12;
    ctx.fillStyle = C.ink2; ctx.font = `500 18px ${SANS}`;
    const fact1 = `총 인용 ${echo.total}건 · 도메인 ${echo.distinctDomains}개 · 최다 ${echo.top.domain} ${echo.top.count}건(${pct1(echo.topShare)}%)`;
    const fact2 = `두 명 이상 AI가 함께 인용한 출처 ${pct1(echo.sharedShare)}% · 단독 AI 전용 ${pct1(echo.total ? echo.singleCount / echo.total : 0)}%`;
    const sumLine = echo.levelCls === 'echo-good'
      ? `가장 많이 인용된 ${echo.top.domain}도 ${pct1(echo.topShare)}%에 그쳐 여러 출처로 분산된 독립 교차검증입니다.`
      : (echo.levelCls === 'echo-mid'
        ? `${echo.top.domain}에 ${pct1(echo.topShare)}%가 모여 일부 쏠림이 있어 원문 확인을 권장합니다.`
        : `${echo.top.domain} 한 곳에 ${pct1(echo.topShare)}%가 쏠려 있어 에코 주의 단계입니다. 원문과 다른 출처를 직접 확인하세요.`);
    [fact1, fact2, sumLine].forEach((tx) => {
      const lines = wrapLines(ctx, tx, qw, 2);
      lines.forEach((ln) => { ctx.fillText(ln, qx, vy); vy += 25; });
      vy += 4;
    });

    // 스탯 3박스
    const bx = 86, by = 614, gap = 12, bw = (CARD_W - 172 - gap * 2) / 3, bh = 92;
    const boxes = [
      { k: '총 인용 건수', v: `${echo.total}건`, s: '6개 AI 응답 인용 링크(중복 제거)' },
      { k: '인용 도메인', v: `${echo.distinctDomains}개`, s: `교차 인용 ${echo.sharedDomains}개 도메인` },
      { k: '최다 인용 도메인', v: echo.top.domain, s: `${echo.top.count}건 · ${pct1(echo.topShare)}% · AI ${echo.top.ais.size}명` },
    ];
    boxes.forEach((b, i) => {
      const x = bx + i * (bw + gap);
      rr(ctx, x, by, bw, bh, 12); ctx.fillStyle = C.paper; ctx.fill(); ctx.strokeStyle = C.line; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = C.ink3; ctx.font = `700 16px ${SANS}`; ctx.fillText(b.k, x + 16, by + 26);
      ctx.fillStyle = C.ink;
      const fs = fitFont(ctx, b.v, bw - 32, 900, 34, true, 15);
      ctx.font = `900 ${fs}px ${SERIF}`; ctx.fillText(b.v, x + 16, by + 64);
      ctx.fillStyle = C.ink3; ctx.font = `500 13px ${SANS}`; ctx.fillText(b.s, x + 16, by + 84);
    });

    // 도메인 분포 Top 5
    let y = 742;
    ctx.fillStyle = C.ink; ctx.font = `900 24px ${SERIF}`;
    ctx.fillText('인용 도메인 분포 Top 5', 86, y);
    y += 18;
    const maxDom = Math.max(...echo.domains.map((d) => d.count), 1);
    echo.domains.slice(0, 5).forEach((d) => {
      ctx.fillStyle = C.ink; ctx.font = `800 19px ${SANS}`;
      const ds = fitFont(ctx, d.domain, 250, 800, 19, false, 12);
      ctx.font = `800 ${ds}px ${SANS}`;
      ctx.fillText(d.domain, 86, y + 28);
      // 막대
      rr(ctx, 356, y + 13, 420, 16, 8); ctx.fillStyle = '#e6dcc4'; ctx.fill();
      rr(ctx, 356, y + 13, Math.max(10, 420 * d.count / maxDom), 16, 8); ctx.fillStyle = d === echo.domains[0] ? C.red : C.gold; ctx.fill();
      ctx.textAlign = 'right'; ctx.fillStyle = C.ink2; ctx.font = `700 17px ${SANS}`;
      ctx.fillText(`${d.count}건 · ${pct1(d.count / echo.total)}% · AI ${d.ais.size}명`, CARD_W - 86, y + 28);
      ctx.textAlign = 'left';
      y += 46;
    });

    // AI별 인용 감사 (2열 × 3행)
    let ay = 1022;
    ctx.fillStyle = C.ink; ctx.font = `900 24px ${SERIF}`;
    ctx.fillText('AI별 인용 감사', 86, ay);
    ay += 10;
    echo.perAI.forEach((x, i) => {
      const col = i % 2, row = Math.floor(i / 2);
      const cx = 86 + col * 462, cy = ay + row * 58;
      ctx.fillStyle = C.ink; ctx.font = `900 19px ${SERIF}`;
      ctx.fillText(x.surface.short, cx, cy + 22);
      ctx.textAlign = 'right'; ctx.fillStyle = C.ink3; ctx.font = `700 13px ${SANS}`;
      ctx.fillText(x.ok ? `인용 ${x.count}건 · 도메인 ${x.uniqueDomains}개` : '응답 없음', cx + 446, cy + 22);
      ctx.textAlign = 'left';
      const fcol = x.flag.cls === 'warn' ? C.red : (x.flag.cls === 'ok' ? C.ok : C.ink3);
      ctx.fillStyle = fcol;
      const fs = fitFont(ctx, x.flag.text, 446, 700, 15, false, 11);
      ctx.font = `700 ${fs}px ${SANS}`;
      ctx.fillText(x.flag.text, cx, cy + 43);
    });
    return canvas;
  }

  function sanitizeName(s) { return String(s).replace(/[\\/:*?"<>|\u0000-\u001f]+/g, '').replace(/\s+/g, ' ').trim().slice(0, 60); }

  function cardFilename() {
    const cat = CATMAP[state.cat];
    const echo = cat ? getEcho(cat) : null;
    const score = echo && !echo.empty ? `_${echo.independence}점` : '';
    return `출처에코감사_${sanitizeName(cat ? cat.short : '주제')}${score}.png`;
  }

  function saveCard() {
    const canvas = drawAuditCard();
    if (!canvas) { toast('이 주제는 인용 출처 감사 자료가 없어 카드를 만들 수 없습니다.'); return; }
    const name = cardFilename();
    canvas.toBlob((blob) => {
      if (!blob) { toast('이미지 생성에 실패했습니다.'); return; }
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = name; a.style.display = 'none';
      document.body.appendChild(a); a.click(); a.remove();
      showCardModal(url, name);
      toast('감사 리포트 PNG를 만들었습니다 — ' + name);
    }, 'image/png');
  }

  function showCardModal(url, name) {
    closeCardModal();
    const modal = document.createElement('div');
    modal.className = 'modal'; modal.id = 'cardModal'; modal.setAttribute('role', 'dialog'); modal.setAttribute('aria-modal', 'true'); modal.setAttribute('aria-label', '출처 에코 감사 리포트 PNG 미리보기');
    modal.innerHTML = `<div class="modal-inner">
      <h3>출처 에코 감사 리포트 PNG</h3>
      <img src="${url}" alt="출처 에코 감사 리포트 카드 미리보기 (${esc(name)})">
      <div class="modal-actions">
        <a class="btn btn-gold" id="modalDownload" href="${url}" download="${esc(name)}">PNG 다시 저장</a>
        <button type="button" class="btn btn-ghost" id="modalClose">닫기</button>
      </div>
    </div>`;
    modal.addEventListener('click', (e) => { if (e.target === modal) closeCardModal(); });
    document.body.appendChild(modal);
    $('#modalClose', modal).addEventListener('click', closeCardModal);
  }
  function closeCardModal() {
    const m = $('#cardModal');
    if (m) {
      const img = m.querySelector('img');
      if (img && img.src.startsWith('blob:')) URL.revokeObjectURL(img.src);
      m.remove();
    }
  }

  /* ------------------------------ URL · 토스트 ------------------------------ */
  function syncUrl() {
    const p = new URLSearchParams();
    if (state.tab !== 'audit') p.set('tab', state.tab);
    p.set('cat', state.cat);
    const q = p.toString();
    try { history.replaceState(null, '', q ? ('?' + q) : location.pathname); } catch (e) { /* ignore */ }
  }

  function parseUrl() {
    const p = new URLSearchParams(location.search);
    const tab = p.get('tab');
    if (tab === 'audit' || tab === 'wow' || tab === 'blind' || tab === 'rank') state.tab = tab;
    const cat = p.get('cat');
    if (cat && CATMAP[cat]) state.cat = cat;
  }

  let toastTimer = null;
  function toast(msg) {
    const el = $('#toast');
    el.textContent = msg;
    el.classList.add('is-on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('is-on'), 2600);
  }

  async function copyLink() {
    syncUrl();
    const url = location.href;
    let ok = false;
    try { await navigator.clipboard.writeText(url); ok = true; } catch (e) { ok = false; }
    if (!ok) {
      const ta = document.createElement('textarea');
      ta.value = url; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { ok = document.execCommand('copy'); } catch (e2) { ok = false; }
      ta.remove();
    }
    toast(ok ? '링크가 복사되었습니다 — ' + url : '링크를 복사하지 못했습니다. 주소창의 주소를 복사해 주세요.');
  }

  /* ------------------------------ 이벤트 ------------------------------ */
  function selectCategory(key) {
    if (!CATMAP[key]) return;
    state.cat = key;
    render();
  }

  function goTab(tab) {
    state.tab = tab;
    render();
    window.scrollTo({ top: 0, behavior: 'auto' });
  }

  function bindEvents() {
    // 상단 탭
    $$('.tabs .tab').forEach((t) => t.addEventListener('click', () => goTab(t.dataset.tab)));

    // 출처 감사 탭
    $('#view-audit').addEventListener('click', (e) => {
      if (e.target.closest('#btnPng')) { saveCard(); return; }
      if (e.target.closest('#btnCopy')) { copyLink(); return; }
      if (e.target.closest('#btnAuditToRank')) { goTab('rank'); return; }
      if (e.target.closest('#btnAuditReset')) {
        const first = auditedCats()[0];
        if (first) { state.cat = first.key; render(); }
        return;
      }
      const chip = e.target.closest('button[data-cat]');
      if (chip) { selectCategory(chip.dataset.cat); return; }
    });

    // 주간 급변 탭
    $('#view-wow').addEventListener('click', (e) => {
      const auditBtn = e.target.closest('[data-audit-cat]');
      if (auditBtn) { state.cat = auditBtn.dataset.auditCat; goTab('audit'); return; }
      if (e.target.closest('#btnWowReset')) {
        state.wowQuery = ''; state.wowDir = 'all'; state.wowSig = 'all'; state.wowCat = 'all';
        renderWow();
        return;
      }
      const dirBtn = e.target.closest('[data-wowdir]');
      if (dirBtn) { state.wowDir = dirBtn.dataset.wowdir; renderWowList(); return; }
      const sigBtn = e.target.closest('[data-wowsig]');
      if (sigBtn) { state.wowSig = sigBtn.dataset.wowsig; renderWow(); return; }
    });
    $('#view-wow').addEventListener('input', (e) => {
      if (e.target && e.target.id === 'wowQuery') { state.wowQuery = e.target.value; renderWowList(); }
    });
    $('#view-wow').addEventListener('change', (e) => {
      if (e.target && e.target.id === 'wowCat') { state.wowCat = e.target.value; renderWowList(); }
      if (e.target && e.target.id === 'wowSig') { state.wowSig = e.target.value; renderWow(); }
    });

    // 블라인드 근거 검증 탭
    $('#view-blind').addEventListener('click', (e) => {
      if (e.target.closest('#btnBlindToRank')) { goTab('rank'); return; }
      if (e.target.closest('#btnBlindReset')) {
        const first = auditedCats()[0];
        if (first) { state.cat = first.key; render(); }
        return;
      }
      if (e.target.closest('[data-goto-audit]')) { goTab('audit'); return; }
      const chip = e.target.closest('button[data-cat]');
      if (chip) { selectCategory(chip.dataset.cat); return; }
      if (e.target.closest('#btnBlindAgain')) {
        const cat = CATMAP[state.cat];
        const ids = blindItems(cat).map((x) => x.modelId);
        state.blindSeed = (state.blindSeed || 0) + 1;
        state.blindPick = null;
        state.blindCat = cat.key;
        state.blindOrder = shuffleWith(ids, mulberry32(hashStr(cat.key + '|again|' + state.blindSeed)));
        render();
        return;
      }
      const pickBtn = e.target.closest('[data-pick]');
      if (pickBtn) { state.blindPick = pickBtn.dataset.pick; render(); return; }
    });

    // 출처 독립성 순위 탭
    $('#view-rank').addEventListener('click', (e) => {
      const auditBtn = e.target.closest('[data-audit-cat]');
      if (auditBtn) { state.cat = auditBtn.dataset.auditCat; goTab('audit'); return; }
      if (e.target.closest('#btnRankToWow')) { goTab('wow'); return; }
      const catBtn = e.target.closest('[data-rank-cat]');
      if (catBtn) {
        state.wowCat = catBtn.dataset.rankCat; state.wowDir = 'all'; state.wowSig = 'all'; state.wowQuery = '';
        goTab('wow');
        return;
      }
    });

    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeCardModal(); });
  }

  /* ------------------------------ 시작 · 로딩/느린 응답/오류 처리 ------------------------------ */
  function setLoadingBanner(on) {
    const b = $('#loadBanner'); if (b) b.hidden = !on;
  }

  function clearErrorBanner() {
    const box = $('#errorBanner'); if (box) box.hidden = true;
    document.body.classList.remove('is-load-error');
  }

  // kind: timeout | http | json | shape | network
  function showErrorBanner(kind, err) {
    const box = $('#errorBanner'); if (!box) return;
    const title = $('#errorTitle'), detail = $('#errorDetail');
    const sec = Math.round(FETCH_TIMEOUT_MS / 1000);
    let t = '데이터를 불러오지 못했습니다';
    let d = '';
    if (kind === 'timeout') {
      t = `응답이 너무 늦습니다 — ${sec}초 초과로 요청을 중단했습니다`;
      d = `data/jury_data.json 요청이 ${sec}초 안에 끝나지 않아 AbortController로 중단했습니다. 네트워크가 느리거나 파일에 접근할 수 없는 상태입니다.`;
    } else if (kind === 'http') {
      t = `서버가 오류로 응답했습니다 (${err && err.message ? err.message : 'HTTP 오류'})`;
      d = 'data/jury_data.json 요청이 정상 상태 코드로 응답하지 않았습니다. 배포 주소 또는 로컬 서버 경로를 확인해 주세요.';
    } else if (kind === 'json') {
      t = '데이터 형식이 올바르지 않습니다 (JSON 오류)';
      d = `data/jury_data.json 은 응답했지만 JSON으로 읽지 못했습니다: ${err && err.message ? err.message : '형식 오류'}`;
    } else if (kind === 'shape') {
      t = '데이터에 필요한 항목이 없습니다';
      d = 'jury_data.json 응답에 categories·surfaces 같은 필수 항목이 없거나 비어 있습니다.';
    } else {
      t = '데이터 요청이 실패했습니다 (네트워크 오류)';
      d = `data/jury_data.json 요청이 네트워크에서 실패했습니다: ${err && err.message ? err.message : '요청 실패'}`;
    }
    if (title) title.textContent = t;
    if (detail) detail.textContent = d;
    box.hidden = false;
    document.body.classList.add('is-load-error');
    setLoadingBanner(false);
  }

  let bound = false;
  function bootAfterData() {
    const ss = document.getElementById('staticSummary'); if (ss) ss.hidden = true; // JS 렌더 후 정적 스냅샷 숨김
    SURF = DATA.surfaces;
    CATS = DATA.categories;
    CATS.forEach((c) => { CATMAP[c.key] = c; STATS[c.key] = buildStats(c); });
    if (!CATMAP[state.cat]) state.cat = auditedCats()[0] ? auditedCats()[0].key : CATS[0].key;
    applyWeek();
    renderHero();
    parseUrl();
    if (!CATMAP[state.cat]) state.cat = auditedCats()[0] ? auditedCats()[0].key : CATS[0].key;
    if (!bound) { bindEvents(); bound = true; }
    render();
  }

  async function loadData() {
    if (loadInFlight) return;
    loadInFlight = true;
    clearErrorBanner();
    setLoadingBanner(false);
    if (loadTimer) clearTimeout(loadTimer);
    // 1.2초 넘게 걸리면 "데이터를 불러오는 중입니다..." 배너 표시
    loadTimer = setTimeout(() => setLoadingBanner(true), SLOW_MS);
    loadAbort = new AbortController();
    const abortTimer = setTimeout(() => { try { loadAbort.abort('timeout'); } catch (e) { /* ignore */ } }, FETCH_TIMEOUT_MS);
    try {
      const res = await fetch('data/jury_data.json', { cache: 'no-cache', signal: loadAbort.signal });
      if (!res.ok) { const e = new Error('HTTP ' + res.status); e.kind = 'http'; throw e; }
      let data;
      try { data = await res.json(); } catch (e) { const je = new Error(e && e.message ? e.message : 'JSON 파싱 실패'); je.kind = 'json'; throw je; }
      if (!data || !Array.isArray(data.categories) || !data.categories.length || !Array.isArray(data.surfaces) || !data.surfaces.length) {
        const se = new Error('필수 항목 누락'); se.kind = 'shape'; throw se;
      }
      DATA = data;
      if (loadTimer) { clearTimeout(loadTimer); loadTimer = null; }
      setLoadingBanner(false);
      bootAfterData();
    } catch (err) {
      if (loadTimer) { clearTimeout(loadTimer); loadTimer = null; }
      setLoadingBanner(false);
      let kind = err && err.kind ? err.kind : 'network';
      if (loadAbort && loadAbort.signal && loadAbort.signal.aborted) kind = 'timeout';
      showErrorBanner(kind, err);
    } finally {
      clearTimeout(abortTimer);
      loadInFlight = false;
    }
  }

  function init() {
    const retry = $('#btnRetry');
    if (retry) retry.addEventListener('click', () => { loadData(); });
    loadData();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
