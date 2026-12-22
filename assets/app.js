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
  let LEV_CACHE = null;   // 도메인 레버리지(10개 감사 주제 전역)
  let PAIR_CACHE = null;  // AI 쌍별 평균 인용 일치도(전역)
  let QINDEX = null;      // 빠른 검색 인덱스(주제 60·브랜드 900·도메인)

  /* localStorage — 워치리스트 · 새 측정 주 확인 기록 · 체크리스트 */
  const K_WATCH = 'sea_watch_v1';
  const K_SEEN = 'sea_seen_v1';
  const K_CHECK = 'sea_check_v1';
  const LS = {
    get(k, def) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : def; } catch (e) { return def; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* ignore */ } },
  };

  const state = {
    tab: 'audit',      // audit(기본) | domain | wow | blind | rank
    cat: 'services-restaurant-brands',
    wowQuery: '',      // 주간 급변 검색어
    wowDir: 'all',     // all | up | down
    wowSig: 'all',     // all | single | big | new | audited | risk
    wowCat: 'all',     // 카테고리 key 또는 all
    blindPick: null,   // 블라인드에서 고른 답변의 model_id
    blindOrder: null,  // 섞인 답변 순서(model_id 배열)
    blindCat: null,    // blindOrder가 만들어진 카테고리 key
    blindSeed: 0,      // 다시 하기용 시드
    simDomain: null,   // 에코 진단 ‘도메인 제외 시뮬레이터’에서 고른 도메인
    domain: null,      // 도메인 X-Ray 탭에서 고른 도메인
    watch: [],         // 워치리스트: 카테고리 key 배열
    seen: null,        // 마지막으로 확인한 측정 주 {week, generated}
    checks: {},        // 체크리스트 상태 {catKey: {idx: true}}
    brand: null,       // 빠른 검색에서 고른 브랜드 {cat, row}
  };

  const ANOM = 5;                 // 주간 급변 기준: 전주 대비 공식 순위 ±5위 이상
  const BIG = 10;                 // 대폭 변동 기준: ±10위 이상
  const SINGLE_AI_SHARE = 0.6;    // 단일 AI 쏠림 신호: 한 AI가 언급의 60% 이상(2건 이상)
  const SLOW_MS = 1200;           // 이보다 늦으면 로딩 배너 표시
  const FETCH_TIMEOUT_MS = 8000;  // AbortController 타임아웃
  const RISK_HIGH = 60;           // 교차 위험 지수 ‘높음’ 기준
  const RING_LABEL = { 'GPT-6 Luna': 'GPT-6 Luna', '네이버 브리핑': '네이버 브리핑', 'Claude': 'Claude', 'Gemini': 'Gemini', '구글 AI 요약': '구글 AI요약', '네이버 AI탭': '네이버 AI탭' };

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
      // 교차 위험 지수 = 100 × (0.6 × 단일 AI 집중도 + 0.4 × min(|순위 변동|/15, 1)) — 4주 언급 2건 이상
      const crossRisk = (mentions >= 2 && rankDelta != null)
        ? Math.round(100 * (0.6 * topShare + 0.4 * Math.min(Math.abs(rankDelta) / 15, 1)))
        : null;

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
        cells, counts, mentions, trials, totMentions, totTrials, rate, topSurf, topMentions, topShare, signals, crossRisk,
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
    const perModelEnts = {};
    SURF.forEach((s) => {
      const r = byModel[s.model_id];
      if (!r || r.status !== 'ok') return;
      const seen = new Set();
      perModelInst[s.model_id] = [];
      perModelEnts[s.model_id] = (r.entities || []).map((e) => e && e.name).filter(Boolean);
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
      if (!d) { d = { domain: x.domain, count: 0, ais: new Set(), urls: [], titles: [], perAI: {}, entities: new Set() }; domMap.set(x.domain, d); }
      d.count++; d.ais.add(x.model); d.urls.push(x.url); d.titles.push(x.title);
      d.perAI[x.model] = (d.perAI[x.model] || 0) + 1;
      (perModelEnts[x.model] || []).forEach((n) => d.entities.add(n));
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
        jaccard: { pairs: [], mean: 0, topPair: null },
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

    // AI 간 인용 일치도 (Jaccard) — 각 AI가 인용한 도메인 집합 A, B에 대해 |A∩B| / |A∪B|
    const pairs = [];
    for (let i = 0; i < perAI.length; i++) {
      for (let j = i + 1; j < perAI.length; j++) {
        const A = perAI[i].domains, B = perAI[j].domains;
        if (!A.length || !B.length) continue;
        const setB = new Set(B);
        const common = A.filter((d) => setB.has(d));
        const inter = common.length;
        const union = A.length + B.length - inter;
        const jac = union ? inter / union : 0;
        pairs.push({ a: i, b: j, aName: perAI[i].surface.short, bName: perAI[j].surface.short, jaccard: jac, inter, union, common });
      }
    }
    const jMean = pairs.length ? sum(pairs.map((p) => p.jaccard)) / pairs.length : 0;
    const topPair = pairs.length ? pairs.slice().sort((x, y) => (y.jaccard - x.jaccard) || (x.a - y.a) || (x.b - y.b))[0] : null;
    const jaccard = { pairs, mean: jMean, topPair };

    let verdictText;
    if (levelCls === 'echo-bad') {
      verdictText = `6개 AI가 인용한 ${total}건 중 ${top.count}건(${pct1(topShare)}%)이 ${top.domain} 한 곳에 쏠려 있습니다. 출처 독립성 지수 ${independence}/100 — ‘특정 도메인 쏠림(에코 주의)’ 단계입니다. 같은 사이트의 정보가 여러 AI의 답에 반복 반영됐을 가능성이 있어, 이 추천을 그대로 옮기기 전에 원문과 다른 출처를 직접 확인하세요.`;
    } else if (levelCls === 'echo-mid') {
      verdictText = `${total}건 중 ${top.count}건(${pct1(topShare)}%)이 ${top.domain}에 모여 일부 쏠림이 있습니다. 출처 독립성 지수 ${independence}/100 — 6개 AI가 ${distinctDomains}개 도메인을 근거로 삼았고, 두 명 이상의 AI가 함께 인용한 출처는 ${pct1(sharedShare)}%입니다. 원문 확인을 권장합니다.`;
    } else {
      verdictText = `가장 많이 인용된 ${top.domain}도 ${pct1(topShare)}%(${top.count}/${total}건)에 그쳤습니다. 6개 AI가 서로 다른 ${distinctDomains}개 도메인을 근거로 삼았고, 두 명 이상의 AI가 함께 인용한 출처는 ${pct1(sharedShare)}%입니다. 출처 독립성 지수 ${independence}/100 — 독립 출처 교차검증이 잘 된 편입니다.`;
    }
    return { empty: false, total, distinctDomains, domains, perAI, top, topShare, independence, sharedCount, sharedDomains: shared.length, sharedShare, singleCount, level, levelCls, verdictText, jaccard };
  }

  function levelOf(ind) {
    if (ind >= 78) return { level: '독립 출처 교차검증 우수', cls: 'echo-good' };
    if (ind >= 68) return { level: '일부 쏠림 — 원문 확인 권장', cls: 'echo-mid' };
    return { level: '특정 도메인 쏠림 — 에코 주의', cls: 'echo-bad' };
  }

  // 도메인 하나를 인용에서 제외했을 때의 출처 독립성 지수(재계산, 실제 건수만 사용)
  function exclusionFor(echo, domain) {
    if (!echo || echo.empty) return null;
    const cur = echo.domains.find((d) => d.domain === domain);
    const removed = cur ? cur.count : 0;
    const rem = echo.domains.filter((d) => d.domain !== domain);
    const total2 = sum(rem.map((d) => d.count));
    const top2 = rem[0] || null;
    const without = (total2 && top2) ? Math.round(100 * (1 - top2.count / total2)) : 0;
    return {
      domain, base: echo.independence, without, delta: without - echo.independence, removed, remaining: total2,
      newTop: top2 ? top2.domain : null, newTopCount: top2 ? top2.count : 0, newTopShare: (total2 && top2) ? top2.count / total2 : 0,
    };
  }

  /* ------------------------------ 도메인 레버리지 (10개 감사 주제 전역) ------------------------------ */
  function domainLeverage() {
    if (LEV_CACHE) return LEV_CACHE;
    const aud = auditedCats();
    const map = new Map();
    let totalCitations = 0;
    aud.forEach((cat) => {
      const e = getEcho(cat);
      if (!e || e.empty) return;
      totalCitations += e.total;
      e.domains.forEach((d) => {
        let x = map.get(d.domain);
        if (!x) { x = { domain: d.domain, count: 0, cats: new Set(), ais: new Set(), perCat: {}, entities: new Set() }; map.set(d.domain, x); }
        x.count += d.count;
        x.cats.add(cat.key);
        d.ais.forEach((m) => x.ais.add(m));
        (d.entities || []).forEach((n) => x.entities.add(n));
        x.perCat[cat.key] = { count: d.count, ais: d.ais, perAI: d.perAI };
      });
    });
    const list = Array.from(map.values());
    const maxCount = Math.max(...list.map((x) => x.count), 1);
    const maxBrands = Math.max(...list.map((x) => x.entities.size), 1);
    list.forEach((x) => {
      // 레버리지 점수(0~100) = 35×인용 건수/최대 + 25×질문 수/10 + 20×AI 수/6 + 20×영향 브랜드 수/최대
      x.leverage = Math.round(
        35 * (x.count / maxCount) + 25 * (x.cats.size / Math.max(aud.length, 1)) +
        20 * (x.ais.size / Math.max(SURF.length, 1)) + 20 * (x.entities.size / maxBrands)
      );
    });
    list.sort((a, b) => (b.leverage - a.leverage) || (b.count - a.count) || a.domain.localeCompare(b.domain));
    LEV_CACHE = { list, audCount: aud.length, totalCitations, maxCount, maxBrands, domains: list.length };
    return LEV_CACHE;
  }

  function domainEffect(domain) {
    const rows = [];
    auditedCats().forEach((cat) => {
      const e = getEcho(cat);
      if (!e || e.empty) return;
      if (!e.domains.some((d) => d.domain === domain)) return;
      const ex = exclusionFor(e, domain);
      rows.push({ cat, ex, echo: e });
    });
    rows.sort((a, b) => (b.ex.delta - a.ex.delta) || (b.ex.removed - a.ex.removed) || a.cat.short.localeCompare(b.cat.short, 'ko'));
    const meanDelta = rows.length ? sum(rows.map((r) => r.ex.delta)) / rows.length : 0;
    return { rows, meanDelta, maxUp: rows[0] || null, maxDown: rows[rows.length - 1] || null };
  }

  // AI 쌍별 평균 인용 일치도 (10개 질문 전역)
  function aiPairStats() {
    if (PAIR_CACHE) return PAIR_CACHE;
    const acc = {};
    auditedCats().forEach((cat) => {
      const e = getEcho(cat);
      if (!e || e.empty) return;
      e.jaccard.pairs.forEach((p) => {
        const k = p.a + '-' + p.b;
        if (!acc[k]) acc[k] = { a: p.a, b: p.b, aName: p.aName, bName: p.bName, vals: [] };
        acc[k].vals.push(p.jaccard);
      });
    });
    const pairs = Object.values(acc).map((x) => ({
      a: x.a, b: x.b, aName: x.aName, bName: x.bName, n: x.vals.length,
      mean: sum(x.vals) / x.vals.length, max: Math.max(...x.vals),
    })).sort((x, y) => (y.mean - x.mean) || (y.max - x.max));
    // AI별(다른 AI와의) 평균 일치도
    const perAI = SURF.map((s, i) => {
      const mine = pairs.filter((p) => p.a === i || p.b === i);
      return { surface: s, mean: mine.length ? sum(mine.map((p) => p.mean)) / mine.length : 0, pairs: mine.length };
    }).sort((x, y) => x.mean - y.mean);
    PAIR_CACHE = { pairs, perAI };
    return PAIR_CACHE;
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
      risk: all.filter((x) => x.r.crossRisk != null && x.r.crossRisk >= RISK_HIGH).length,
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

  /* ------------------------------ v6: 클립보드 · 워치리스트 · 신선도 ------------------------------ */
  async function copyText(text, okMsg, failMsg) {
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch (e) { ok = false; }
    if (!ok) {
      const ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { ok = document.execCommand('copy'); } catch (e2) { ok = false; }
      ta.remove();
    }
    toast(ok ? okMsg : (failMsg || '복사하지 못했습니다. 직접 선택해 복사해 주세요.'));
    return ok;
  }

  function watchHas(key) { return state.watch.indexOf(key) !== -1; }
  function saveWatch() { LS.set(K_WATCH, state.watch); }
  function saveSeen() { state.seen = { week: DATA.week_start, generated: DATA.generated_at }; LS.set(K_SEEN, state.seen); }
  function hasNewWeek() {
    return !!(state.watch.length && state.seen && (state.seen.week !== DATA.week_start || state.seen.generated !== DATA.generated_at));
  }

  function toggleWatch(key) {
    if (!CATMAP[key]) return;
    const i = state.watch.indexOf(key);
    if (i === -1) { state.watch.push(key); saveWatch(); saveSeen(); toast(`워치리스트에 저장했습니다 — ${CATMAP[key].short}`); }
    else { state.watch.splice(i, 1); saveWatch(); toast(`워치리스트에서 뺐습니다 — ${CATMAP[key].short}`); }
    renderWatchStrip();
    const wb = $('#btnWatch');
    if (wb && wb.dataset && wb.dataset.watch === key) {
      const on = watchHas(key);
      wb.classList.toggle('is-on', on);
      wb.setAttribute('aria-pressed', on ? 'true' : 'false');
      wb.textContent = on ? '워치리스트 저장됨' : '워치리스트에 추가';
    }
  }

  function renderWatchStrip() {
    const el = $('#watchStrip'); if (!el) return;
    const items = state.watch.map((k) => CATMAP[k]).filter(Boolean);
    let html = '';
    if (hasNewWeek()) {
      html += `<div class="new-week-badge" id="newWeekBadge"><b>새 측정 주 데이터가 도착했습니다</b>` +
        `<span>지난 확인 ${esc(state.seen.week)} → 현재 ${esc(DATA.week_start)} · 워치리스트 ${items.length}곳을 다시 측정했습니다.</span>` +
        `<button type="button" class="btn btn-gold btn-sm" id="btnSeenConfirm">확인 완료</button></div>`;
    }
    if (items.length) {
      html += `<span class="ws-label">내 워치리스트</span>` + items.map((c) => {
        const e = getEcho(c);
        const score = e && !e.empty ? e.independence : '-';
        return `<button type="button" class="watch-chip" data-watch-open="${esc(c.key)}" title="${esc(c.short)} 에코 진단 열기">${esc(c.short)}<b>${score}</b></button>`;
      }).join('');
    } else {
      html += `<span class="ws-empty">관심 주제를 ‘워치리스트에 추가’하면 새 측정 주가 바뀐 점수를 알려 드립니다. (이 브라우저 저장 · 로그인 불필요)</span>`;
    }
    el.innerHTML = html;
    el.classList.toggle('is-empty', !items.length);
  }

  function ymd(d) {
    const y = d.getFullYear(), m = String(d.getMonth() + 1).padStart(2, '0'), dd = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${dd}`;
  }

  function renderFreshness() {
    const el = $('#freshness'); if (!el) return;
    const ws = new Date(DATA.week_start + 'T00:00:00');
    const next = new Date(ws.getTime() + 7 * 86400000);
    const now = new Date();
    const dSince = Math.floor((now - ws) / 86400000);
    const dNext = Math.ceil((next - now) / 86400000);
    const nextStr = ymd(next);
    if (now >= next) {
      el.innerHTML = `<b class="fresh-warn">만료 — 새 측정 주 갱신 대기</b> · 마지막 측정 주 ${esc(DATA.week_start)} · 다음 갱신 ${nextStr} · 자동 갱신 GitHub Actions(매주 일요일 00:30 KST)`;
    } else {
      el.innerHTML = `측정 주 <b>${esc(DATA.week_start)}</b> · 데이터 경과 <b>D+${Math.max(dSince, 0)}</b> · 다음 측정 주 <b>${nextStr}</b> 예정(D-${Math.max(dNext, 0)}) · 자동 갱신 GitHub Actions 매주 일요일 00:30 KST`;
    }
  }

  /* ------------------------------ v6: 빠른 검색 인덱스 (주제·브랜드·도메인) ------------------------------ */
  function buildQuickIndex() {
    if (QINDEX) return QINDEX;
    const cats = CATS.map((c) => ({
      key: c.key, short: c.short, name: c.name, group: c.group, audited: isAudited(c),
      hay: [c.short, c.name, c.key, c.group, c.name_en || ''].join(' ').toLowerCase(),
    }));
    const brands = [];
    CATS.forEach((c) => {
      STATS[c.key].rows.forEach((r) => {
        brands.push({ cat: c, row: r, hay: [r.name, r.slug || '', c.short, c.name].join(' ').toLowerCase() });
      });
    });
    const lev = domainLeverage();
    const domains = lev.list.map((d) => ({ domain: d.domain, data: d, hay: d.domain.toLowerCase() }));
    QINDEX = { cats, brands, domains };
    return QINDEX;
  }

  function quickSearch(query) {
    const idx = buildQuickIndex();
    const t = String(query || '').trim().toLowerCase();
    if (!t) {
      return { cats: idx.cats.filter((c) => c.audited).slice(0, 10), brands: [], domains: [], emptyQuery: true };
    }
    const rank = (hay, text) => {
      const x = text.toLowerCase();
      if (x === t) return 0;
      if (x.startsWith(t)) return 1;
      if (x.includes(t)) return 2;
      if (hay.includes(t)) return 3;
      return -1;
    };
    const cats = idx.cats.map((c) => ({ c, sc: rank(c.hay, c.short + ' ' + c.name) }))
      .filter((x) => x.sc >= 0).sort((a, b) => a.sc - b.sc || (b.c.audited - a.c.audited)).slice(0, 5).map((x) => x.c);
    const brands = idx.brands.map((b) => ({ b, sc: rank(b.hay, b.row.name) }))
      .filter((x) => x.sc >= 0).sort((a, b) => a.sc - b.sc || (b.b.row.totMentions - a.b.row.totMentions)).slice(0, 6).map((x) => x.b);
    const domains = idx.domains.map((d) => ({ d, sc: rank(d.hay, d.domain) }))
      .filter((x) => x.sc >= 0).sort((a, b) => a.sc - b.sc || (b.d.data.count - a.d.data.count)).slice(0, 5).map((x) => x.d);
    return { cats, brands, domains, emptyQuery: false };
  }

  function renderQuickResults() {
    const box = $('#quickResults'), input = $('#quickSearch');
    if (!box || !input) return;
    const res = quickSearch(input.value);
    const total = res.cats.length + res.brands.length + res.domains.length;
    if (!total) {
      box.innerHTML = `<div class="qr-empty">‘${esc(input.value.trim())}’와 일치하는 주제·브랜드·도메인이 없습니다. <b>신용카드·은행·커피</b>처럼 인기 주제 10곳에서 먼저 감사해 보세요.</div>`;
      box.hidden = false; input.setAttribute('aria-expanded', 'true');
      return;
    }
    let html = '';
    if (res.cats.length) {
      html += `<div class="qr-head">${res.emptyQuery ? '인기 주제 10곳 — 인용 출처 감사 가능' : '주제'}</div>` +
        res.cats.map((c) => `<button type="button" class="qr-item" role="option" data-qcat="${esc(c.key)}"><span class="qr-type">주제</span><span class="qr-main"><b>${esc(c.short)}</b><small>${esc(c.name)} · ${esc(c.group)}${c.audited ? ' · 인용 출처 감사 가능' : ' · 순위·주간 급변만 제공'}</small></span><span class="qr-go">→</span></button>`).join('');
    }
    if (res.brands.length) {
      html += '<div class="qr-head">브랜드 — 브랜드 에코 카드</div>' + res.brands.map((b) => {
        const i = QINDEX.brands.indexOf(b);
        const d = b.row.rankDelta;
        const dTxt = (d != null && d !== 0) ? ` (전주 ${b.row.prevRank}위 ${d > 0 ? '▲' + d : '▼' + (-d)})` : '';
        return `<button type="button" class="qr-item" role="option" data-qbrand="${i}"><span class="qr-type is-brand">브랜드</span><span class="qr-main"><b>${esc(b.row.name)}</b><small>${esc(b.cat.short)} · ${b.row.officialRank}위${dTxt} · 4주 언급 ${b.row.totMentions}/${b.row.totTrials}</small></span><span class="qr-go">→</span></button>`;
      }).join('');
    }
    if (res.domains.length) {
      const lev = domainLeverage();
      html += '<div class="qr-head">도메인 — 도메인 X-Ray</div>' + res.domains.map((d) => `<button type="button" class="qr-item" role="option" data-qdomain="${esc(d.domain)}"><span class="qr-type is-domain">도메인</span><span class="qr-main"><b>${esc(d.domain)}</b><small>인용 ${d.data.count}건 · ${d.data.cats.size}/${lev.audCount} 질문 · AI ${d.data.ais.size}곳 · 레버리지 ${d.data.leverage}</small></span><span class="qr-go">→</span></button>`).join('');
    }
    box.innerHTML = html; box.hidden = false; input.setAttribute('aria-expanded', 'true');
  }

  function hideQuickResults() {
    const box = $('#quickResults'), input = $('#quickSearch');
    if (box) box.hidden = true;
    if (input) input.setAttribute('aria-expanded', 'false');
  }

  function pickQuickCategory(key) {
    if (!CATMAP[key]) return;
    hideQuickResults();
    state.cat = key; state.simDomain = null; state.brand = null; hideBrandCard();
    state.tab = 'audit';
    render();
    const el = $('#view-audit');
    if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function pickQuickDomain(domain) {
    hideQuickResults();
    state.domain = domain; state.brand = null; hideBrandCard();
    goTab('domain');
  }

  function pickQuickBrand(i) {
    const b = QINDEX && QINDEX.brands[+i]; if (!b) return;
    hideQuickResults();
    state.brand = b;
    renderBrandCard();
    const el = $('#brandCard');
    if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function hideBrandCard() {
    const el = $('#brandCard');
    if (el) { el.classList.add('is-hidden'); el.innerHTML = ''; }
    state.brand = null;
  }

  function renderBrandCard() {
    const el = $('#brandCard'); if (!el) return;
    const b = state.brand;
    if (!b) { el.classList.add('is-hidden'); el.innerHTML = ''; return; }
    const c = b.cat, r = b.row;
    const cells = SURF.map((s) => ({ s, m: ((r.counts || {})[s.model_id] || {}).mentions || 0 }));
    const maxM = Math.max(...cells.map((x) => x.m), 1);
    const d = r.rankDelta;
    const dTxt = (d != null && d !== 0) ? `전주 ${r.prevRank}위 → ${d > 0 ? '▲' + d : '▼' + (-d)}` : '전주 대비 변동 없음';
    const bars = cells.map((x) => `<div class="bc-ai-row"><span class="bc-ai-name">${esc(x.s.short)}</span><span class="bc-ai-track"><i style="width:${x.m ? Math.max(4, (x.m / maxM) * 100).toFixed(0) : 0}%"></i></span><span class="bc-ai-val">${x.m}건</span></div>`).join('');
    const aud = isAudited(c);
    el.innerHTML = `
      <p class="bc-kicker">BRAND X-RAY · 브랜드 에코 카드 · 측정 주 ${esc(DATA.week_start)}</p>
      <button type="button" class="bc-close" id="brandClose" aria-label="브랜드 카드 닫기">닫기</button>
      <div class="bc-head">
        <h3 class="bc-title">${r.slug ? grA(eUrl(r.slug), r.name, 'gr-brand') : esc(r.name)}</h3>
        <span class="bc-cat">${grA(catUrl(c.key), c.short, 'gr-cat')} · ${esc(c.name)}</span>
      </div>
      <div class="bc-metrics">
        <div class="bc-metric"><span class="k">공식 순위</span><span class="v">${r.officialRank}<small>위</small></span><span class="s">${dTxt}</span></div>
        <div class="bc-metric"><span class="k">4주 언급률</span><span class="v">${r.totTrials ? pct1(r.rate) : '-'}<small>%</small></span><span class="s">${r.totMentions}/${r.totTrials}건</span></div>
        <div class="bc-metric"><span class="k">단일 AI 집중도</span><span class="v">${r.mentions >= 2 ? pct0(r.topShare) : '-'}<small>%</small></span><span class="s">${r.mentions >= 2 && r.topSurf ? esc(r.topSurf.short) + ' ' + r.topMentions + '/' + r.mentions + '건' : '4주 언급 2건 미만'}</span></div>
        <div class="bc-metric"><span class="k">교차 위험 지수</span><span class="v">${r.crossRisk != null ? r.crossRisk : '-'}<small>/100</small></span><span class="s">단일 AI 집중 60% + 순위 급변 40%</span></div>
      </div>
      <div class="bc-ai-rows" aria-label="6개 AI 4주 언급 횟수">${bars}</div>
      <div class="bc-actions">
        ${aud ? `<button type="button" class="btn btn-gold btn-sm" data-audit-cat="${esc(c.key)}">이 카테고리 에코 진단 →</button>` : ''}
        <button type="button" class="btn btn-ghost btn-sm" data-wow-brand="${esc(r.name)}">주간 급변에서 이 브랜드 보기 →</button>
        ${grA(catUrl(c.key), 'GenRank 카테고리 원본 ↗', 'gr-link')}
      </div>`;
    el.classList.remove('is-hidden');
  }

  /* ------------------------------ v6: 에코 고리 SVG ------------------------------ */
  function ringText(echo) {
    const top = echo.top;
    const ais = SURF.filter((s) => top.ais.has(s.model_id));
    const per = top.perAI || {};
    const parts = ais.map((s) => `${s.short} ${per[s.model_id] || 0}건`);
    if (top.ais.size >= 3) return `${top.domain} 한 곳이 6개 AI 중 ${top.ais.size}곳의 답변에 등장 — ${parts.join(' · ')}. 여러 AI가 같은 사이트를 근거로 삼은 ‘에코 허브’입니다.`;
    if (top.ais.size === 2) return `${top.domain} 1곳이 6개 AI 중 ${top.ais.size}곳의 답변에 등장 — ${parts.join(' · ')}. 두 AI가 같은 사이트를 돌려 쓴 ‘에코 허브’입니다.`;
    return `최다 도메인 ${top.domain}도 AI ${top.ais.size}곳(${parts.join(' · ')})에서만 인용되어, 뚜렷한 에코 허브는 없습니다.`;
  }

  function echoRingSvg(cat, echo) {
    if (!echo || echo.empty) return '';
    const W = 760, H = 460, cx = 380, cy = 232;
    const RX = 296, RY = 168;
    const hubs = echo.domains.slice(0, 3);
    const hubY = [232, 138, 326];
    const aiPos = echo.perAI.map((x, i) => {
      const ang = (-90 + i * 60) * Math.PI / 180;
      return { x: cx + RX * Math.cos(ang), y: cy + RY * Math.sin(ang), x_: x, i };
    });
    const aiById = {};
    aiPos.forEach((p) => { aiById[p.x_.surface.model_id] = p; });
    let edges = '';
    hubs.forEach((h, hi) => {
      if (!h) return;
      Object.keys(h.perAI || {}).forEach((mid) => {
        const p = aiById[mid]; if (!p) return;
        const count = h.perAI[mid];
        const hy = hubY[hi];
        const dx = cx - p.x, dy = hy - p.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const x1 = p.x + (dx / dist) * 54, y1 = p.y + (dy / dist) * 24;
        const x2 = cx - (dx / dist) * 108, y2 = hy - (dy / dist) * 30;
        const mx = (x1 + x2) / 2 + (cx - (x1 + x2) / 2) * 0.14;
        const my = (y1 + y2) / 2 + (cy - (y1 + y2) / 2) * 0.14;
        const stroke = hi === 0 ? '#9d3026' : '#b98f2e';
        const w = Math.min(1.4 + count * 1.7, 8.5);
        edges += `<path d="M ${x1.toFixed(1)} ${y1.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}" fill="none" stroke="${stroke}" stroke-width="${w.toFixed(1)}" stroke-opacity="0.55" stroke-linecap="round"><title>${esc(p.x_.surface.short)} → ${esc(h.domain)} ${count}건</title></path>`;
      });
    });
    let aiNodes = '';
    aiPos.forEach((p) => {
      const s = p.x_.surface;
      const label = RING_LABEL[s.short] || s.short;
      const connected = hubs.some((h) => h && ((h.perAI || {})[s.model_id] || 0) > 0);
      const grp = s.group === 'naver' ? ' is-naver' : '';
      const iso = !connected ? ' is-isolated' : '';
      const w = 112, hgt = 32;
      aiNodes += `<g class="rn-ai${grp}${iso}" transform="translate(${p.x.toFixed(1)},${p.y.toFixed(1)})">
        <rect x="${-w / 2}" y="${-hgt / 2}" width="${w}" height="${hgt}" rx="3"></rect>
        <text x="0" y="4.5" text-anchor="middle" font-size="12.5" font-weight="800">${esc(label)}</text>
        <text class="rn-count" x="0" y="${hgt / 2 + 14}" text-anchor="middle">인용 ${p.x_.count}건</text>
      </g>`;
    });
    let hubNodes = '';
    hubs.forEach((h, hi) => {
      if (!h) return;
      const share = pct1(h.count / echo.total);
      const w = hi === 0 ? 236 : 206;
      const hgt = hi === 0 ? 54 : 46;
      const y = hubY[hi];
      const cls = hi === 0 ? ' is-top' : '';
      hubNodes += `<g class="rn-hub${cls}" transform="translate(${cx},${y})">
        <rect x="${-w / 2}" y="${-hgt / 2}" width="${w}" height="${hgt}" rx="3"></rect>
        <text x="0" y="${hi === 0 ? -2 : -4}" text-anchor="middle" font-size="${hi === 0 ? 16 : 13.5}">${esc(h.domain)}</text>
        <text class="rn-hub-sub" x="0" y="${hi === 0 ? 16 : 12}" text-anchor="middle">${h.count}건 · ${share}% · AI ${h.ais.size}곳</text>
      </g>`;
    });
    const aria = `에코 고리 — 최다 인용 도메인 ${echo.top.domain} ${echo.top.count}건(AI ${echo.top.ais.size}곳). ${ringText(echo)}`;
    return `<svg class="ring-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(aria)}" xmlns="http://www.w3.org/2000/svg">${edges}${hubNodes}${aiNodes}</svg>`;
  }

  function echoRingPanelHtml(cat, echo) {
    const hubs = echo.domains.slice(0, 3);
    const hubList = hubs.map((h, i) => {
      const ais = SURF.filter((s) => h.ais.has(s.model_id));
      const per = h.perAI || {};
      return `<li><b>${i + 1}. ${esc(h.domain)}</b> — ${h.count}건(${pct1(h.count / echo.total)}%) · AI ${h.ais.size}곳 인용<span class="rh-ais">${ais.map((s) => `${esc(s.short)} ${per[s.model_id] || 0}건`).join(' · ') || '인용 없음'}</span></li>`;
    }).join('');
    return `<div class="audit-panel ring-panel" id="echoRingPanel">
      <h3>에코 고리 — 어떤 사이트가 6개 AI 답변의 판을 흔드는가</h3>
      <p class="ap-sub">바깥 6개 = AI, 가운데 3개 = 이 질문에서 가장 많이 인용된 도메인. 선 굵기 = 그 AI가 그 도메인을 인용한 건수 · 붉은 선 = 최다 인용 허브 · 연결선이 없는 AI(점선 테두리)는 상위 3개 허브를 한 번도 인용하지 않았습니다.</p>
      <div class="ring-wrap">
        ${echoRingSvg(cat, echo)}
        <div class="ring-side">
          <h4>에코 허브 상위 3곳</h4>
          <ul class="ring-hub-list">${hubList}</ul>
          <p class="ring-read">${esc(ringText(echo))}</p>
          <p class="ring-legend">출처: GenRank.com 공개 인용(citations) ${echo.total}건 재집계 · 측정 주 ${esc(DATA.week_start)}</p>
        </div>
      </div>
    </div>`;
  }

  /* ------------------------------ v6: AI 인용 일치도 (Jaccard) ------------------------------ */
  function jaccardMatrixHtml(echo) {
    const n = echo.perAI.length;
    const labels = echo.perAI.map((x) => RING_LABEL[x.surface.short] || x.surface.short);
    const pairMap = {};
    echo.jaccard.pairs.forEach((p) => { pairMap[p.a + '-' + p.b] = p; pairMap[p.b + '-' + p.a] = p; });
    const head = '<tr><th class="jc-rowhead" scope="col">AI ＼ AI</th>' + labels.map((l) => `<th scope="col">${esc(l)}</th>`).join('') + '</tr>';
    let rows = '';
    for (let i = 0; i < n; i++) {
      let tds = `<th class="jc-rowhead" scope="row">${esc(labels[i])}</th>`;
      for (let j = 0; j < n; j++) {
        if (i === j) { tds += '<td class="jc-diag" title="자기 자신">—</td>'; continue; }
        const p = pairMap[i + '-' + j];
        if (!p) { tds += '<td class="jc-na" title="한쪽 AI의 인용 출처가 없어 계산하지 않음">—</td>'; continue; }
        const a = p.jaccard;
        const alpha = Math.min(0.9, a * 0.95);
        const strong = a >= 0.45;
        tds += `<td class="jc-val${strong ? ' is-strong' : ''}" style="background:rgba(157,48,38,${alpha.toFixed(2)})" title="${esc(p.aName)} ↔ ${esc(p.bName)}: Jaccard ${a.toFixed(2)} (공통 ${p.inter}개 / 합집합 ${p.union}개)">${a.toFixed(2)}</td>`;
      }
      rows += `<tr>${tds}</tr>`;
    }
    return `<div class="jac-wrap"><table class="jac-table"><caption class="sr-only">AI 6곳 사이 인용 도메인 Jaccard 일치도 행렬</caption><thead>${head}</thead><tbody>${rows}</tbody></table></div>`;
  }

  function jaccardPanelHtml(cat, echo) {
    const j = echo.jaccard;
    const tp = j.topPair;
    const tpTxt = tp ? `<b>${esc(tp.aName)} ↔ ${esc(tp.bName)}</b> ${tp.jaccard.toFixed(2)} (공통 ${tp.inter}개 / 합집합 ${tp.union}개${tp.inter ? ' · ' + esc(tp.common.join(', ')) : ''})` : '-';
    return `<div class="audit-panel" id="jaccardPanel">
      <h3>AI 간 인용 일치도 — 6개 AI는 서로 같은 출처를 보고 있는가</h3>
      <p class="ap-sub">각 AI가 인용한 도메인 집합 A, B의 Jaccard 유사도 <b>|A∩B| / |A∪B|</b>입니다. 1에 가까울수록 같은 도메인만 인용(에코), 0이면 겹치는 도메인이 하나도 없음(독립). 한쪽 AI에 인용 출처가 없으면 ‘—’로 표시합니다.</p>
      ${jaccardMatrixHtml(echo)}
      <p class="jac-sum">평균 일치도 <b>${j.mean.toFixed(3)}</b> · 가장 겹치는 쌍 ${tpTxt} · 비교한 AI 쌍 ${j.pairs.length}/15</p>
      <p class="jac-legend">색이 진할수록 두 AI가 같은 도메인을 함께 인용했습니다. 이 질문에서 가장 겹치는 쌍 하나만 찾아도 ‘어느 두 AI가 같은 출처를 돌려쓰는지’ 보입니다.</p>
    </div>`;
  }

  /* ------------------------------ v6: 도메인 제외 시뮬레이터 ------------------------------ */
  function simPanelHtml(cat, echo) {
    const top = echo.domains.slice(0, 6);
    if (!top.length) return '';
    const sel = (state.simDomain && top.some((d) => d.domain === state.simDomain)) ? state.simDomain : top[0].domain;
    const ex = exclusionFor(echo, sel);
    const cls = ex.delta > 0 ? 'up' : (ex.delta < 0 ? 'down' : 'flat');
    const dtxt = ex.delta > 0 ? `+${ex.delta}점` : (ex.delta < 0 ? `${ex.delta}점` : '변화 없음');
    const before = levelOf(ex.base), after = levelOf(ex.without);
    const levelTxt = before.level !== after.level ? `${esc(before.level)} → ${esc(after.level)}` : `${esc(before.level)} 유지`;
    return `<div class="audit-panel" id="simPanel">
      <h3>도메인 제외 시뮬레이터 — 이 사이트를 빼면 출처 독립성은?</h3>
      <p class="ap-sub">질문에 인용된 도메인 하나를 골라 인용에서 제외했을 때의 출처 독립성 지수를 실제 인용 건수로 다시 계산합니다. (GenRank.com 공식 판정 아님)</p>
      <div class="sim-chips" role="group" aria-label="제외할 도메인 선택">${top.map((d) => `<button type="button" class="sim-chip${d.domain === sel ? ' is-active' : ''}" data-sim-domain="${esc(d.domain)}">${esc(d.domain)}<small>${d.count}건</small></button>`).join('')}</div>
      <div class="sim-result" id="simResult" aria-live="polite">
        <span class="sim-score">${ex.base} → <b>${ex.without}</b><small>/100</small></span>
        <span class="sim-delta ${cls}">${dtxt}</span>
        <span class="sim-q">${esc(sel)} 제외</span>
        <span class="sim-meta">남은 인용 <b>${ex.remaining}건</b> · 새 최다 도메인 <b>${esc(ex.newTop || '-')}</b> ${ex.newTopCount}건(${pct1(ex.newTopShare)}%) · 판정 <b>${levelTxt}</b></span>
      </div>
    </div>`;
  }

  /* ------------------------------ v6: 다음 행동 3단계 ------------------------------ */
  function summaryTextFor(cat, echo) {
    return `[AI 출처 에코 감사] ${cat.short} — Q. ${cat.witness.question.text}\n` +
      `· 출처 독립성 지수 ${echo.independence}/100 (${echo.level})\n` +
      `· 6개 AI 인용 ${echo.total}건 · 도메인 ${echo.distinctDomains}개 · 최다 ${echo.top.domain} ${echo.top.count}건(${pct1(echo.topShare)}%) · 교차 인용 출처 ${pct1(echo.sharedShare)}%\n` +
      `· 측정 주 ${DATA.week_start} · 출처: GenRank.com (재계산 분석 · 공식 순위 아님)`;
  }
  function oneLineFor(cat, echo) {
    return `“${cat.witness.question.text}” — AI 6곳이 인용한 ${echo.total}건 중 ${echo.top.domain} ${echo.top.count}건(${pct1(echo.topShare)}%), 출처 독립성 ${echo.independence}/100 · ${echo.level} · 측정 주 ${DATA.week_start} · 출처 GenRank.com`;
  }
  function xShareUrl(cat, echo) {
    syncUrl();
    return 'https://twitter.com/intent/tweet?text=' + encodeURIComponent(oneLineFor(cat, echo)) + '&url=' + encodeURIComponent(location.href);
  }
  function actionPanelHtml(cat, echo) {
    const qSlug = cat.witness.question.slug;
    const singleShare = echo.total ? echo.singleCount / echo.total : 0;
    const items = [
      `최다 인용 도메인 ${echo.top.domain}의 원문 ${Math.min(echo.top.count, 3)}건을 직접 열어 내용 확인`,
      `단독 AI 전용 출처(${pct1(singleShare)}% · ${echo.singleCount}건)가 다른 AI 답변과 어긋나지 않는지 대조`,
      `서로 다른 도메인 원문 링크 2개 이상 교차 확인 (교차 인용 출처 ${pct1(echo.sharedShare)}%)`,
      `GenRank 질문 원본에서 6개 AI 답변 전문과 비교 (질문 ${qSlug})`,
    ];
    const chk = state.checks[cat.key] || {};
    const done = items.filter((_, i) => chk[i]).length;
    const chkHtml = items.map((t, i) => `<label class="chk-item${chk[i] ? ' is-done' : ''}"><input type="checkbox" data-chk="${i}"${chk[i] ? ' checked' : ''}><span>${esc(t)}</span></label>`).join('');
    const srcs = echo.domains.slice(0, 3).map((d) => `<li><span class="sb-dom">${esc(d.domain)}</span><a href="${esc(d.urls[0])}" target="_blank" rel="noopener">${esc(d.titles[0] || d.domain)} ↗</a> <span class="sb-title">· ${d.count}건 · AI ${d.ais.size}곳</span></li>`).join('');
    return `<div class="audit-panel action-panel" id="actionPanel">
      <h3>지금 바로 할 다음 행동 3단계</h3>
      <p class="ap-sub">감사 결과를 보고 끝내지 말고, 인용 근거를 복사해 쓰고 · 출처를 다변화하고 · 원문을 직접 확인하세요. 체크 상태와 워치리스트는 이 브라우저에 저장됩니다.</p>
      <div class="action-steps">
        <div class="act-step">
          <span class="act-no">1</span>
          <div class="act-body">
            <p class="act-title">인용 근거 요약문 · 한 줄 평 원클릭 복사</p>
            <p class="act-desc">글·메시지에 바로 붙여 넣을 감사 요약문과 공유용 한 줄 평입니다. X(트위터) 공유 링크도 함께 제공합니다.</p>
            <div class="copy-row">
              <button type="button" class="btn btn-gold btn-sm" id="btnCopySummary">인용 근거 요약문 복사</button>
              <button type="button" class="btn btn-ghost btn-sm" id="btnCopyOneLine">한 줄 평 복사</button>
              <a class="btn btn-ghost btn-sm" id="btnShareX" href="${esc(xShareUrl(cat, echo))}" target="_blank" rel="noopener">X에 공유 ↗</a>
            </div>
          </div>
        </div>
        <div class="act-step">
          <span class="act-no">2</span>
          <div class="act-body">
            <p class="act-title">출처 다변화 체크리스트</p>
            <p class="act-desc">이 질문의 인용 구조에서 나온 확인 항목입니다. 모두 확인하면 이 추천을 근거로 써도 되는지 스스로 판단할 수 있습니다.</p>
            <div class="chk-list" id="chkList">${chkHtml}</div>
            <p class="chk-progress" id="chkProgress">${done}/${items.length} 완료</p>
          </div>
        </div>
        <div class="act-step">
          <span class="act-no">3</span>
          <div class="act-body">
            <p class="act-title">핵심 원문 출처 묶음 · GenRank 원본</p>
            <p class="act-desc">가장 많이 인용된 도메인의 실제 인용 링크부터 엽니다. GenRank 원본에서 전체 응답을 대조하세요.</p>
            <ul class="src-bundle">${srcs}</ul>
            <p class="src-links">
              ${catLink(cat, 'GenRank 카테고리 원본 ↗', 'gr-link')}
              ${grA(qUrl(qSlug), 'GenRank 질문 원본 ↗', 'gr-link')}
              ${grA(GR + '/sources', 'GenRank 출처 순위 ↗', 'gr-link')}
              <a class="gr-local" href="c/${esc(cat.key)}/">정적 감사 페이지</a>
            </p>
          </div>
        </div>
      </div>
    </div>`;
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
        <p>출처 에코 감사는 6개 AI의 실제 원문 응답과 인용 출처가 함께 공개된 <b>인기 주제 10곳</b>(외식 프랜차이즈, 영상 스트리밍, 신용카드, 쇼핑·오픈마켓, 은행, 스터디카페, 카페·베이커리, 고양이 사료·간식, 커피, 호텔·숙박)에서만 계산할 수 있습니다. 위의 검색창에서 다른 주제를 고르거나, 아래 버튼을 눌러 감사 가능한 첫 주제로 돌아가세요.</p>
        <div class="es-actions">
          <button type="button" class="btn btn-gold btn-sm" id="btnAuditReset">필터 초기화 — 감사 가능한 주제로</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btnAuditToRank">독립성 순위 보기</button>
        </div>
        <p class="es-src">${catLink(cat, `GenRank ‘${cat.short}’ 카테고리 원본 보기`)} · <a class="gr-local" href="c/${esc(cat.key)}/">정적 카테고리 페이지</a></p>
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
    const watched = watchHas(cat.key);
    body.innerHTML = `
      <div class="audit-verdict ${echo.levelCls}" id="auditVerdict">
        <div class="av-meta">
          <span class="av-cat">${esc(cat.group)} · ${esc(cat.name)}</span>
          <span class="av-links">${catLink(cat, `GenRank ‘${cat.short}’ 카테고리 원본 보기`)} <button type="button" class="btn btn-ghost btn-sm watch-btn${watched ? ' is-on' : ''}" id="btnWatch" data-watch="${esc(cat.key)}" aria-pressed="${watched ? 'true' : 'false'}">${watched ? '워치리스트 저장됨' : '워치리스트에 추가'}</button></span>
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
        <button type="button" class="btn btn-ghost" id="btnCopy">고정 링크 복사</button>
        <button type="button" class="btn btn-ghost" id="btnCopyOneLineTop">한 줄 평 복사</button>
        <span class="vc-hint">측정 주 ${esc(DATA.week_start)} · 출처 GenRank.com · 재계산 분석(공식 순위 아님)</span>
      </div>

      ${echoRingPanelHtml(cat, echo)}

      <div class="audit-stats">
        <div class="as-box is-lead"><div class="as-k">출처 독립성 지수</div><div class="as-v">${echo.independence}<small style="font-size:.72rem">/100</small></div><div class="as-s">100 × (1 − 최다 인용 도메인 점유율). 높을수록 여러 출처로 분산</div></div>
        <div class="as-box"><div class="as-k">최다 인용 도메인</div><div class="as-v is-text" title="${esc(echo.top.domain)}">${esc(echo.top.domain)}</div><div class="as-s">${echo.top.count}건 · 전체의 ${pct1(echo.topShare)}% · AI ${echo.top.ais.size}명이 인용</div></div>
        <div class="as-box"><div class="as-k">교차 인용 출처 비중</div><div class="as-v">${pct1(echo.sharedShare)}<small style="font-size:.72rem">%</small></div><div class="as-s">2명 이상 AI가 함께 인용한 도메인 ${echo.sharedDomains}/${echo.distinctDomains}개 · ${echo.sharedCount}건</div></div>
        <div class="as-box"><div class="as-k">단독 AI 전용 출처</div><div class="as-v">${pct1(singleShare)}<small style="font-size:.72rem">%</small></div><div class="as-s">한 명의 AI만 인용한 출처 ${echo.singleCount}건 — AI마다 다른 고유 근거</div></div>
      </div>

      ${jaccardPanelHtml(cat, echo)}

      ${simPanelHtml(cat, echo)}

      ${actionPanelHtml(cat, echo)}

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

      <p class="audit-note">계산 기준 — 화면에 실린 6개 AI 원문 응답(witness.responses)의 인용 링크 ${echo.total}건(응답별 같은 URL 중복 제거)을 도메인 단위로 집계했습니다. 출처 독립성 지수 78 이상 ‘독립 출처 교차검증 우수’, 68~77 ‘일부 쏠림 — 원문 확인 권장’, 67 이하 ‘특정 도메인 쏠림 — 에코 주의’로 분류합니다. AI 간 인용 일치도는 쌍별 도메인 집합의 Jaccard(|A∩B|/|A∪B|), 도메인 제외 시뮬레이터는 해당 도메인의 인용 건수를 뺀 뒤 최다 도메인 점유율로 다시 계산했습니다. 측정 주 ${esc(DATA.week_start)} · 이 분석은 GenRank.com이 공개한 citations를 바탕으로 이 앱이 재계산한 결과이며 GenRank.com의 공식 순위·공식 판정이 아닙니다. · ${grA(qUrl(qSlug), 'GenRank에서 질문 원본 보기', 'gr-link')}</p>`;
  }

  /* ------------------------------ ② 주간 급변 탭 ------------------------------ */
  function wowRowHtml(item) {
    const cat = item.cat, r = item.r;
    const up = r.rankDelta > 0;
    const sigBadges = r.signals.map((s) => `<span class="badge sig-badge ${s.cls}">${esc(s.text)}</span>`).join('') +
      (r.crossRisk != null && r.crossRisk >= RISK_HIGH ? `<span class="badge sig-badge sig-risk">교차 위험 ${r.crossRisk}</span>` : '');
    const auditBadge = (item.audited && item.echo && !item.echo.empty)
      ? `<span class="badge sig-badge sig-audit">출처 감사 가능 — 독립성 ${item.echo.independence}점 · ${esc(item.echo.level)}</span>`
      : '';
    const aiTxt = r.topSurf && r.mentions > 0 ? `최다 언급 AI ${esc(r.topSurf.short)} ${r.topMentions}/${r.mentions}건(${pct0(r.topShare)}%)` : '';
    const riskTxt = r.crossRisk != null ? ` · 교차 위험 <b>${r.crossRisk}</b>` : '';
    const action = item.audited
      ? `<button type="button" class="btn btn-ghost btn-sm" data-audit-cat="${esc(cat.key)}" title="${esc(cat.short)} 출처 감사 보기">출처 감사 보기 →</button>`
      : `<span class="wr-noaudit">원문 응답·인용 출처 비공개 카테고리</span>`;
    const brandName = r.slug ? grA(eUrl(r.slug), r.name, 'wr-name gr-brand') : `<span class="wr-name">${esc(r.name)}</span>`;
    return `<div class="wow-row" data-wow-row>
      <div class="wr-delta ${up ? 'up' : 'down'}">${up ? '▲' + r.rankDelta : '▼' + (-r.rankDelta)}<small>${r.prevRank}→${r.officialRank}위</small></div>
      <div class="wr-main">
        <div class="wr-name-line">${brandName}<span class="badge ${up ? 'badge-spike' : 'badge-drop'}">${up ? '급등' : '급락'}</span>${grA(catUrl(cat.key), cat.short, 'wr-cat gr-cat')}${auditBadge}</div>
        <div class="wr-sig-line">${sigBadges || '<span class="sig-none">의심 신호 없음 — 순위 변동만 관찰</span>'}</div>
        <div class="wr-meta">공식 ${r.officialRank}위 · 4주 언급 <b>${r.totMentions}/${r.totTrials}</b> (${pct1(r.rate)}%) · ${aiTxt}${riskTxt}</div>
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
      else if (state.wowSig === 'risk') { if (!(it.r.crossRisk != null && it.r.crossRisk >= RISK_HIGH)) return false; }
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
      ['risk', `교차 위험 ${RISK_HIGH}+ (${s.risk}건)`],
    ].map(([v, l]) => `<option value="${v}"${state.wowSig === v ? ' selected' : ''}>${l}</option>`).join('');

    const riskTop = s.all.filter((x) => x.r.crossRisk != null).sort((a, b) => (b.r.crossRisk - a.r.crossRisk) || (b.r.rankDelta - a.r.rankDelta)).slice(0, 8);
    const riskRows = riskTop.map((x, i) => {
      const r = x.r, up = r.rankDelta > 0;
      const name = r.slug ? grA(eUrl(r.slug), r.name, 'wr-name gr-brand risk-name') : `<span class="risk-name">${esc(r.name)}</span>`;
      const aiTxt = r.topSurf ? `${esc(r.topSurf.short)} ${r.topMentions}/${r.mentions}건(${pct0(r.topShare)}%)` : '-';
      const act = x.audited ? `<button type="button" class="btn btn-ghost btn-sm" data-audit-cat="${esc(x.cat.key)}">감사</button>` : '';
      return `<div class="risk-row">
        <span class="risk-no">${i + 1}</span>
        <span class="risk-main">${name}<span class="risk-sub">${esc(x.cat.short)} · ${r.prevRank}→${r.officialRank}위 ${up ? '▲' + r.rankDelta : '▼' + (-r.rankDelta)} · ${aiTxt}</span></span>
        <span class="risk-track" aria-hidden="true"><i style="width:${Math.min(r.crossRisk, 100)}%"></i></span>
        <span class="risk-score">${r.crossRisk}<small>/100</small></span>
        ${act}
      </div>`;
    }).join('');

    body.innerHTML = `
      <div class="audit-stats">
        <div class="as-box is-lead"><div class="as-k">이번 주 ±${ANOM}위 이상 급변</div><div class="as-v">${s.all.length}<small style="font-size:.72rem">건</small></div><div class="as-s">급등 ${s.ups.length}건 · 급락 ${s.downs.length}건 (60개 카테고리 상위 15개 브랜드)</div></div>
        <div class="as-box"><div class="as-k">급변이 나온 카테고리</div><div class="as-v">${s.cats}<small style="font-size:.72rem">/ 60곳</small></div><div class="as-s">나머지 ${Math.max(CATS.length - s.cats, 0)}개 카테고리는 ±${ANOM}위 이상 급변 없음</div></div>
        <div class="as-box"><div class="as-k">최대 급등</div><div class="as-v is-text">${s.topUp ? esc(s.topUp.r.name) : '-'}</div><div class="as-s">${s.topUp ? esc(s.topUp.cat.short) + ' · ' + s.topUp.r.prevRank + '위 → ' + s.topUp.r.officialRank + '위 (▲' + s.topUp.r.rankDelta + ')' : ''}</div></div>
        <div class="as-box"><div class="as-k">최대 급락</div><div class="as-v is-text">${s.topDown ? esc(s.topDown.r.name) : '-'}</div><div class="as-s">${s.topDown ? esc(s.topDown.cat.short) + ' · ' + s.topDown.r.prevRank + '위 → ' + s.topDown.r.officialRank + '위 (▼' + (-s.topDown.r.rankDelta) + ')' : ''}</div></div>
      </div>

      <div class="risk-panel" id="riskPanel">
        <div class="wow-head"><h3>교차 위험 지수 TOP 8 <small>단일 AI 쏠림 × 순위 급변</small></h3><span>교차 위험 = 100 × (0.6 × 단일 AI 집중도 + 0.4 × min(|순위 변동|/15, 1)) · 4주 언급 2건 이상 · 이번 주 급변 76건 중 60점 이상 ${s.risk}건</span></div>
        <p class="wow-notes">단일 AI 집중도 = 이 브랜드를 언급한 6개 AI 중 최다 언급 AI의 비중(4주 mentions). 순위 변동 = 전주 previous_rank와 이번 주 rank의 차이. 두 신호가 함께 클수록 일시적 바이럴·캠페인 개입 의심이 커집니다. GenRank.com 공식 판정 아님.</p>
        <div class="risk-list" id="riskList">${riskRows || '<p class="wow-none">교차 위험을 계산할 수 있는 급변 브랜드가 없습니다.</p>'}</div>
      </div>

      <div class="sig-summary" role="group" aria-label="의심 신호별 보기">
        <button type="button" class="sig-chip${state.wowSig === 'all' ? ' is-active' : ''}" data-wowsig="all">전체 <b>${s.all.length}</b>건</button>
        <button type="button" class="sig-chip sig-single${state.wowSig === 'single' ? ' is-active' : ''}" data-wowsig="single">단일 AI 쏠림 <b>${s.single}</b>건</button>
        <button type="button" class="sig-chip sig-big${state.wowSig === 'big' ? ' is-active' : ''}" data-wowsig="big">±${BIG}위 이상 대폭 변동 <b>${s.big}</b>건</button>
        <button type="button" class="sig-chip sig-new${state.wowSig === 'new' ? ' is-active' : ''}" data-wowsig="new">전주 15위 밖 → 진입 <b>${s.fresh}</b>건</button>
        <button type="button" class="sig-chip sig-audit${state.wowSig === 'audited' ? ' is-active' : ''}" data-wowsig="audited">인용 출처 감사 가능 <b>${s.audited}</b>건</button>
        <button type="button" class="sig-chip sig-risk${state.wowSig === 'risk' ? ' is-active' : ''}" data-wowsig="risk">교차 위험 ${RISK_HIGH}+ <b>${s.risk}</b>건</button>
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
          <button type="button" class="btn btn-ghost" id="btnRankToDomain">도메인 X-Ray 보기 →</button>
        </div>
      </div>`;
  }

  /* ------------------------------ v6: 도메인 X-Ray 탭 ------------------------------ */
  function globalJaccardMatrixHtml() {
    const ps = aiPairStats();
    const labels = SURF.map((s) => RING_LABEL[s.short] || s.short);
    const map = {};
    ps.pairs.forEach((p) => { map[p.a + '-' + p.b] = p; map[p.b + '-' + p.a] = p; });
    const head = '<tr><th class="jc-rowhead" scope="col">AI ＼ AI</th>' + labels.map((l) => `<th scope="col">${esc(l)}</th>`).join('') + '</tr>';
    let rows = '';
    for (let i = 0; i < SURF.length; i++) {
      let tds = `<th class="jc-rowhead" scope="row">${esc(labels[i])}</th>`;
      for (let j = 0; j < SURF.length; j++) {
        if (i === j) { tds += '<td class="jc-diag">—</td>'; continue; }
        const p = map[i + '-' + j];
        if (!p) { tds += '<td class="jc-na">—</td>'; continue; }
        const a = p.mean;
        const alpha = Math.min(0.9, a * 1.1);
        tds += `<td class="jc-val${a >= 0.3 ? ' is-strong' : ''}" style="background:rgba(157,48,38,${alpha.toFixed(2)})" title="${esc(p.aName)} ↔ ${esc(p.bName)}: ${p.n}개 질문 평균 ${a.toFixed(3)} (최대 ${p.max.toFixed(2)})">${a.toFixed(3)}</td>`;
      }
      rows += `<tr>${tds}</tr>`;
    }
    return `<div class="jac-wrap"><table class="jac-table"><caption class="sr-only">10개 질문 평균 AI 쌍별 인용 일치도</caption><thead>${head}</thead><tbody>${rows}</tbody></table></div>`;
  }

  function renderDomain() {
    const body = $('#domainBody'); if (!body) return;
    const lev = domainLeverage();
    const list = lev.list;
    if (!list.length) { body.innerHTML = '<div class="empty-state" id="domainEmpty"><span class="es-mark" aria-hidden="true">0</span><b>도메인 레버리지를 계산할 인용 데이터가 없습니다.</b></div>'; return; }
    if (!state.domain || !list.some((d) => d.domain === state.domain)) state.domain = list[0].domain;
    const sel = list.find((d) => d.domain === state.domain) || list[0];
    const eff = domainEffect(sel.domain);
    const ps = aiPairStats();
    const topPair = ps.pairs[0] || null;
    const mostIndep = ps.perAI[0];
    const mostAligned = ps.perAI[ps.perAI.length - 1];
    const maxLev = Math.max(...list.map((d) => d.leverage), 1);
    const TOPN = 12;
    const levRows = list.slice(0, TOPN).map((d, i) => {
      const isSel = d.domain === sel.domain;
      const cats = Array.from(d.cats).slice(0, 4).map((k) => (CATMAP[k] ? CATMAP[k].short : k)).join(' · ');
      const more = d.cats.size > 4 ? ` 외 ${d.cats.size - 4}곳` : '';
      return `<div class="lev-row${isSel ? ' is-sel' : ''}${i === 0 ? ' is-top1' : ''}">
        <span class="lev-no">${i + 1}</span>
        <span class="lev-main"><button type="button" class="lev-name" data-dom-open="${esc(d.domain)}" title="${esc(d.domain)} 도메인 X-Ray 열기">${esc(d.domain)}</button><span class="lev-sub">인용 ${d.count}건 · ${d.cats.size}/${lev.audCount} 질문 · AI ${d.ais.size}/6곳 · 영향 브랜드 ${d.entities.size}개 · ${cats}${more}</span></span>
        <span class="lev-track" aria-hidden="true"><i style="width:${(d.leverage / maxLev * 100).toFixed(0)}%"></i></span>
        <span class="lev-score">${d.leverage}<small>/100</small></span>
        <button type="button" class="btn btn-ghost btn-sm" data-dom-open="${esc(d.domain)}">빼고 보기 →</button>
      </div>`;
    }).join('');

    const simRows = eff.rows.map(({ cat, ex, echo }) => {
      const before = levelOf(ex.base), after = levelOf(ex.without);
      const cls = ex.delta > 0 ? 'up' : (ex.delta < 0 ? 'down' : 'flat');
      const dtxt = ex.delta > 0 ? `+${ex.delta}` : String(ex.delta);
      const share = pct1(ex.removed / echo.total);
      const verdict = ex.delta !== 0
        ? (before.level !== after.level ? `${esc(before.level)} → ${esc(after.level)}` : `${esc(before.level)} 유지`)
        : `${esc(before.level)} 유지`;
      return `<tr>
        <td><button type="button" class="lev-name" data-audit-cat="${esc(cat.key)}">${esc(cat.short)}</button><span class="lev-sub">“${esc(cat.witness.question.text)}”</span></td>
        <td class="num">${ex.removed}건<span class="lev-sub">${share}%</span></td>
        <td class="num">${ex.base} → <b>${ex.without}</b></td>
        <td class="num ${cls}">${dtxt}</td>
        <td class="st-hide">${verdict}</td>
      </tr>`;
    }).join('');

    const pairRows = ps.pairs.slice(0, 8).map((p) => {
      const w = Math.max(4, p.mean / Math.max(topPair ? topPair.mean : 0.001, 0.001) * 120);
      return `<tr><td>${esc(p.aName)} ↔ ${esc(p.bName)}</td><td class="num"><span class="pair-bar${p.mean < 0.1 ? ' is-low' : ''}" style="width:${w.toFixed(0)}px"></span><b>${p.mean.toFixed(3)}</b></td><td class="num pt-hide">${p.max.toFixed(2)}</td><td class="num pt-hide">${p.n}/10</td></tr>`;
    }).join('');

    const hubRows = auditedCats().map((cat) => {
      const e = getEcho(cat);
      if (!e || e.empty) return '';
      const t = e.top;
      return `<tr><td><button type="button" class="lev-name" data-audit-cat="${esc(cat.key)}">${esc(cat.short)}</button><span class="lev-sub">“${esc(cat.witness.question.text)}”</span></td><td><b>${esc(t.domain)}</b></td><td class="num">${t.count}건 <span class="lev-sub">${pct1(e.topShare)}%</span></td><td class="num">${t.ais.size}/6</td><td class="num">${e.independence}</td></tr>`;
    }).join('');

    const aiNames = Array.from(sel.ais).map((m) => { const s = SURF.find((x) => x.model_id === m); return s ? s.short : m; }).join(' · ');

    body.innerHTML = `
      <div class="audit-stats">
        <div class="as-box is-lead"><div class="as-k">도메인 레버리지 1위</div><div class="as-v is-text">${esc(list[0].domain)}</div><div class="as-s">레버리지 ${list[0].leverage}/100 · 인용 ${list[0].count}건 · ${list[0].cats.size}/${lev.audCount} 질문 · AI ${list[0].ais.size}/6곳 · 영향 브랜드 ${list[0].entities.size}개</div></div>
        <div class="as-box"><div class="as-k">인용 도메인</div><div class="as-v">${lev.domains}<small style="font-size:.72rem">개</small></div><div class="as-s">10개 인기 질문·6개 AI 인용 ${lev.totalCitations}건에서 집계</div></div>
        <div class="as-box"><div class="as-k">가장 겹치는 AI 쌍</div><div class="as-v is-text">${topPair ? esc(topPair.aName) + ' ↔ ' + esc(topPair.bName) : '-'}</div><div class="as-s">${topPair ? '10개 질문 평균 Jaccard ' + topPair.mean.toFixed(3) + ' (최대 ' + topPair.max.toFixed(2) + ')' : ''}</div></div>
        <div class="as-box"><div class="as-k">가장 독립적인 AI</div><div class="as-v is-text">${esc(mostIndep.surface.short)}</div><div class="as-s">다른 AI와 평균 일치도 ${mostIndep.mean.toFixed(3)} · 가장 겹치는 AI ${esc(mostAligned.surface.short)} ${mostAligned.mean.toFixed(3)}</div></div>
      </div>

      <div class="audit-panel">
        <h3>도메인 레버리지 순위 — 이 도메인 하나가 흔들면 몇 개 AI·브랜드가 영향받나</h3>
        <p class="ap-sub">레버리지 점수(0~100) = 35 × 인용 건수/최대 + 25 × 인용된 질문 수/10 + 20 × 인용한 AI 수/6 + 20 × 영향 브랜드 수/최대. 영향 브랜드 = 그 도메인을 인용한 응답이 추천한 서로 다른 엔티티(브랜드) 수.</p>
        <div class="lev-list" id="levList">${levRows}</div>
        <p class="sim-note">상위 ${Math.min(TOPN, list.length)}곳 표시(전체 ${list.length}곳) · ‘빼고 보기’를 누르면 아래 시뮬레이터가 그 도메인으로 바뀝니다. 측정 주 ${esc(DATA.week_start)} · 출처 GenRank.com</p>
      </div>

      <div class="audit-panel" id="domainSim">
        <h3>도메인 제외 시뮬레이터 — 도메인 하나를 인용에서 빼면?</h3>
        <div class="dom-sim-bar">
          <label for="domainSimSel">도메인 선택</label>
          <select id="domainSimSel" class="select">${list.map((d) => `<option value="${esc(d.domain)}"${d.domain === sel.domain ? ' selected' : ''}>${esc(d.domain)} — 레버리지 ${d.leverage} · 인용 ${d.count}건</option>`).join('')}</select>
        </div>
        <div class="sim-chips" role="group" aria-label="도메인 빠른 선택">${list.slice(0, 5).map((d) => `<button type="button" class="sim-chip${d.domain === sel.domain ? ' is-active' : ''}" data-dom-open="${esc(d.domain)}">${esc(d.domain)}<small>${d.leverage}</small></button>`).join('')}</div>
        <div class="sim-result" id="domainSimResult" aria-live="polite">
          <span class="sim-score">${esc(sel.domain)}</span>
          <span class="sim-meta">인용 <b>${sel.count}건</b> · <b>${sel.cats.size}/${lev.audCount}</b> 질문 · AI <b>${sel.ais.size}/6</b>곳(${esc(aiNames)}) · 영향 브랜드 <b>${sel.entities.size}</b>개</span>
        </div>
        <div class="jac-wrap"><table class="sim-table"><thead><tr><th>질문</th><th class="num">${esc(sel.domain)} 인용</th><th class="num">출처 독립성 (현재 → 제외)</th><th class="num">변화</th><th class="st-hide">판정</th></tr></thead><tbody>${simRows || '<tr><td colspan="5">이 도메인을 인용한 질문이 없습니다.</td></tr>'}</tbody></table></div>
        <p class="sim-note">영향받는 질문 ${eff.rows.length}곳 · 평균 독립성 변화 ${eff.meanDelta >= 0 ? '+' : ''}${eff.meanDelta.toFixed(1)}점${eff.maxUp ? ` · 최대 상승 ${esc(eff.maxUp.cat.short)} ${eff.maxUp.ex.base}→${eff.maxUp.ex.without} (${eff.maxUp.ex.delta >= 0 ? '+' : ''}${eff.maxUp.ex.delta})` : ''}${eff.maxDown && eff.maxDown.ex.delta < 0 ? ` · 하락 ${esc(eff.maxDown.cat.short)} ${eff.maxDown.ex.base}→${eff.maxDown.ex.without} (${eff.maxDown.ex.delta})` : ''}</p>
      </div>

      <div class="audit-panel">
        <h3>질문별 에코 허브 — 어느 질문을 어느 사이트가 쥐고 있나</h3>
        <p class="ap-sub">질문마다 가장 많이 인용된 도메인(에코 허브)과 그 도메인을 인용한 AI 수. 한 도메인이 여러 질문을 쥐고 있을수록 AI 답변의 판을 흔듭니다.</p>
        <div class="jac-wrap"><table class="pair-table"><thead><tr><th>질문</th><th>에코 허브</th><th class="num">인용</th><th class="num">AI</th><th class="num">독립성</th></tr></thead><tbody>${hubRows}</tbody></table></div>
      </div>

      <div class="audit-panel" id="pairPanel">
        <h3>AI 간 인용 일치도 — 10개 질문 평균 (Jaccard)</h3>
        <p class="ap-sub">각 질문에서 두 AI가 인용한 도메인 집합의 Jaccard(|A∩B|/|A∪B|)를 10개 질문에 대해 평균했습니다. 한쪽 AI에 인용 출처가 없는 질문은 그 쌍에서 제외합니다.</p>
        ${globalJaccardMatrixHtml()}
        <div class="jac-wrap"><table class="pair-table"><thead><tr><th>AI 쌍</th><th class="num">평균 일치도</th><th class="num pt-hide">최대</th><th class="num pt-hide">비교 질문</th></tr></thead><tbody>${pairRows}</tbody></table></div>
        <p class="sim-note">${topPair ? `<b>${esc(topPair.aName)} ↔ ${esc(topPair.bName)}</b>가 평균 ${topPair.mean.toFixed(3)}으로 가장 겹칩니다(최대 ${topPair.max.toFixed(2)} — 같은 도메인만 인용한 질문). 반대로 <b>${esc(mostIndep.surface.short)}</b>는 다른 AI와 평균 ${mostIndep.mean.toFixed(3)}로 가장 독립적입니다. 측정 주 ${esc(DATA.week_start)} · 재계산 분석(공식 판정 아님)` : ''}</p>
      </div>

      <p class="audit-note">계산 기준 — 10개 인기 질문의 6개 AI 원문 응답(witness.responses) 인용 링크 ${lev.totalCitations}건을 응답별 같은 URL 중복 제거 후 도메인 단위로 집계했습니다. 레버리지·제외 효과·일치도는 모두 이 실제 인용 건수에서 계산한 이 앱의 재분석이며 GenRank.com의 공식 판정이 아닙니다. · ${grA(GR + '/sources', 'GenRank 출처 순위 원본 보기', 'gr-link')}</p>`;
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
    if (state.tab === 'domain') { renderDomain(); return; }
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
    if (state.tab === 'domain' && state.domain) p.set('d', state.domain);
    const q = p.toString();
    // 고정 링크용 해시 — #xray/{tab}/{cat} 또는 #xray/domain/{domain}
    const hash = (state.tab === 'domain' && state.domain)
      ? `#xray/domain/${encodeURIComponent(state.domain)}`
      : `#xray/${state.tab}/${encodeURIComponent(state.cat)}`;
    try { history.replaceState(null, '', (q ? ('?' + q) : location.pathname) + hash); } catch (e) { /* ignore */ }
  }

  function parseUrl() {
    const p = new URLSearchParams(location.search);
    const tab = p.get('tab');
    if (tab === 'audit' || tab === 'domain' || tab === 'wow' || tab === 'blind' || tab === 'rank') state.tab = tab;
    const cat = p.get('cat');
    if (cat && CATMAP[cat]) state.cat = cat;
    const d = p.get('d');
    if (d) state.domain = d;
    const h = location.hash || '';
    if (h.indexOf('#xray/') === 0) {
      const parts = h.slice(6).split('/');
      const ht = decodeURIComponent(parts[0] || '');
      if (ht === 'audit' || ht === 'domain' || ht === 'wow' || ht === 'blind' || ht === 'rank') state.tab = ht;
      const hc = parts[1] ? decodeURIComponent(parts[1]) : '';
      if (ht === 'domain' && hc) state.domain = hc;
      else if (ht !== 'domain' && hc && CATMAP[hc]) state.cat = hc;
    }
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
    state.simDomain = null;
    render();
  }

  function goTab(tab) {
    state.tab = tab;
    render();
    window.scrollTo({ top: 0, behavior: 'auto' });
  }

  function bindEvents() {
    // 상단 탭
    $$('.tabs .tab').forEach((t) => t.addEventListener('click', () => { hideQuickResults(); hideBrandCard(); goTab(t.dataset.tab); }));

    // 히어로: 빠른 검색(주제·브랜드·도메인)
    const qsInput = $('#quickSearch');
    if (qsInput) {
      qsInput.addEventListener('input', () => renderQuickResults());
      qsInput.addEventListener('focus', () => { if (qsInput.value.trim()) renderQuickResults(); });
      qsInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          const first = $('#quickResults .qr-item');
          if (first && !$('#quickResults').hidden) first.click(); else renderQuickResults();
        } else if (e.key === 'Escape') hideQuickResults();
      });
    }
    const quickGo = $('#quickGo');
    if (quickGo) quickGo.addEventListener('click', () => {
      const box = $('#quickResults');
      const first = box ? box.querySelector('.qr-item') : null;
      if (box && !box.hidden && first) first.click(); else renderQuickResults();
    });
    const quickResults = $('#quickResults');
    if (quickResults) quickResults.addEventListener('click', (e) => {
      const catBtn = e.target.closest('[data-qcat]');
      if (catBtn) { pickQuickCategory(catBtn.dataset.qcat); return; }
      const brandBtn = e.target.closest('[data-qbrand]');
      if (brandBtn) { pickQuickBrand(brandBtn.dataset.qbrand); return; }
      const domBtn = e.target.closest('[data-qdomain]');
      if (domBtn) { pickQuickDomain(domBtn.dataset.qdomain); return; }
    });
    document.addEventListener('click', (e) => {
      if (!e.target.closest) return;
      if (!e.target.closest('.quick-search') && !e.target.closest('#quickResults')) hideQuickResults();
    });

    // 히어로: 바로 감사 주제 칩 · 워치리스트 · 브랜드 카드
    const hero = $('#hero');
    if (hero) hero.addEventListener('click', (e) => {
      const chip = e.target.closest('#auditPicker [data-cat]');
      if (chip) { state.cat = chip.dataset.cat; state.simDomain = null; state.brand = null; state.tab = 'audit'; render(); return; }
      const wOpen = e.target.closest('[data-watch-open]');
      if (wOpen) { state.cat = wOpen.dataset.watchOpen; state.simDomain = null; state.brand = null; state.tab = 'audit'; render(); return; }
      if (e.target.closest('#btnSeenConfirm')) { saveSeen(); renderWatchStrip(); toast('워치리스트의 새 측정 주를 확인했습니다.'); return; }
      if (e.target.closest('#brandClose')) { hideBrandCard(); return; }
      const wowBtn = e.target.closest('[data-wow-brand]');
      if (wowBtn) {
        state.wowQuery = wowBtn.dataset.wowBrand; state.wowCat = 'all'; state.wowSig = 'all'; state.wowDir = 'all';
        hideBrandCard();
        state.tab = 'wow'; render(); window.scrollTo({ top: 0, behavior: 'auto' });
        return;
      }
      const auditBtn = e.target.closest('[data-audit-cat]');
      if (auditBtn) { hideBrandCard(); pickQuickCategory(auditBtn.dataset.auditCat); return; }
    });

    // 에코 진단(출처 감사) 탭
    $('#view-audit').addEventListener('click', (e) => {
      if (e.target.closest('#btnPng')) { saveCard(); return; }
      if (e.target.closest('#btnCopy')) { copyLink(); return; }
      if (e.target.closest('#btnAuditToRank')) { goTab('rank'); return; }
      const wBtn = e.target.closest('#btnWatch');
      if (wBtn) { toggleWatch(wBtn.dataset.watch); return; }
      const simBtn = e.target.closest('[data-sim-domain]');
      if (simBtn) { state.simDomain = simBtn.dataset.simDomain; renderAudit(); return; }
      if (e.target.closest('#btnCopySummary')) {
        const cat = CATMAP[state.cat], ec = getEcho(cat);
        if (ec && !ec.empty) copyText(summaryTextFor(cat, ec), '인용 근거 요약문을 복사했습니다.');
        return;
      }
      if (e.target.closest('#btnCopyOneLine') || e.target.closest('#btnCopyOneLineTop')) {
        const cat = CATMAP[state.cat], ec = getEcho(cat);
        if (ec && !ec.empty) copyText(oneLineFor(cat, ec), '한 줄 평을 복사했습니다.');
        return;
      }
      if (e.target.closest('#btnAuditReset')) {
        const first = auditedCats()[0];
        if (first) { state.cat = first.key; state.simDomain = null; render(); }
        return;
      }
      const chip = e.target.closest('button[data-cat]');
      if (chip) { selectCategory(chip.dataset.cat); return; }
    });
    // 체크리스트 상태 저장(localStorage)
    $('#view-audit').addEventListener('change', (e) => {
      const cb = e.target.closest('input[data-chk]');
      if (!cb) return;
      const key = state.cat;
      if (!state.checks[key]) state.checks[key] = {};
      if (cb.checked) state.checks[key][cb.dataset.chk] = true; else delete state.checks[key][cb.dataset.chk];
      LS.set(K_CHECK, state.checks);
      const label = cb.closest('.chk-item'); if (label) label.classList.toggle('is-done', cb.checked);
      const all = $$('#chkList input[data-chk]');
      const done = all.filter((x) => x.checked).length;
      const prog = $('#chkProgress'); if (prog) prog.textContent = `${done}/${all.length} 완료`;
    });

    // 도메인 X-Ray 탭
    const vd = $('#view-domain');
    if (vd) {
      vd.addEventListener('click', (e) => {
        const domBtn = e.target.closest('[data-dom-open]');
        if (domBtn) {
          state.domain = domBtn.dataset.domOpen; renderDomain();
          const el = $('#domainSim'); if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
          return;
        }
        const auditBtn = e.target.closest('[data-audit-cat]');
        if (auditBtn) { state.cat = auditBtn.dataset.auditCat; state.simDomain = null; state.tab = 'audit'; render(); return; }
      });
      vd.addEventListener('change', (e) => {
        if (e.target && e.target.id === 'domainSimSel') { state.domain = e.target.value; renderDomain(); }
      });
    }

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
      if (auditBtn) { state.cat = auditBtn.dataset.auditCat; state.simDomain = null; goTab('audit'); return; }
      if (e.target.closest('#btnRankToWow')) { goTab('wow'); return; }
      if (e.target.closest('#btnRankToDomain')) { goTab('domain'); return; }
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
    // localStorage 상태 복원 — 워치리스트 · 마지막 확인 주 · 체크리스트
    state.watch = (LS.get(K_WATCH, []) || []).filter((k) => CATMAP[k]);
    state.seen = LS.get(K_SEEN, null);
    state.checks = LS.get(K_CHECK, {}) || {};
    if (!CATMAP[state.cat]) state.cat = auditedCats()[0] ? auditedCats()[0].key : CATS[0].key;
    applyWeek();
    renderHero();
    renderWatchStrip();
    renderFreshness();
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
