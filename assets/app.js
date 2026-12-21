/* ==========================================================================
   AI 배심원 판결기 (AI Jury Verdict) — 프론트엔드 로직
   - 데이터: data/jury_data.json (GenRank.com API v2 주간 스냅샷, 출처 표기)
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

  /* 한국어 조사 처리 (이/가, 을/를, 은/는, 이지만/지만, 으로/로) */
  function hasBatchim(str) {
    const t = String(str == null ? '' : str).trim();
    if (!t) return false;
    const c = t.charCodeAt(t.length - 1);
    if (c < 0xAC00 || c > 0xD7A3) return false;
    return ((c - 0xAC00) % 28) !== 0;
  }
  function lastBatchimIsRieul(str) {
    const t = String(str == null ? '' : str).trim();
    if (!t) return false;
    const c = t.charCodeAt(t.length - 1);
    if (c < 0xAC00 || c > 0xD7A3) return false;
    return ((c - 0xAC00) % 28) === 8;
  }
  const josa = {
    i: (s) => s + (hasBatchim(s) ? '이' : '가'),
    eul: (s) => s + (hasBatchim(s) ? '을' : '를'),
    eun: (s) => s + (hasBatchim(s) ? '은' : '는'),
    euro: (s) => s + ((hasBatchim(s) && !lastBatchimIsRieul(s)) ? '으로' : '로'),
    jiman: (s) => s + (hasBatchim(s) ? '이지만' : '지만'),
  };
  const catLabel = (c) => (c.short === c.name || c.name.indexOf(c.short) === 0) ? c.name : `${c.short} · ${c.name}`;

  /* ------------------------------ 상태 ------------------------------ */
  let DATA = null;
  let SURF = [];      // surfaces (배심원 6명)
  let CATS = [];      // categories
  const CATMAP = {};
  const STATS = {};

  const state = {
    tab: 'audit',     // audit(기본) | wow | blind | verdict | hall
    cat: 'services-restaurant-brands',
    mode: 'all',   // 'vs' | 'all'
    a: null,       // slug
    b: null,       // slug
    w: 50,         // 네이버 AI 비중 (%)
    brandQuery: '',    // 전체 평결 브랜드 필터 (0건 빈 상태 테스트용)
    wowOnly: false,    // 주간 급변(±ANOM위 이상) 브랜드만 보기
    wowQuery: '',      // 주간 급변 탭 전역 필터
    blindPick: null,   // 블라인드 테스트에서 고른 답변의 model_id
    blindOrder: null,  // 섞인 답변 순서(model_id 배열)
    blindCat: null,    // blindOrder가 만들어진 카테고리 key
    blindSeed: 0,      // 다시 하기용 시드
  };

  const SEAT_NUM = ['①', '②', '③', '④', '⑤', '⑥'];
  const ANOM = 5;            // 주간 급변 감지 기준: 전주 대비 공식 순위 ±5위 이상
  const SLOW_MS = 1200;      // 이보다 늦으면 로딩 배너 표시
  const FETCH_TIMEOUT_MS = 8000; // AbortController 타임아웃

  // 로딩 중에는 데이터를 기다리는 동안 배너가 뜨고, 실패하면 오류 배너 + 다시 불러오기
  let loadTimer = null;
  let loadAbort = null;
  let loadInFlight = false;

  /* ------------------------------ 계산 ------------------------------ */
  function badgeOf(shareGap) {
    if (Math.abs(shareGap) < 1.5) return { label: '만장일치', cls: 'badge-unanimous' };
    if (shareGap >= 4) return { label: '국산파 픽', cls: 'badge-naver' };
    if (shareGap <= -4) return { label: '글로벌파 픽', cls: 'badge-global' };
    return { label: '접전', cls: 'badge-close' };
  }

  function buildStats(cat) {
    const naverS = SURF.filter((s) => s.group === 'naver');
    const globalS = SURF.filter((s) => s.group === 'global');
    const wN = sum(naverS.map((s) => s.weight)) || 1;
    const wG = sum(globalS.map((s) => s.weight)) || 1;

    const rankById = {};
    (cat.rankings || []).forEach((rk) => { rankById[rk.id] = rk; });

    const rows = cat.matrix.rows.map((row) => {
      const rates = {};
      const counts = {};
      let maxRate = 0;
      for (const s of SURF) {
        const cell = row.cells[s.model_id] || { mentions: 0, trials: 0 };
        const r = cell.trials > 0 ? cell.mentions / cell.trials : 0;
        rates[s.model_id] = r;
        counts[s.model_id] = { mentions: cell.mentions, trials: cell.trials };
      }
      let nRate = 0, gRate = 0;
      for (const s of naverS) nRate += rates[s.model_id] * s.weight / wN;
      for (const s of globalS) gRate += rates[s.model_id] * s.weight / wG;
      const rk = rankById[row.id];
      const prevRank = rk && rk.previous_rank != null ? rk.previous_rank : null;
      const officialRank = row.rank;
      const rankDelta = (prevRank != null && officialRank != null) ? (prevRank - officialRank) : null; // +면 상승(전주보다 순위 숫자가 작아짐)
      return {
        id: row.id, slug: row.slug, name: row.name, officialRank,
        prevRank, rankDelta,
        rates, counts, nRate, gRate, bal: (nRate + gRate) / 2,
        mentions: (row.total && row.total.mentions) || 0,
        trials: (row.total && row.total.trials) || 0,
      };
    });

    const sumN = sum(rows.map((r) => r.nRate)) || 1e-9;
    const sumG = sum(rows.map((r) => r.gRate)) || 1e-9;
    let maxRate = 0;
    rows.forEach((r) => {
      r.shareGap = (r.nRate / sumN - r.gRate / sumG) * 100;   // 진영 내 점유율 격차(%p)
      r.badge = badgeOf(r.shareGap);
      for (const s of SURF) maxRate = Math.max(maxRate, r.rates[s.model_id]);
    });

    const byOfficial = (x, y) => (x.officialRank == null ? 999 : x.officialRank) - (y.officialRank == null ? 999 : y.officialRank);
    const balSorted = [...rows].sort((x, y) => (y.bal - x.bal) || byOfficial(x, y));
    balSorted.forEach((r, i) => { r.balRank = i + 1; });
    const nSorted = [...rows].sort((x, y) => (y.nRate - x.nRate) || byOfficial(x, y));
    nSorted.forEach((r, i) => { r.nRank = i + 1; });
    const gSorted = [...rows].sort((x, y) => (y.gRate - x.gRate) || byOfficial(x, y));
    gSorted.forEach((r, i) => { r.gRank = i + 1; });

    // 만장일치 지수: 6명 각각이 뽑은 Top 5가 전체(균형) Top 5와 얼마나 겹치는가 (0~100)
    const top5bal = new Set(balSorted.slice(0, 5).map((r) => r.id));
    let overlap = 0;
    for (const s of SURF) {
      const sTop = [...rows].sort((x, y) => (y.rates[s.model_id] - x.rates[s.model_id]) || byOfficial(x, y)).slice(0, 5);
      overlap += sTop.filter((r) => top5bal.has(r.id)).length;
    }
    const consensus = (100 * overlap) / (SURF.length * 5);

    // 분열 지수: 균형 Top 5 브랜드의 네이버 진영 vs 글로벌 진영 지지율 평균 격차 (%p)
    const split = (100 * sum(balSorted.slice(0, 5).map((r) => Math.abs(r.nRate - r.gRate)))) / 5;

    return {
      rows, balSorted, nSorted, gSorted, consensus, split, maxRate,
      nTop: nSorted[0], gTop: gSorted[0], balTop: balSorted[0],
      officialTop: cat.rankings[0] || null,
    };
  }

  // 슬라이더 가중치 적용: wRate = λ·nRate + (1−λ)·gRate
  function applyWeights(st, wPct) {
    const lam = wPct / 100;
    st.rows.forEach((r) => { r.wRate = lam * r.nRate + (1 - lam) * r.gRate; });
    const byOfficial = (x, y) => (x.officialRank == null ? 999 : x.officialRank) - (y.officialRank == null ? 999 : y.officialRank);
    const sorted = [...st.rows].sort((x, y) => (y.wRate - x.wRate) || byOfficial(x, y));
    sorted.forEach((r, i) => { r.wRank = i + 1; });
    return sorted;
  }

  function votesFor(A, B) {
    return SURF.map((s, i) => {
      const ra = A.rates[s.model_id], rb = B.rates[s.model_id];
      return {
        seat: i + 1, surface: s, a: ra, b: rb,
        vote: ra > rb ? 'A' : (rb > ra ? 'B' : 'tie'),
      };
    });
  }

  function judgeVs(A, B, votes) {
    const vA = votes.filter((v) => v.vote === 'A').length;
    const vB = votes.filter((v) => v.vote === 'B').length;
    const ties = votes.length - vA - vB;
    const nv = votes.filter((v) => v.surface.group === 'naver');
    const gv = votes.filter((v) => v.surface.group === 'global');
    const nA = nv.filter((v) => v.vote === 'A').length, nB = nv.filter((v) => v.vote === 'B').length;
    const gA = gv.filter((v) => v.vote === 'A').length, gB = gv.filter((v) => v.vote === 'B').length;

    let badge, tone, headline, desc, kind;
    if (vA === votes.length || vB === votes.length) {
      const win = vA === votes.length ? A : B, winV = Math.max(vA, vB);
      kind = 'unanimous'; badge = '만장일치 승 🏆'; tone = 'tone-gold';
      headline = `${win.name} ${winV} : 0 만장일치 승`;
      desc = `6명의 배심원 전원이 ${win.name}의 손을 들었습니다. 네이버 AI도 글로벌 AI도 이견이 없습니다.`;
    } else if ((nA === nv.length && gB === gv.length && nB + gA === 0 && ties === 0) ||
               (nB === nv.length && gA === gv.length && nA + gB === 0 && ties === 0)) {
      const nSide = nA >= nB ? A : B, gSide = gA >= gB ? A : B;
      kind = 'clash'; badge = '국산 AI vs 글로벌 AI 정면 충돌 ⚡'; tone = 'tone-red';
      headline = `네이버 AI는 ${nSide.name}, 글로벌 AI는 ${gSide.name}`;
      desc = `국산 AI ${nv.length}명은 ${nSide.name}, 글로벌 AI ${gv.length}명은 ${josa.eul(gSide.name)} 지지해 배심원단이 두 진영으로 정확히 갈렸습니다. 아래 배심원 구성 슬라이더로 최종 평결을 정해 보세요.`;
    } else if (vA === vB) {
      kind = 'tie'; badge = '박빙 접전 ⚖️'; tone = 'tone-blue';
      headline = `${vA} : ${vB} 팽팽한 접전`;
      desc = `표심은 ${vA} 대 ${vB}로 팽팽합니다${ties ? ` (${ties}명 보류)` : ''}. 지금은 배심원 가중치에 따라 승자가 갈립니다.`;
    } else {
      const win = vA > vB ? A : B, winV = Math.max(vA, vB), loseV = Math.min(vA, vB);
      const diff = winV - loseV;
      if (diff <= 2) { kind = 'close'; badge = '박빙 접전 ⚖️'; tone = 'tone-blue'; }
      else { kind = 'majority'; badge = '다수결 승 ⚖️'; tone = ''; }
      headline = `${win.name} ${winV} : ${loseV} ${diff <= 2 ? '간신히 앞섬' : '우세'}`;
      desc = `6명의 배심원 중 ${winV}명이 ${josa.eul(win.name)} 지지했습니다${ties ? ` (${ties}명은 무승부)` : ''}. 네이버 AI 진영은 ${nA} : ${nB}, 글로벌 AI 진영은 ${gA} : ${gB}입니다.`;
    }
    return { badge, tone, headline, desc, kind, vA, vB, ties, nA, nB, gA, gB };
  }

  function judgeCat(st, wsorted, wPct) {
    const wTop = wsorted[0], nTop = st.nTop, gTop = st.gTop;
    if (nTop.id === gTop.id) {
      if (wTop.id === nTop.id) {
        return {
          badge: '만장일치 1위 🏆', tone: 'tone-gold', kind: 'unanimous',
          headline: `${wTop.name} — 6인 배심원 만장일치 1위`,
          desc: `네이버 AI 진영 1위와 글로벌 AI 진영 1위가 모두 ${wTop.name}입니다. 지금 배심원 구성에서도 1위입니다.`,
        };
      }
      return {
        badge: '가중치로 1위 역전 ⚖️', tone: 'tone-blue', kind: 'flip',
        headline: `${wTop.name} — 가중치로 1위 역전`,
        desc: `네이버·글로벌 진영의 공통 1위는 ${josa.jiman(nTop.name)} 현재 구성(네이버 AI ${wPct}%)에서는 ${josa.i(wTop.name)} 1위로 올라섭니다.`,
      };
    }
    if (wTop.id === nTop.id) {
      return {
        badge: '국산파 픽 🧭', tone: 'tone-green', kind: 'naver',
        headline: `${wTop.name} — 국산파 픽 1위`,
        desc: `네이버 AI 진영은 ${josa.eul(nTop.name)} 1위로, 글로벌 AI 진영은 ${josa.eul(gTop.name)} 1위로 꼽았습니다. 현재 구성(네이버 AI ${wPct}%)에서는 ${josa.i(wTop.name)} 1위입니다.`,
      };
    }
    if (wTop.id === gTop.id) {
      return {
        badge: '글로벌파 픽 🌐', tone: 'tone-blue', kind: 'global',
        headline: `${wTop.name} — 글로벌파 픽 1위`,
        desc: `네이버 AI 진영은 ${josa.eul(nTop.name)} 1위로, 글로벌 AI 진영은 ${josa.eul(gTop.name)} 1위로 꼽았습니다. 현재 구성(네이버 AI ${wPct}%)에서는 ${josa.i(wTop.name)} 1위입니다.`,
      };
    }
    return {
      badge: '접전 ⚖️', tone: 'tone-gold', kind: 'close',
      headline: `${wTop.name} — 접전 끝 1위`,
      desc: `네이버 AI 진영 1위는 ${nTop.name}, 글로벌 AI 진영 1위는 ${gTop.name}. 현재 구성에서는 제3의 ${josa.i(wTop.name)} 1위로 올라섭니다.`,
    };
  }

  /* ------------------------------ 출처 에코 감사 (Citation Echo & Independence Audit) ------------------------------ */
  // 화면에 실린 6개 AI 원문 응답(witness.responses)의 citations를 도메인 단위로 집계.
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

  /* ------------------------------ 블라인드 근거 판결 (Blind Witness Test) ------------------------------ */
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
      // 괄호 안은 라틴·숫자가 있는 고유명일 때만 가림 (예: “힐스 (Hill's)”의 Hill's) — “(할인형)” 같은 일반어는 가리지 않는다
      const m = t.match(/\(([^)]+)\)/);
      if (m && /[A-Za-z0-9]/.test(m[1]) && m[1].trim().length >= 2) set.add(m[1].trim());
      // 발췌문이 이름을 줄여 쓴 경우(예: “삼성 iD SELECT ALL 카드” → “삼성 iD SELECT ALL”, “롯데카드 LOCA LIKIT 1.5” → “롯데 LOCA LIKIT 1.5”)
      for (const base of [t, noParen]) {
        if (base.includes('카드')) {
          const bare = base.replace(/\s*카드/g, '').replace(/\s+/g, ' ').trim();
          if (bare.length >= 2 && bare !== base) set.add(bare);
        }
      }
      // 한글 접두 브랜드명 + 라틴 제품명이 섞인 경우 접두 브랜드(예: “KB국민 WE:SH All 카드”의 “KB국민”, “삼성 iD SIMPLE”의 “삼성”)도 가림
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

  function ensureAB() {
    const cat = CATMAP[state.cat];
    if (!cat) return;
    const st = STATS[state.cat];
    const ordered = [...st.rows].sort((x, y) => (x.officialRank == null ? 999 : x.officialRank) - (y.officialRank == null ? 999 : y.officialRank));
    let a = ordered.find((r) => r.slug === state.a);
    let b = ordered.find((r) => r.slug === state.b);
    if (!a) a = ordered[0];
    if (!b || (a && b.slug === a.slug)) b = ordered.find((r) => r.slug !== a.slug) || ordered[1] || ordered[0];
    state.a = a ? a.slug : null;
    state.b = b ? b.slug : null;
  }

  /* ------------------------------ 공통 렌더 ------------------------------ */
  function renderHero() {
    const ids = new Set();
    CATS.forEach((c) => c.rankings.forEach((r) => ids.add(r.id)));
    $('#heroStats').innerHTML =
      `<span class="stat-pill"><b>${CATS.length}</b>개 카테고리</span>` +
      `<span class="stat-pill"><b>${ids.size}</b>개 브랜드</span>` +
      `<span class="stat-pill"><b>6</b>명 배심원 <small>네이버 2 · 글로벌 4</small></span>` +
      `<span class="stat-pill">GenRank 주간 <b>${esc(DATA.week_start)}</b></span>` +
      `<span class="stat-pill">방법론 <b>${esc(DATA.methodology_version)}</b></span>`;
    $('#footerMeta').textContent = `데이터 생성 ${DATA.generated_at} · GenRank API v2 · 주간 ${DATA.week_start} (이전 주 ${DATA.previous_week || '-'}) · 원본 data/jury_data.json`;
  }

  function renderPresets() {
    const top = CATS.slice(0, 10);
    $('#presetChips').innerHTML = top.map((c) =>
      `<button type="button" class="pchip" data-cat="${esc(c.key)}">${esc(c.short)}</button>`).join('');
  }

  function renderCatSelect() {
    const groups = [];
    const map = {};
    CATS.forEach((c) => {
      if (!map[c.group]) { map[c.group] = []; groups.push(c.group); }
      map[c.group].push(c);
    });
    $('#catSelect').innerHTML = groups.map((g) =>
      `<optgroup label="${esc(g)}">${map[g].map((c) => `<option value="${esc(c.key)}">${esc(c.short === c.name ? c.name : c.short + ' — ' + c.name)}</option>`).join('')}</optgroup>`).join('');
  }

  function syncSetup(cat, st) {
    $$('#presetChips .pchip').forEach((el) => el.classList.toggle('is-active', el.dataset.cat === state.cat));
    $('#catSelect').value = state.cat;
    $('#modeVs').classList.toggle('is-active', state.mode === 'vs');
    $('#modeAll').classList.toggle('is-active', state.mode === 'all');
    $('#vsPicker').classList.toggle('is-off', state.mode !== 'vs');

    // 브랜드 셀렉트
    const opts = [...st.rows].sort((x, y) => (x.officialRank == null ? 999 : x.officialRank) - (y.officialRank == null ? 999 : y.officialRank))
      .map((r) => `<option value="${esc(r.slug)}">${r.officialRank ? r.officialRank + '위 · ' : ''}${esc(r.name)}</option>`).join('');
    const selA = $('#brandA'), selB = $('#brandB');
    if (selA.dataset.cat !== state.cat) {
      selA.innerHTML = opts; selB.innerHTML = opts;
      selA.dataset.cat = state.cat; selB.dataset.cat = state.cat;
    }
    selA.value = state.a; selB.value = state.b;

    // 가중치 슬라이더
    $('#weightSlider').value = String(state.w);
    const w = state.w;
    const diffTxt = w === 50 ? '두 진영 동일 비중' : (w > 50 ? `네이버 진영에 ${w - 50}%p 더 무게` : `글로벌 진영에 ${50 - w}%p 더 무게`);
    $('#weightReadout').innerHTML = `<span class="rw-naver">네이버 AI 2명 <b>${w}%</b></span> · <span class="rw-global">글로벌 AI 4명 <b>${100 - w}%</b></span> — ${esc(diffTxt)}`;
    $$('.weight-presets .chip').forEach((el) => el.classList.toggle('is-active', Number(el.dataset.w) === w));
  }

  function renderCaseHead(cat) {
    $('#caseHead').innerHTML =
      `<span class="case-no">사건번호 GEN-W${esc((DATA.week_start || '').slice(5).replace('-', ''))} · ${esc(cat.group)}</span>` +
      `<span>GenRank 주간 ${esc(DATA.week_start)}</span><span class="case-dot">·</span>` +
      `<span>방법론 ${esc(DATA.methodology_version)}</span><span class="case-dot">·</span>` +
      `<span>배심원 6명 (네이버 AI 2 · 글로벌 AI 4)</span>` +
      `<a href="https://www.genrank.com/ko-kr/c/${encodeURIComponent(cat.key)}" target="_blank" rel="noopener">GenRank에서 이 카테고리 원본 보기 ↗</a>`;
  }

  /* ------------------------------ A vs B ------------------------------ */
  function renderStageVs(cat, st, wsorted) {
    const A = st.rows.find((r) => r.slug === state.a), B = st.rows.find((r) => r.slug === state.b);
    if (!A || !B) return;
    const votes = votesFor(A, B);
    const v = judgeVs(A, B, votes);
    const wA = A.wRate, wB = B.wRate;
    const shareA = (wA + wB) > 0 ? (wA / (wA + wB)) * 100 : 50;
    const wLead = Math.abs(wA - wB) < 1e-9 ? null : (wA > wB ? A : B);
    const gapPP = Math.abs(wA - wB) * 100;
    const voteLead = v.vA > v.vB ? A : (v.vB > v.vA ? B : null);
    const flipped = wLead && voteLead && wLead.slug !== voteLead.slug;
    const maxRate = Math.max(...votes.map((x) => Math.max(x.a, x.b)), 0.05);
    const campW = { naver: sum(SURF.filter((s) => s.group === 'naver').map((s) => s.weight)), global: sum(SURF.filter((s) => s.group === 'global').map((s) => s.weight)) };
    const wowTxt = (r) => {
      if (r.rankDelta == null) return '';
      if (r.rankDelta === 0) return ` · 전주 ${r.prevRank}위 유지`;
      const big = Math.abs(r.rankDelta) >= ANOM;
      return ` · 전주 ${r.prevRank}위 → ${big ? '📡 ' : ''}${r.rankDelta > 0 ? '▲' + r.rankDelta + ' 상승' : '▼' + (-r.rankDelta) + ' 하락'}`;
    };

    const jurorCards = votes.map((vt) => {
      const s = vt.surface;
      const within = s.weight / (campW[s.group] || 1);
      const voteTxt = vt.vote === 'A' ? 'A' : (vt.vote === 'B' ? 'B' : '무');
      return `<div class="juror ${s.group === 'naver' ? 'grp-naver' : 'grp-global'}">
        <div class="juror-seat"><i>${vt.seat}</i> 배심원 ${vt.seat}${SEAT_NUM[vt.seat - 1] === '①' ? ' · 좌장' : ''}</div>
        <div class="juror-name">${esc(s.short)}</div>
        <span class="juror-grp ${s.group === 'naver' ? 'grp-naver' : 'grp-global'}">${s.group === 'naver' ? '네이버 AI' : '글로벌 AI'} · ${esc(s.provider || '')}</span>
        <div class="juror-bars">
          <div class="jb is-a" title="A ${esc(A.name)} 언급률 ${pct1(vt.a)}%"><b>A</b><div class="track"><i style="width:${clamp(vt.a / maxRate * 100, 2, 100).toFixed(1)}%"></i></div></div>
          <div class="jb is-b" title="B ${esc(B.name)} 언급률 ${pct1(vt.b)}%"><b>B</b><div class="track"><i style="width:${clamp(vt.b / maxRate * 100, 2, 100).toFixed(1)}%"></i></div></div>
        </div>
        <div class="juror-vote v-${vt.vote}">${vt.vote === 'tie' ? '무승부' : vt.vote + ' 지지'}</div>
        <div class="juror-w">${pct1(vt.a)}% vs ${pct1(vt.b)}% · 진영 내 ${Math.round(within * 100)}%</div>
      </div>`;
    }).join('');

    const aWinCls = wLead && wLead.slug === A.slug ? ' is-winner' : '';
    const bWinCls = wLead && wLead.slug === B.slug ? ' is-winner' : '';
    const notes = [];
    if (wLead) notes.push(`현재 구성(네이버 AI ${state.w}% · 글로벌 AI ${100 - state.w}%)에서는 <b>${esc(wLead.name)}</b>${hasBatchim(wLead.name) ? '이' : '가'} <b>${gapPP.toFixed(1)}%p</b> 앞섭니다.`);
    else notes.push(`현재 구성에서는 <b>두 브랜드의 가중 지지율이 같습니다.</b>`);
    if (flipped) notes.push(`⚡ 배심원 표심은 ${esc(voteLead.name)} 쪽이었지만, 가중치를 ${state.w > 50 ? '네이버 쪽으로' : '글로벌 쪽으로'} 기울이자 최종 평결이 <b>${esc(wLead.name)}</b>${(hasBatchim(wLead.name) && !lastBatchimIsRieul(wLead.name)) ? '으로' : '로'} 뒤집혔습니다.`);

    $('#stage').innerHTML = `
      <div class="verdict-card card">
        <div class="vc-top">
          <span class="vc-badge ${v.tone}">${v.badge}</span>
          <span class="vc-case">${esc(cat.short)} · ${esc(A.name)} vs ${esc(B.name)}</span>
        </div>
        <h2 class="vc-title">${esc(v.headline)}</h2>
        <p class="vc-desc">${esc(v.desc)}</p>

        <div class="vs-duel">
          <div class="duel-side${aWinCls}">
            <div class="duel-tag">A 후보</div>
            <div class="duel-name">${esc(A.name)}</div>
            <div class="duel-camp">GenRank 공식 ${A.officialRank}위 · 전체 언급 ${A.mentions}/${A.trials}${esc(wowTxt(A))}</div>
            <div class="duel-rate">${pct1(wA)}<small>% 가중 지지율</small></div>
            <div class="duel-bar"><i style="width:${clamp(shareA, 2, 100).toFixed(1)}%"></i></div>
            <div class="duel-votes">배심원 ${v.vA}표 · 네이버 ${v.nA} · 글로벌 ${v.gA}</div>
          </div>
          <div class="duel-mid">
            <div class="duel-rounds">${v.vA} : ${v.vB}<small>배심원 표</small></div>
          </div>
          <div class="duel-side${bWinCls}">
            <div class="duel-tag">B 후보</div>
            <div class="duel-name">${esc(B.name)}</div>
            <div class="duel-camp">GenRank 공식 ${B.officialRank}위 · 전체 언급 ${B.mentions}/${B.trials}${esc(wowTxt(B))}</div>
            <div class="duel-rate">${pct1(wB)}<small>% 가중 지지율</small></div>
            <div class="duel-bar"><i style="width:${clamp(100 - shareA, 2, 100).toFixed(1)}%"></i></div>
            <div class="duel-votes">배심원 ${v.vB}표 · 네이버 ${v.nB} · 글로벌 ${v.gB}</div>
          </div>
        </div>

        <div class="jury-bench">
          <div class="jury-bench-head">
            <h3>⚖️ 6인 배심원석</h3>
            <span>각 배심원이 4주간 이 카테고리 질문에 답하며 더 많이 언급한 쪽에 한 표 · 막대 = 그 AI의 언급률(mentions/trials)</span>
          </div>
          <div class="jury-grid">${jurorCards}</div>
          <div class="camp-tally">
            <div class="camp-box"><b class="cb-naver">네이버 AI 진영 (2명)</b><span>${esc(A.name)} ${v.nA} : ${v.nB} ${esc(B.name)}</span></div>
            <div class="camp-box"><b class="cb-global">글로벌 AI 진영 (4명)</b><span>${esc(A.name)} ${v.gA} : ${v.gB} ${esc(B.name)}</span></div>
          </div>
        </div>

        <div class="weighted-strip">
          <div class="ws-title"><b>가중 평결 — 내 배심원 구성</b><span>네이버 AI ${state.w}% · 글로벌 AI ${100 - state.w}%</span></div>
          <div class="ws-bar"><span class="ws-a" style="width:${clamp(shareA, 1, 99).toFixed(1)}%"></span><span class="ws-b" style="width:${clamp(100 - shareA, 1, 99).toFixed(1)}%"></span></div>
          <div class="ws-legend"><span class="ws-l-a">A ${esc(A.name)} ${pct1(wA)}%</span><span class="ws-l-b">${esc(B.name)} B ${pct1(wB)}%</span></div>
          <div class="ws-note${flipped ? ' flip' : ''}">${notes.join(' ')}</div>
        </div>

        <div class="vc-actions">
          <button type="button" class="btn btn-gold" id="btnPng">🖼️ 판결서 카드 PNG 저장</button>
          <button type="button" class="btn btn-ghost" id="btnCopy">🔗 링크 복사</button>
          <button type="button" class="btn btn-ghost" id="btnSwap">🔄 A ↔ B 바꾸기</button>
        </div>
      </div>`;
  }

  /* ------------------------------ 카테고리 전체 평결 ------------------------------ */
  function brandRowHtml(r, wTop, maxW, maxRate) {
    const delta = r.officialRank == null ? null : (r.officialRank - r.wRank);
    const deltaHtml = delta == null ? '' : (delta > 0 ? `<span class="delta up" title="가중 순위가 공식 순위보다 ${delta}계단 높음">▲${delta}</span>` : (delta < 0 ? `<span class="delta down" title="가중 순위가 공식 순위보다 ${-delta}계단 낮음">▼${-delta}</span>` : `<span class="delta same">–</span>`));
    const isAnom = r.rankDelta != null && Math.abs(r.rankDelta) >= ANOM;
    const wowBadge = isAnom ? (r.rankDelta > 0 ? `<span class="badge badge-spike" title="전주 ${r.prevRank}위 → 이번 주 ${r.officialRank}위">📡 급등 ▲${r.rankDelta}</span>` : `<span class="badge badge-drop" title="전주 ${r.prevRank}위 → 이번 주 ${r.officialRank}위">📡 급락 ▼${-r.rankDelta}</span>`) : '';
    const wowMeta = r.prevRank == null ? '' : `<span class="wow-meta">전주 <b>${r.prevRank}위</b> → 이번 주 <b>${r.officialRank}위</b>${isAnom ? ' 📡' : ''}</span>`;
    const heat = SURF.map((s) => {
      const rate = r.rates[s.model_id];
      const norm = clamp(rate / maxRate, 0, 1);
      const alpha = 0.08 + norm * 0.78;
      const col = alpha > 0.52 ? '#fff' : 'rgba(20,33,61,.85)';
      const cnt = r.counts[s.model_id] || { mentions: 0, trials: 0 };
      return `<span class="heat-cell ${s.group === 'naver' ? 'is-naver' : 'is-global'}" style="background:rgba(20,33,61,${alpha.toFixed(2)});color:${col}" title="${esc(s.short)} (${s.group === 'naver' ? '네이버 AI' : '글로벌 AI'}) · ${cnt.mentions}/${cnt.trials}회 언급 · ${pct1(rate)}%">${pct0(rate)}</span>`;
    }).join('');
    return `<div class="brand-row${r.wRank === 1 ? ' is-top' : ''}${isAnom ? ' is-anom' : ''}" data-row="${esc(r.slug)}">
      <div class="br-rank">${r.wRank}${deltaHtml}</div>
      <div class="br-main">
        <div class="br-name-line"><span class="br-name">${esc(r.name)}</span><span class="badge ${r.badge.cls}">${r.badge.label}</span>${wowBadge}<span class="br-official">공식 ${r.officialRank == null ? '-' : r.officialRank + '위'}</span></div>
        <div class="br-meta"><span>가중 지지율 <b>${pct1(r.wRate)}%</b></span><span>네이버 진영 <b>${pct1(r.nRate)}%</b></span><span>글로벌 진영 <b>${pct1(r.gRate)}%</b></span><span>전체 언급 <b>${r.mentions}/${r.trials}</b></span>${wowMeta}</div>
        <div class="br-bar"><i style="width:${clamp(r.wRate / maxW * 100, 2, 100).toFixed(1)}%"></i></div>
        <div class="br-heat" aria-label="배심원 6명 언급률">${heat}</div>
      </div>
      <div class="br-vs">
        <button type="button" class="btn btn-ghost btn-sm br-vs-btn" data-slug="${esc(r.slug)}" title="${esc(r.name)} vs 현재 1위 ${esc(wTop.name)}">⚔️ 1위와 대결</button>
      </div>
    </div>`;
  }

  function filteredBrandRows(wsorted) {
    const q = state.brandQuery.trim().toLowerCase();
    return wsorted.filter((r) => {
      if (state.wowOnly && !(r.rankDelta != null && Math.abs(r.rankDelta) >= ANOM)) return false;
      if (q && !(String(r.name).toLowerCase().includes(q) || String(r.slug).toLowerCase().includes(q))) return false;
      return true;
    });
  }

  function renderBrandList() {
    const el = $('#brandList'); if (!el) return;
    const st = STATS[state.cat];
    const wsorted = applyWeights(st, state.w);
    const list = filteredBrandRows(wsorted);
    const countEl = $('#brandCount');
    if (countEl) countEl.textContent = `표시 ${list.length} / ${wsorted.length}개`;
    const toggle = $('#wowOnly');
    if (toggle) { toggle.checked = state.wowOnly; const lab = toggle.closest('.wow-toggle'); if (lab) lab.classList.toggle('is-on', state.wowOnly); }
    if (!list.length) {
      const parts = [];
      if (state.wowOnly) parts.push(`이번 주 ±${ANOM}위 이상 급변한 브랜드만 보고 있습니다.`);
      if (state.brandQuery.trim()) parts.push(`검색어 “${state.brandQuery.trim()}”와 일치하는 브랜드가 이 카테고리 상위 15개에 없습니다.`);
      el.innerHTML = `<div class="empty-state" id="brandEmpty" role="status">
        <span class="es-icon" aria-hidden="true">🔍</span>
        <b>조건에 맞는 브랜드가 없습니다. (0건)</b>
        <p>${esc(parts.join(' '))}</p>
        <div class="es-actions"><button type="button" class="btn btn-gold btn-sm" id="btnResetFilter">↺ 필터 초기화</button></div>
      </div>`;
      return;
    }
    const maxW = Math.max(...wsorted.map((r) => r.wRate), 1e-9);
    const maxRate = Math.max(st.maxRate, 1e-9);
    el.innerHTML = list.map((r) => brandRowHtml(r, wsorted[0], maxW, maxRate)).join('');
  }

  function renderStageAll(cat, st, wsorted) {
    const v = judgeCat(st, wsorted, state.w);
    const wTop = wsorted[0];
    const off = st.officialTop;
    const legend = SURF.map((s) => `<span title="${esc(s.name)}">${esc(s.short)}</span>`).join(' · ');
    const ups = st.rows.filter((r) => r.rankDelta != null && r.rankDelta >= ANOM).sort((a, b) => b.rankDelta - a.rankDelta);
    const downs = st.rows.filter((r) => r.rankDelta != null && r.rankDelta <= -ANOM).sort((a, b) => a.rankDelta - b.rankDelta);
    const chip = (r) => `<button type="button" class="wow-chip ${r.rankDelta > 0 ? 'up' : 'down'}" data-wow-chip="${esc(r.name)}" title="${esc(r.name)}만 보도록 필터"><span>${esc(r.name)}</span><span class="wc-d">${r.rankDelta > 0 ? '▲' + r.rankDelta : '▼' + (-r.rankDelta)}</span><small>${r.prevRank}→${r.officialRank}위</small></button>`;
    const radar = `<div class="wow-radar" id="wowRadar">
      <div class="wow-head">
        <h3>📡 주간 급변 감지기 <small>WoW ANOMALY RADAR</small></h3>
        <span>지난 주 ${esc(DATA.previous_week || '-')} → 이번 주 ${esc(DATA.week_start)} · GenRank 공식 순위 기준 · ±${ANOM}위 이상</span>
      </div>
      <div class="wow-cols">
        <div class="wow-col wow-up"><b>▲ 급등 ${ups.length}개</b>${ups.length ? `<div class="wow-chips">${ups.map(chip).join('')}</div>` : `<div class="wow-none">이번 주 ±${ANOM}위 이상 급등한 브랜드가 없습니다.</div>`}</div>
        <div class="wow-col wow-down"><b>▼ 급락 ${downs.length}개</b>${downs.length ? `<div class="wow-chips">${downs.map(chip).join('')}</div>` : `<div class="wow-none">이번 주 ±${ANOM}위 이상 급락한 브랜드가 없습니다.</div>`}</div>
      </div>
      <p class="wow-notes">전주 순위(previous_rank)와 이번 주 공식 순위(rank)를 비교한 값입니다. 갑자기 튀어오른 브랜드는 그 주에 바이럴·캠페인·신제품 이슈로 언급이 일시적으로 몰렸을 수 있으니, 결제하거나 리뷰에 쓰기 전에 4주 언급률(배심원 히트맵)과 원문 출처를 함께 확인하세요.</p>
      <div class="brand-filter-bar">
        <label class="sr-only" for="brandFilter">브랜드 필터</label>
        <input id="brandFilter" type="search" placeholder="브랜드 필터 — 예: 신한, 메가" value="${esc(state.brandQuery)}" autocomplete="off">
        <label class="wow-toggle ${state.wowOnly ? 'is-on' : ''}"><input type="checkbox" id="wowOnly" ${state.wowOnly ? 'checked' : ''}> 📡 급변 브랜드만 보기</label>
        <span class="bf-count" id="brandCount" aria-live="polite"></span>
      </div>
    </div>`;

    $('#stage').innerHTML = `
      <div class="verdict-card card">
        <div class="vc-top">
          <span class="vc-badge ${v.tone}">${v.badge}</span>
          <span class="vc-case">${esc(cat.short)} · 전체 평결 · 상위 15개 브랜드</span>
        </div>
        <h2 class="vc-title">${esc(v.headline)}</h2>
        <p class="vc-desc">${esc(v.desc)}</p>

        <div class="cat-stats">
          <div class="cs-box is-gold">
            <div class="cs-k">만장일치 지수</div>
            <div class="cs-v">${st.consensus.toFixed(0)}<small>%</small></div>
            <div class="cs-s">6명의 AI가 각자 뽑은 Top 5가 전체 Top 5와 겹치는 정도</div>
          </div>
          <div class="cs-box">
            <div class="cs-k">분열 지수</div>
            <div class="cs-v">${st.split.toFixed(1)}<small>%p</small></div>
            <div class="cs-s">Top 5 브랜드의 네이버 AI vs 글로벌 AI 지지율 평균 격차</div>
          </div>
          <div class="cs-box">
            <div class="cs-k">GenRank 공식 1위</div>
            <div class="cs-v" style="font-size:1.15rem;line-height:1.25">${esc(off ? off.name : '-')}</div>
            <div class="cs-s">항목별 원점수 기반 공식 주간 순위 (${esc(DATA.week_start)})</div>
          </div>
          <div class="cs-box">
            <div class="cs-k">내 구성 가중 1위</div>
            <div class="cs-v" style="font-size:1.15rem;line-height:1.25">${esc(wTop.name)}</div>
            <div class="cs-s">네이버 AI ${state.w}% · 글로벌 AI ${100 - state.w}% 기준 재계산</div>
          </div>
        </div>

        ${radar}

        <div class="jury-bench">
          <div class="jury-bench-head">
            <h3>🏛️ 브랜드 평결표 — 가중 순위 1~15위</h3>
            <span>막대 = 가중 지지율 · 6칸 = 배심원별 언급률(%) [${legend}]</span>
          </div>
          <div class="brand-list" id="brandList"></div>
        </div>

        <div class="vc-actions">
          <button type="button" class="btn btn-gold" id="btnPng">🖼️ 판결서 카드 PNG 저장</button>
          <button type="button" class="btn btn-ghost" id="btnCopy">🔗 링크 복사</button>
          <button type="button" class="btn btn-ghost" id="btnGotoAudit">🔎 출처 감사 보기</button>
        </div>
      </div>`;
    renderBrandList();
  }

  /* ------------------------------ 배심원 발언록 ------------------------------ */
  function renderWitness(cat) {
    const w = cat.witness;
    if (!w) {
      $('#witness').innerHTML = `<div class="w-head"><h2>🎙️ 배심원 발언록</h2><span>실제 질문과 6개 AI 원문 응답 발췌</span></div>
        <div class="witness-empty">이 카테고리의 발언록(원문 응답·인용 출처)은 준비되어 있지 않아 출처 감사·블라인드 판결도 제공되지 않습니다. 인기 결정 주제 10곳(외식 프랜차이즈, 영상 스트리밍, 신용카드, 쇼핑·오픈마켓, 은행, 스터디카페, 카페·베이커리, 고양이 사료·간식, 커피, 호텔·숙박)에서 제공됩니다. <button type="button" class="btn btn-ghost btn-sm" data-goto-audit>🔎 감사 가능한 주제 보기 →</button></div>`;
      return;
    }
    const echo = buildEcho(cat);
    const echoByModel = {};
    if (echo) echo.perAI.forEach((x) => { echoByModel[x.surface.model_id] = x; });
    const byModel = {};
    (w.responses || []).forEach((r) => { byModel[r.model_id] = r; });
    const cards = SURF.map((s) => {
      const r = byModel[s.model_id];
      const grp = s.group === 'naver' ? 'grp-naver' : 'grp-global';
      if (!r || r.status !== 'ok' || !r.excerpt) {
        return `<div class="w-card ${grp}"><div class="w-card-head"><span class="w-card-name">${esc(s.short)}</span><span class="w-card-model">${esc(s.name)}</span></div><div class="w-noresp">이 질문에 대한 응답이 없습니다.</div></div>`;
      }
      const seen = new Set();
      const uniqCits = [];
      for (const c of (r.citations || [])) {
        if (!c.domain || seen.has(c.domain)) continue;
        seen.add(c.domain); uniqCits.push(c);
        if (uniqCits.length >= 3) break;
      }
      const cits = uniqCits.map((c) =>
        `<a class="w-cit" href="${esc(c.url)}" target="_blank" rel="noopener" title="${esc(c.title || c.domain)}">${esc(c.domain)}</a>`).join('');
      const showModel = (s.name || '').toLowerCase() !== (s.short || '').toLowerCase();
      const ai = echoByModel[s.model_id];
      const flag = ai && ai.flag && ai.flag.cls === 'warn' ? `<div class="ai-flag warn" style="margin-top:auto">⚠️ ${esc(ai.flag.text)}</div>` : '';
      return `<div class="w-card ${grp}">
        <div class="w-card-head"><span class="w-card-name">${esc(s.short)}</span>${showModel ? `<span class="w-card-model">${esc(s.name)}</span>` : ''}</div>
        <p class="w-excerpt">${esc(r.excerpt)}</p>
        ${cits ? `<div class="w-cits" aria-label="인용 출처">${cits}</div>` : `<div class="w-cits"><span class="w-cit">인용 출처 없음</span></div>`}
        ${flag}
      </div>`;
    }).join('');

    const maxDom = echo && echo.domains.length ? Math.max(...echo.domains.map((d) => d.count), 1) : 1;
    const doms = (echo ? echo.domains.slice(0, 5) : []).map((d, i) =>
      `<div class="w-dom"><b>${i + 1}. ${esc(d.domain)}</b><div class="wd-bar"><i style="width:${(d.count / maxDom * 100).toFixed(0)}%"></i></div><small>인용 ${d.count}건 · AI ${d.ais.size}명이 사용${d.ais.size >= 2 ? ' (교차 인용)' : ''}</small></div>`).join('');

    const echoMini = echo ? `<div class="echo-mini ${echo.levelCls}" id="echoMini">
      <div class="em-score">
        <span class="em-k">출처 독립성 지수</span>
        <b>${echo.independence}<small>/100</small></b>
        <span class="echo-pill">${esc(echo.level)}</span>
      </div>
      <div class="em-body">
        <p>${esc(echo.verdictText)}</p>
        <div class="em-bars">${(echo.domains.slice(0, 5)).map((d, i) => `<div class="eb-row${i === 0 ? ' is-top' : ''}"><span class="eb-dom" title="${esc(d.domain)}">${esc(d.domain)}</span><span class="eb-track"><i style="width:${(d.count / maxDom * 100).toFixed(0)}%"></i></span><span class="eb-val">${d.count}건 · ${pct1(d.count / echo.total)}% · AI ${d.ais.size}명</span></div>`).join('')}</div>
        <div class="em-actions">
          <button type="button" class="btn btn-gold btn-sm" data-goto-audit>🔎 출처 감사 상세 보기 →</button>
          <button type="button" class="btn btn-ghost btn-sm" data-goto-blind>🎭 블라인드 근거 판결 해 보기 →</button>
        </div>
      </div>
    </div>` : '';

    const otherQs = (cat.questions || []).filter((q) => q.slug !== w.question.slug).slice(0, 3)
      .map((q) => `<span class="oq">${esc(q.text)}</span>`).join('');

    $('#witness').innerHTML = `
      <div class="w-head"><h2>🎙️ 배심원 발언록 · 출처 에코 감사</h2><span>실제 질문 · 6개 AI 원문 응답 발췌(최대 180자) · 인용 출처 도메인 집계</span></div>
      <div class="w-question">${esc(w.question.text)}</div>
      <div class="w-sub">GenRank 주간 ${esc(w.week_start || DATA.week_start)} · 이 질문 측정 ${esc(w.question.weeks_measured || '-')}주 · 방법론 ${esc(w.methodology_version || DATA.methodology_version)} · <a href="https://www.genrank.com/ko-kr/q/${encodeURIComponent(w.question.slug)}" target="_blank" rel="noopener">GenRank에서 질문 원본 보기 ↗</a></div>
      ${echoMini}
      <div class="w-grid">${cards}</div>
      <div class="w-domains"><h3>📎 인용 출처 도메인 분포 Top 5 <small style="font-weight:600;color:var(--ink-3);font-size:.72rem">— 화면에 실린 6개 AI 응답의 인용 링크 ${echo ? echo.total : 0}건 기준</small></h3><div class="w-domains-list" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr))">${doms || '<div class="witness-empty">인용 출처 자료가 없습니다.</div>'}</div></div>
      ${otherQs ? `<div class="w-other">이 카테고리의 다른 질문: ${otherQs}</div>` : ''}`;
  }

  /* ------------------------------ 출처 감사 탭 ------------------------------ */
  function auditedCats() {
    return CATS.filter((c) => c.witness && Array.isArray(c.witness.responses) && c.witness.responses.some((r) => r && r.status === 'ok' && r.excerpt));
  }

  function renderPickChips(container) {
    const el = $(container); if (!el) return;
    el.innerHTML = auditedCats().map((c) => `<button type="button" class="pchip${c.key === state.cat ? ' is-active' : ''}" data-cat="${esc(c.key)}">${esc(c.short)}</button>`).join('');
  }

  function aiTagsHtml(domObj) {
    return SURF.filter((s) => domObj.ais.has(s.model_id)).map((s) => `<span class="dd-ai ${s.group === 'naver' ? 'is-naver' : 'is-global'}" title="${esc(s.name)}">${esc(s.short)}</span>`).join('');
  }

  function renderAudit() {
    const cat = CATMAP[state.cat];
    if (!cat) return;
    renderPickChips('#auditPicker');
    const body = $('#auditBody');
    const echo = buildEcho(cat);
    if (!echo) {
      body.innerHTML = `<div class="empty-state" id="auditEmpty" role="status">
        <span class="es-icon" aria-hidden="true">🔎</span>
        <b>‘${esc(cat.short)}’ 주제는 출처 감사 자료가 없습니다. (0건)</b>
        <p>출처 감사는 6개 AI의 실제 원문 응답과 인용 출처가 함께 공개된 <b>인기 주제 10곳</b>에서만 계산할 수 있습니다. 위의 주제 칩에서 하나를 고르거나, 아래 버튼을 눌러 감사 가능한 첫 주제로 이동하세요.</p>
        <div class="es-actions">
          <button type="button" class="btn btn-gold btn-sm" id="btnAuditReset">↺ 필터 초기화 — 감사 가능한 주제로</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btnAuditToVerdict">⚖️ 평결 법정에서 주제 고르기</button>
        </div>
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
      const grp = s.group === 'naver' ? 'grp-naver' : 'grp-global';
      const icon = x.flag.cls === 'warn' ? '⚠️ ' : (x.flag.cls === 'ok' ? '✅ ' : '· ');
      return `<div class="ai-card ${grp}">
        <div class="ai-card-head"><span class="ai-card-name">${esc(s.short)}</span><span class="juror-grp ${grp}">${s.group === 'naver' ? '네이버 AI' : '글로벌 AI'} · ${esc(s.provider || '')}</span></div>
        ${x.ok ? `<div class="ai-card-body">인용 <b>${x.count}건</b> · 도메인 <b>${x.uniqueDomains}개</b> · 다른 AI도 인용한 도메인 <b>${x.overlapCount}/${x.uniqueDomains}</b>${x.topDomain ? ` · 최다 <b>${esc(x.topDomain)}</b> ${x.topCount}건` : ''}</div>
          <div class="ai-cits">${x.domains.length ? x.domains.slice(0, 8).map((d) => `<span class="w-cit">${esc(d)}</span>`).join('') : '<span class="w-cit">인용 출처 없음</span>'}</div>
          <div class="ai-flag ${x.flag.cls}">${icon}${esc(x.flag.text)}</div>`
        : `<div class="ai-card-body">이 질문에 응답이 없습니다.</div>`}
      </div>`;
    }).join('');

    const singleShare = echo.total ? echo.singleCount / echo.total : 0;
    body.innerHTML = `
      <div class="audit-verdict ${echo.levelCls}" id="auditVerdict">
        <div class="av-top">
          <div class="av-score">
            <span class="av-k">출처 독립성 지수</span>
            <span class="av-v" id="echoIndependence">${echo.independence}<small>/100</small></span>
            <span class="echo-pill" id="echoLevel">${esc(echo.level)}</span>
          </div>
          <div class="av-body">
            <h3>Q. ${esc(cat.witness.question.text)}</h3>
            <p id="echoVerdictText">${esc(echo.verdictText)}</p>
            <div class="av-counts"><span>총 인용 <b>${echo.total}건</b></span><span>도메인 <b>${echo.distinctDomains}개</b></span><span>최다 인용 <b>${esc(echo.top.domain)}</b> ${echo.top.count}건 (${pct1(echo.topShare)}%)</span><span>교차 인용 출처 <b>${pct1(echo.sharedShare)}%</b></span></div>
          </div>
        </div>
      </div>

      <div class="audit-stats">
        <div class="as-box"><div class="as-k">출처 독립성 지수</div><div class="as-v">${echo.independence}<small style="font-size:.72rem">/100</small></div><div class="as-s">100 × (1 − 최다 인용 도메인 점유율). 높을수록 여러 출처로 분산</div></div>
        <div class="as-box"><div class="as-k">최다 인용 도메인</div><div class="as-v is-text" title="${esc(echo.top.domain)}">${esc(echo.top.domain)}</div><div class="as-s">${echo.top.count}건 · 전체의 ${pct1(echo.topShare)}% · AI ${echo.top.ais.size}명이 인용</div></div>
        <div class="as-box"><div class="as-k">교차 인용 출처 비중</div><div class="as-v">${pct1(echo.sharedShare)}<small style="font-size:.72rem">%</small></div><div class="as-s">2명 이상 AI가 함께 인용한 도메인 ${echo.sharedDomains}/${echo.distinctDomains}개 · ${echo.sharedCount}건</div></div>
        <div class="as-box"><div class="as-k">단독 AI 전용 출처</div><div class="as-v">${pct1(singleShare)}<small style="font-size:.72rem">%</small></div><div class="as-s">한 명의 AI만 인용한 출처 ${echo.singleCount}건 — AI마다 다른 고유 근거</div></div>
      </div>

      <div class="audit-panel">
        <h3>📊 도메인 분포 — 어떤 사이트가 몇 번 인용됐나</h3>
        <p class="ap-sub">전체 ${echo.distinctDomains}개 도메인 · 막대는 인용 건수 기준 · 배지 = 그 도메인을 인용한 AI</p>
        <div class="dom-dist">${domRows}</div>
      </div>

      <div class="audit-panel">
        <h3>🤖 AI별 인용 감사</h3>
        <p class="ap-sub">각 AI가 어느 도메인을 몇 건 인용했고, 다른 AI와 겹치는 출처가 몇 개인지 보여 줍니다. ‘단일 도메인 집중’은 한 AI의 답이 한 사이트만 반복 인용한 경우입니다.</p>
        <div class="ai-audit-grid">${aiCards}</div>
      </div>

      <p class="audit-note">계산 기준 — 화면에 실린 6개 AI 원문 응답(witness.responses)의 인용 링크 ${echo.total}건(응답별 같은 URL 중복 제거)을 도메인 단위로 집계했습니다. 출처 독립성 지수 78 이상 ‘독립 출처 교차검증 우수’, 68~77 ‘일부 쏠림 — 원문 확인 권장’, 67 이하 ‘특정 도메인 쏠림 — 에코 주의’로 분류합니다. 이 분석은 GenRank.com이 공개한 citations를 바탕으로 이 앱이 재계산한 결과이며 GenRank.com의 공식 판정이 아닙니다. · <a href="https://www.genrank.com/ko-kr/q/${encodeURIComponent(cat.witness.question.slug)}" target="_blank" rel="noopener">GenRank에서 질문 원본 보기 ↗</a></p>`;
  }

  /* ------------------------------ 블라인드 근거 판결 탭 ------------------------------ */
  function renderBlind() {
    const cat = CATMAP[state.cat];
    if (!cat) return;
    renderPickChips('#blindPicker');
    const body = $('#blindBody');
    const w = cat && cat.witness;
    const items = blindItems(cat);
    if (!w || !items.length) {
      body.innerHTML = `<div class="empty-state" id="blindEmpty" role="status">
        <span class="es-icon" aria-hidden="true">🎭</span>
        <b>‘${esc(cat.short)}’ 주제는 블라인드 판결 자료가 없습니다. (0건)</b>
        <p>블라인드 근거 판결은 6개 AI의 실제 원문 응답 발췌가 공개된 <b>인기 주제 10곳</b>에서만 할 수 있습니다. 위의 주제 칩에서 하나를 고르세요.</p>
        <div class="es-actions">
          <button type="button" class="btn btn-gold btn-sm" id="btnBlindReset">↺ 필터 초기화 — 감사 가능한 주제로</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btnBlindToVerdict">⚖️ 평결 법정에서 주제 고르기</button>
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
      <p>답변 순서는 섞었고, 브랜드 이름은 <mark>브랜드A·B…</mark>로 가렸습니다. AI 이름·진영도 숨겼습니다. 근거 문장과 인용 도메인만 읽고 <b>가장 설득력 있는 답변 하나</b>를 고르세요. ${pick ? '고르셨습니다 — 아래에서 정체와 추천 브랜드가 공개됩니다.' : '고르면 정체와 추천 브랜드가 공개됩니다.'}</p>
      <div class="bi-status" id="blindStatus">${pick && picked ? '✅ 공개 완료 — 내가 고른 답변: ' + esc(picked.surface.short) + (picked.surface.group === 'naver' ? ' (네이버 AI 진영)' : ' (글로벌 AI 진영)') : '아직 고르지 않았습니다 — 6개 중 1개를 선택하세요.'}</div>
    </div>`;

    let resultHtml = '';
    if (pick && picked) {
      const s = picked.surface;
      const same = items.filter((x) => x.surface.group === s.group).length;
      resultHtml = `<div class="blind-result" id="blindResult" role="status">
        <h3>당신이 고른 답변은 ${esc(s.short)} — ${s.group === 'naver' ? '네이버 AI' : '글로벌 AI'} 진영이었습니다</h3>
        <p>이 답변이 추천한 브랜드: <b>${esc(picked.entities.join(' · ') || '-')}</b></p>
        <p>6명 중 ${s.group === 'naver' ? '네이버 AI' : '글로벌 AI'}는 ${same}명입니다. 내 선택이 진영에 이끌렸는지, 아니면 진영과 무관하게 근거만 보고 골랐는지 돌아보세요.</p>
        <div class="br-actions">
          <button type="button" class="btn btn-gold btn-sm" id="btnBlindAgain">🎭 다시 하기 (순서 새로 섞기)</button>
          <button type="button" class="btn btn-ghost btn-sm" data-goto-audit>🔎 이 주제 출처 감사 보기</button>
        </div>
      </div>`;
    }

    const cards = order.map((id, i) => {
      const it = byId[id]; if (!it) return '';
      const s = it.surface;
      const grp = s.group === 'naver' ? 'grp-naver' : 'grp-global';
      const domChips = it.domains.length ? it.domains.slice(0, 8).map((d) => `<span class="bc-dom">${esc(d)}</span>`).join('') : '<span class="bc-dom">인용 출처 없음</span>';
      if (!pick) {
        return `<button type="button" class="blind-card" data-pick="${esc(id)}" aria-label="답변 ${i + 1} 고르기">
          <div class="bc-top"><span class="bc-label">답변 ${i + 1}</span><span class="bc-cits">인용 도메인 ${it.domains.length}개</span></div>
          <p class="bc-excerpt">${maskExcerpt(it.excerpt, maskList)}</p>
          <div class="bc-doms">${domChips}</div>
          <div class="bc-cta">👍 이 답변 고르기</div>
        </button>`;
      }
      const isPick = id === pick;
      return `<article class="blind-card is-revealed ${grp}${isPick ? ' is-picked' : ''}">
        <div class="bc-top"><span class="bc-label">답변 ${i + 1}${isPick ? ' · 내 선택 ⭐' : ''}</span><span class="bc-ai">${esc(s.short)} · ${s.group === 'naver' ? '네이버 AI' : '글로벌 AI'}</span></div>
        <p class="bc-excerpt">${esc(it.excerpt)}</p>
        <div class="bc-doms">${domChips}</div>
        <div class="bc-reco"><b>추천 브랜드</b> ${esc(it.entities.join(' · ') || '-')}</div>
        ${isPick ? '<div class="bc-self">👍 내가 고른 답변</div>' : ''}
      </article>`;
    }).join('');

    body.innerHTML = `${intro}${resultHtml}<div class="blind-grid" id="blindGrid">${cards}</div>
      <p class="audit-note">발췌는 GenRank.com이 공개한 6개 AI 원문 응답(최대 180자)이며, 브랜드명은 이 카테고리 상위 15개 브랜드와 응답별 추천 엔티티 이름을 기준으로 가렸습니다. 순서는 주제별로 고정된 난수 시드로 섞었습니다. · <a href="https://www.genrank.com/ko-kr/q/${encodeURIComponent(w.question.slug)}" target="_blank" rel="noopener">GenRank에서 질문 원본 보기 ↗</a></p>`;
  }

  /* ------------------------------ 주간 급변 탭 (전역 WoW 레이더) ------------------------------ */
  function globalAnomalies() {
    const out = [];
    CATS.forEach((cat) => {
      const st = STATS[cat.key];
      if (!st) return;
      st.rows.forEach((r) => {
        if (r.rankDelta != null && Math.abs(r.rankDelta) >= ANOM) out.push({ cat, r });
      });
    });
    return out;
  }

  function wowRowHtml(item) {
    const cat = item.cat, r = item.r;
    const up = r.rankDelta > 0;
    return `<div class="wow-row">
      <div class="wr-delta ${up ? 'up' : 'down'}">${up ? '▲' + r.rankDelta : '▼' + (-r.rankDelta)}<small>${r.prevRank}→${r.officialRank}위</small></div>
      <div class="wr-main">
        <div class="wr-name-line"><span class="wr-name">${esc(r.name)}</span><span class="badge ${r.badge.cls}">${r.badge.label}</span><span class="badge ${up ? 'badge-spike' : 'badge-drop'}">📡 ${up ? '급등' : '급락'} ${up ? '▲' + r.rankDelta : '▼' + (-r.rankDelta)}</span></div>
        <div class="wr-meta">${esc(cat.short)} · 공식 ${r.officialRank}위 · 가중 지지율 <b>${pct1(r.wRate)}%</b> · 네이버 ${pct1(r.nRate)}% / 글로벌 ${pct1(r.gRate)}% · 전체 언급 ${r.mentions}/${r.trials}</div>
      </div>
      <button type="button" class="btn btn-ghost btn-sm" data-wow-cat="${esc(cat.key)}" title="${esc(cat.short)} 평결에서 이 급변만 보기">평결에서 보기 →</button>
    </div>`;
  }

  function renderWowList() {
    const listEl = $('#wowList'); if (!listEl) return;
    const q = state.wowQuery.trim().toLowerCase();
    const all = globalAnomalies();
    const filtered = all.filter((it) => !q || it.r.name.toLowerCase().includes(q) || it.cat.short.toLowerCase().includes(q) || it.cat.name.toLowerCase().includes(q));
    const ups = filtered.filter((it) => it.r.rankDelta > 0).sort((a, b) => b.r.rankDelta - a.r.rankDelta);
    const downs = filtered.filter((it) => it.r.rankDelta < 0).sort((a, b) => a.r.rankDelta - b.r.rankDelta);
    const cnt = $('#wowCount'); if (cnt) cnt.textContent = `표시 ${filtered.length} / ${all.length}건`;
    if (!filtered.length) {
      listEl.innerHTML = `<div class="empty-state" id="wowEmpty" role="status">
        <span class="es-icon" aria-hidden="true">🔍</span>
        <b>조건에 맞는 급변 브랜드가 없습니다. (0건)</b>
        <p>${q ? `검색어 “${esc(state.wowQuery.trim())}”와 일치하는 브랜드·카테고리가 이번 주 ±${ANOM}위 이상 급변 목록(${all.length}건)에 없습니다.` : `이번 주 ±${ANOM}위 이상 급변한 브랜드가 없습니다.`}</p>
        <div class="es-actions"><button type="button" class="btn btn-gold btn-sm" id="btnWowReset">↺ 필터 초기화</button></div>
      </div>`;
      return;
    }
    listEl.innerHTML = `<div class="wow-panel"><h3>▲ 급등 ${ups.length}건 <small>전주보다 순위가 올라간 브랜드</small></h3><div class="wow-list">${ups.length ? ups.map(wowRowHtml).join('') : '<div class="wow-none">조건에 맞는 급등 브랜드가 없습니다.</div>'}</div></div>
      <div class="wow-panel"><h3>▼ 급락 ${downs.length}건 <small>전주보다 순위가 내려간 브랜드</small></h3><div class="wow-list">${downs.length ? downs.map(wowRowHtml).join('') : '<div class="wow-none">조건에 맞는 급락 브랜드가 없습니다.</div>'}</div></div>`;
  }

  function renderWow() {
    const body = $('#wowBody'); if (!body) return;
    const all = globalAnomalies();
    const catsWith = new Set(all.map((x) => x.cat.key));
    const topUp = [...all].sort((a, b) => b.r.rankDelta - a.r.rankDelta)[0];
    const topDown = [...all].sort((a, b) => a.r.rankDelta - b.r.rankDelta)[0];
    body.innerHTML = `
      <div class="audit-stats">
        <div class="as-box"><div class="as-k">이번 주 ±${ANOM}위 이상 급변</div><div class="as-v">${all.length}<small style="font-size:.72rem">건</small></div><div class="as-s">60개 카테고리 상위 15개 브랜드 기준</div></div>
        <div class="as-box"><div class="as-k">급변이 나온 카테고리</div><div class="as-v">${catsWith.size}<small style="font-size:.72rem">/ 60곳</small></div><div class="as-s">나머지 ${Math.max(CATS.length - catsWith.size, 0)}개 카테고리는 급변 없음</div></div>
        <div class="as-box"><div class="as-k">최대 급등</div><div class="as-v is-text">${topUp ? esc(topUp.r.name) : '-'}</div><div class="as-s">${topUp ? esc(topUp.cat.short) + ' · ' + topUp.r.prevRank + '위 → ' + topUp.r.officialRank + '위 (▲' + topUp.r.rankDelta + ')' : ''}</div></div>
        <div class="as-box"><div class="as-k">최대 급락</div><div class="as-v is-text">${topDown ? esc(topDown.r.name) : '-'}</div><div class="as-s">${topDown ? esc(topDown.cat.short) + ' · ' + topDown.r.prevRank + '위 → ' + topDown.r.officialRank + '위 (▼' + (-topDown.r.rankDelta) + ')' : ''}</div></div>
      </div>
      <div class="wow-radar" id="wowRadarGlobal">
        <div class="wow-head">
          <h3>📡 전역 주간 급변 목록 <small>ALL CATEGORIES</small></h3>
          <span>지난 주 ${esc(DATA.previous_week || '-')} → 이번 주 ${esc(DATA.week_start)} · 공식 순위 기준 · ±${ANOM}위 이상</span>
        </div>
        <div class="brand-filter-bar">
          <label class="sr-only" for="wowQuery">브랜드·카테고리 필터</label>
          <input id="wowQuery" type="search" placeholder="브랜드·카테고리 필터 — 예: 신한, 청소기 (0건이면 초기화 버튼)" value="${esc(state.wowQuery)}" autocomplete="off">
          <span class="bf-count" id="wowCount" aria-live="polite"></span>
        </div>
      </div>
      <div id="wowList" class="wow-groups"></div>`;
    renderWowList();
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
    $('#hero').classList.toggle('is-hidden', state.tab === 'hall');

    syncUrl();
    if (state.tab === 'hall') { renderHall(); return; }
    if (state.tab === 'audit') { renderAudit(); return; }
    if (state.tab === 'wow') { renderWow(); return; }
    if (state.tab === 'blind') { renderBlind(); return; }

    const cat = CATMAP[state.cat];
    const st = STATS[state.cat];
    if (!cat || !st) return; // 데이터 로딩 전·오류 상태에서 탭을 눌러도 빈 화면 없이 오류 배너 유지
    ensureAB();
    const wsorted = applyWeights(st, state.w);
    syncSetup(cat, st);
    renderCaseHead(cat);
    if (state.mode === 'vs') renderStageVs(cat, st, wsorted);
    else renderStageAll(cat, st, wsorted);
    renderWitness(cat);
  }

  function renderHall() {
    const items = CATS.map((c) => {
      const st = STATS[c.key];
      return { cat: c, st, consensus: st.consensus, split: st.split, top: st.balTop.name, nTop: st.nTop.name, gTop: st.gTop.name };
    });
    const cons = [...items].sort((a, b) => (b.consensus - a.consensus) || (a.split - b.split)).slice(0, 5);
    const splt = [...items].sort((a, b) => (b.split - a.split) || (a.consensus - b.consensus)).slice(0, 5);

    $('#hallUnanimous').innerHTML = cons.map((it, i) => `
      <button type="button" class="hall-card" data-cat="${esc(it.cat.key)}">
        <span class="hc-rank">${i + 1}</span>
        <span><span class="hc-name">${esc(it.cat.short)}</span><div class="hc-sub">1위 <b>${esc(it.top)}</b> · 분열 ${it.split.toFixed(1)}%p · ${it.nTop === it.gTop ? '네이버·글로벌 모두 ' + esc(it.nTop) : '네이버 ' + esc(it.nTop) + ' / 글로벌 ' + esc(it.gTop)}</div></span>
        <span class="hc-metric m-cons">${it.consensus.toFixed(0)}%<small>만장일치 지수</small></span>
      </button>`).join('');

    $('#hallSplit').innerHTML = splt.map((it, i) => `
      <button type="button" class="hall-card" data-cat="${esc(it.cat.key)}">
        <span class="hc-rank">${i + 1}</span>
        <span><span class="hc-name">${esc(it.cat.short)}</span><div class="hc-sub">${it.nTop === it.gTop ? '네이버·글로벌 1위 <b>' + esc(it.nTop) + '</b>' : '네이버 1위 <b>' + esc(it.nTop) + '</b> vs 글로벌 1위 <b>' + esc(it.gTop) + '</b>'} · 만장일치 ${it.consensus.toFixed(0)}%</div></span>
        <span class="hc-metric m-split">${it.split.toFixed(1)}%p<small>분열 지수</small></span>
      </button>`).join('');

    const sorted = [...items].sort((a, b) => (b.consensus - a.consensus) || (a.split - b.split));
    $('#hallTable').innerHTML =
      `<div class="ht-row ht-head"><span>#</span><span>카테고리</span><span>1위 브랜드</span><span class="ht-num">만장일치</span><span class="ht-num">분열</span><span></span></div>` +
      sorted.map((it, i) => `<div class="ht-row">
        <span class="ht-rank">${i + 1}</span>
        <span class="ht-name">${esc(it.cat.short)}</span>
        <span class="ht-top">${esc(it.top)}</span>
        <span class="ht-num">${it.consensus.toFixed(0)}%</span>
        <span class="ht-num">${it.split.toFixed(1)}%p</span>
        <button type="button" class="btn btn-ghost btn-sm ht-go" data-cat="${esc(it.cat.key)}">평결 보기 →</button>
      </div>`).join('');
  }

  /* ------------------------------ PNG 판결서 (Canvas API) ------------------------------ */
  const CARD_W = 1080, CARD_H = 1350;
  const C = {
    cream: '#f6eedb', paper: '#fffaf0', ink: '#14213d', ink2: '#2d3a5c', ink3: '#6a7590',
    gold: '#b98f2e', gold2: '#e2c26d', goldSoft: '#f3e6c2', line: '#cdbd99',
    naver: '#0a9d4e', global: '#2b5fd9', red: '#9d3026', white: '#ffffff',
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
    const lines = [];
    let cur = '';
    for (const ch of String(text)) {
      if (ch === '\n') { if (cur) lines.push(cur); cur = ''; continue; }
      const test = cur + ch;
      if (ctx.measureText(test).width > maxWidth && cur) {
        lines.push(cur);
        cur = ch;
        if (lines.length === maxLines) break;
      } else cur = test;
    }
    if (cur && lines.length < maxLines) lines.push(cur);
    if (lines.length === maxLines && cur && lines[maxLines - 1] !== cur && !lines[maxLines - 1].endsWith(cur)) {
      // truncated
      lines[maxLines - 1] = lines[maxLines - 1].slice(0, -1) + '…';
    }
    return lines;
  }

  function drawCardBase(ctx, cat) {
    ctx.fillStyle = C.cream;
    ctx.fillRect(0, 0, CARD_W, CARD_H);
    // 모서리 장식 사선
    ctx.save();
    ctx.globalAlpha = 0.05;
    ctx.strokeStyle = C.ink;
    ctx.lineWidth = 2;
    for (let i = -CARD_H; i < CARD_W; i += 28) {
      ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i + CARD_H, CARD_H); ctx.stroke();
    }
    ctx.restore();
    // 이중 테두리
    ctx.strokeStyle = C.ink; ctx.lineWidth = 8; ctx.strokeRect(26, 26, CARD_W - 52, CARD_H - 52);
    ctx.strokeStyle = C.gold; ctx.lineWidth = 2; ctx.strokeRect(44, 44, CARD_W - 88, CARD_H - 88);

    // 헤더 라인
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = C.ink3;
    ctx.font = `700 20px ${SANS}`;
    ctx.textAlign = 'left';
    ctx.fillText(`사건번호 GEN-W${(DATA.week_start || '').slice(5).replace('-', '')} · ${cat.group}`, 78, 92);
    ctx.textAlign = 'right';
    ctx.fillText(`GenRank 주간 ${DATA.week_start} · 방법론 ${DATA.methodology_version}`, CARD_W - 78, 92);
    ctx.textAlign = 'left';

    // 씰
    ctx.save();
    ctx.beginPath(); ctx.arc(CARD_W / 2, 158, 46, 0, Math.PI * 2);
    ctx.fillStyle = C.ink; ctx.fill();
    ctx.lineWidth = 4; ctx.strokeStyle = C.gold2; ctx.stroke();
    ctx.fillStyle = C.gold2; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.font = `900 34px ${SERIF}`;
    ctx.fillText('AI', CARD_W / 2, 152);
    ctx.font = `700 17px ${SANS}`;
    ctx.fillText('6인 배심원', CARD_W / 2, 180);
    ctx.restore();

    // 제목
    ctx.textAlign = 'center';
    ctx.fillStyle = C.ink;
    ctx.font = `900 66px ${SERIF}`;
    ctx.fillText('AI 배심원 판결서', CARD_W / 2, 268);
    ctx.font = `700 20px ${SANS}`;
    ctx.fillStyle = C.gold;
    ctx.fillText('A I   J U R Y   V E R D I C T', CARD_W / 2, 302);

    // 카테고리 필
    const pillText = cat.name || catLabel(cat);
    ctx.font = `800 26px ${SANS}`;
    let tw = ctx.measureText(pillText).width + 52;
    tw = Math.min(tw, 900);
    rr(ctx, (CARD_W - tw) / 2, 326, tw, 50, 25);
    ctx.fillStyle = C.goldSoft; ctx.fill();
    ctx.strokeStyle = C.gold; ctx.lineWidth = 2; ctx.stroke();
    ctx.fillStyle = C.ink; ctx.textBaseline = 'middle';
    ctx.font = `${fitFont(ctx, pillText, tw - 36, 800, 26, false, 16)}px ${SANS}`;
    ctx.fillText(pillText, CARD_W / 2, 352);

    // 푸터
    ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = C.ink;
    const foot1 = `출처: GenRank.com  ·  genrank.com/ko-kr/c/${cat.key}`;
    const fs1 = fitFont(ctx, foot1, CARD_W - 180, 900, 24, false, 13);
    ctx.font = `900 ${fs1}px ${SANS}`;
    ctx.fillText(foot1, CARD_W / 2, 1268);
    ctx.fillStyle = C.ink3;
    const foot2 = `GenRank.com 주간 데이터(${DATA.week_start})를 바탕으로 한 재계산 · GenRank.com 공식 순위 아님`;
    const fs2 = fitFont(ctx, foot2, CARD_W - 180, 500, 17, false, 11);
    ctx.font = `500 ${fs2}px ${SANS}`;
    ctx.fillText(foot2, CARD_W / 2, 1296);
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
  }

  function drawCard() {
    const canvas = document.createElement('canvas');
    canvas.width = CARD_W; canvas.height = CARD_H;
    const ctx = canvas.getContext('2d');
    const cat = CATMAP[state.cat], st = STATS[state.cat], wsorted = applyWeights(st, state.w);
    drawCardBase(ctx, cat);

    if (state.mode === 'vs') {
      const A = st.rows.find((r) => r.slug === state.a), B = st.rows.find((r) => r.slug === state.b);
      const votes = votesFor(A, B), v = judgeVs(A, B, votes);
      const wA = A.wRate, wB = B.wRate;
      const shareA = (wA + wB) > 0 ? (wA / (wA + wB)) * 100 : 50;

      // A vs B
      ctx.textBaseline = 'alphabetic';
      ctx.textAlign = 'left';
      ctx.fillStyle = C.ink;
      const sizeA = fitFont(ctx, A.name, 400, 900, 44, true, 22);
      ctx.font = `900 ${sizeA}px ${SERIF}`; ctx.fillText(A.name, 86, 432);
      ctx.fillStyle = C.ink3; ctx.font = `700 19px ${SANS}`; ctx.fillText(`A 후보 · 공식 ${A.officialRank}위`, 88, 462);
      ctx.textAlign = 'right';
      ctx.fillStyle = C.ink;
      const sizeB = fitFont(ctx, B.name, 400, 900, 44, true, 22);
      ctx.font = `900 ${sizeB}px ${SERIF}`; ctx.fillText(B.name, CARD_W - 86, 432);
      ctx.fillStyle = C.ink3; ctx.font = `700 19px ${SANS}`; ctx.fillText(`B 후보 · 공식 ${B.officialRank}위`, CARD_W - 88, 462);
      ctx.textAlign = 'center';
      ctx.fillStyle = C.red; ctx.font = `900 38px ${SERIF}`; ctx.fillText('VS', CARD_W / 2, 442);

      // 판결 배너
      const bannerTxt = `${v.badge.replace(/[\u{1F300}-\u{1FAFF}\u2600-\u27BF\uFE0F]/gu, '').trim()} · ${v.headline}`;
      rr(ctx, 78, 488, CARD_W - 156, 70, 14);
      ctx.fillStyle = C.ink; ctx.fill();
      ctx.fillStyle = C.gold2; ctx.textBaseline = 'middle';
      const bs = fitFont(ctx, bannerTxt, CARD_W - 220, 900, 32, true, 18);
      ctx.font = `900 ${bs}px ${SERIF}`;
      ctx.fillText(bannerTxt, CARD_W / 2, 524);
      ctx.textBaseline = 'alphabetic';

      // 배심원 6행
      const maxRate = Math.max(...votes.map((x) => Math.max(x.a, x.b)), 0.05);
      let y = 594;
      const rowH = 68;
      votes.forEach((vt) => {
        const s = vt.surface;
        // 좌석 번호
        ctx.beginPath(); ctx.arc(104, y + 26, 17, 0, Math.PI * 2);
        ctx.fillStyle = s.group === 'naver' ? C.naver : C.global; ctx.fill();
        ctx.fillStyle = '#fff'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.font = `800 18px ${SANS}`; ctx.fillText(String(vt.seat), 104, y + 27);
        ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'left';
        // 이름
        ctx.fillStyle = C.ink; ctx.font = `900 25px ${SERIF}`; ctx.fillText(s.short, 136, y + 24);
        ctx.fillStyle = C.ink3; ctx.font = `700 15px ${SANS}`;
        ctx.fillText(`${s.group === 'naver' ? '네이버 AI' : '글로벌 AI'} · ${s.name}`, 136, y + 46);
        // 막대 2개
        const bx = 452, bw = 300;
        [[vt.a, 'A', y + 12], [vt.b, 'B', y + 36]].forEach(([val, lab, by]) => {
          ctx.fillStyle = C.ink3; ctx.font = `800 16px ${SANS}`; ctx.fillText(lab, bx - 20, by + 12);
          rr(ctx, bx, by, bw, 12, 6); ctx.fillStyle = '#e6dcc4'; ctx.fill();
          const w = Math.max(6, (val / maxRate) * bw);
          rr(ctx, bx, by, w, 12, 6); ctx.fillStyle = lab === 'A' ? C.ink : C.gold; ctx.fill();
          ctx.fillStyle = C.ink2; ctx.font = `700 16px ${SANS}`; ctx.fillText(`${pct1(val)}%`, bx + bw + 8, by + 12);
        });
        // 투표 배지
        const vx = 872, vw = 112, vh = 40;
        rr(ctx, vx, y + 8, vw, vh, 10);
        ctx.fillStyle = vt.vote === 'A' ? C.ink : (vt.vote === 'B' ? C.gold2 : '#e6dcc4'); ctx.fill();
        ctx.fillStyle = vt.vote === 'A' ? '#f6edd8' : C.ink; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.font = `900 21px ${SANS}`;
        ctx.fillText(vt.vote === 'tie' ? '무승부' : `${vt.vote} 지지`, vx + vw / 2, y + 29);
        ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
        // 구분선
        ctx.strokeStyle = 'rgba(20,33,61,.12)'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(86, y + rowH - 3); ctx.lineTo(CARD_W - 86, y + rowH - 3); ctx.stroke();
        y += rowH;
      });

      // 가중 평결 스트립
      const sy = y + 12;
      rr(ctx, 78, sy, CARD_W - 156, 112, 14);
      ctx.fillStyle = C.paper; ctx.fill(); ctx.strokeStyle = C.ink; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = C.ink3; ctx.font = `700 18px ${SANS}`;
      ctx.fillText(`가중 평결 · 네이버 AI ${state.w}% / 글로벌 AI ${100 - state.w}%`, 100, sy + 30);
      // 바
      const barX = 100, barY = sy + 42, barW = CARD_W - 200, barH = 20;
      rr(ctx, barX, barY, barW, barH, 10); ctx.fillStyle = '#e6dcc4'; ctx.fill();
      rr(ctx, barX, barY, Math.max(10, barW * shareA / 100), barH, 10); ctx.fillStyle = C.ink; ctx.fill();
      rr(ctx, barX + Math.max(10, barW * shareA / 100), barY, Math.max(10, barW * (100 - shareA) / 100) - 10, barH, 10); ctx.fillStyle = C.gold; ctx.fill();
      ctx.fillStyle = C.ink; ctx.font = `900 21px ${SERIF}`;
      ctx.fillText(`A ${A.name} ${pct1(wA)}%`, 100, sy + 92);
      ctx.textAlign = 'right';
      ctx.fillText(`${B.name} B ${pct1(wB)}%`, CARD_W - 100, sy + 92);
      ctx.textAlign = 'left';

      // 설명 2줄
      const dy = sy + 140;
      const wName = wA >= wB ? A.name : B.name;
      const gapTxt = Math.abs(wA - wB) >= 0.0005 ? `현재 구성에서 ${josa.i(wName)} ${(Math.abs(wA - wB) * 100).toFixed(1)}%p 앞섭니다.` : '현재 구성에서는 동률입니다.';
      const descText = `${v.desc} ${gapTxt}`;
      ctx.fillStyle = C.ink2; ctx.font = `500 21px ${SANS}`;
      const lines = wrapLines(ctx, descText, CARD_W - 176, 3);
      lines.forEach((ln, i) => ctx.fillText(ln, 88, dy + i * 28));
    } else {
      const v = judgeCat(st, wsorted, state.w);
      const wTop = wsorted[0];
      // 헤드라인
      ctx.textAlign = 'center'; ctx.fillStyle = C.ink;
      const hs = fitFont(ctx, v.headline, CARD_W - 200, 900, 48, true, 26);
      ctx.font = `900 ${hs}px ${SERIF}`;
      ctx.fillText(v.headline, CARD_W / 2, 446);
      // 배지
      ctx.fillStyle = C.red; ctx.font = `800 22px ${SANS}`;
      ctx.fillText(v.badge.replace(/[\u{1F300}-\u{1FAFF}\u2600-\u27BF\uFE0F]/gu, '').trim(), CARD_W / 2, 482);

      // 스탯 3박스 (만장일치 · 분열 · 출처 독립성)
      const echoCard = buildEcho(cat);
      const bx = 86, by = 508, gap = 12, bw = (CARD_W - 172 - gap * 2) / 3, bh = 106;
      const boxes = [
        { k: '만장일치 지수', v: `${st.consensus.toFixed(0)}%`, s: '6명의 AI가 뽑은 Top 5 겹침' },
        { k: '분열 지수', v: `${st.split.toFixed(1)}%p`, s: '네이버 AI vs 글로벌 AI 격차' },
        { k: '출처 독립성 지수', v: echoCard ? `${echoCard.independence}` : '—', s: echoCard ? `최다 도메인 ${pct1(echoCard.topShare)}% · ${echoCard.level}` : '발언록 없는 주제' },
      ];
      boxes.forEach((b, i) => {
        const x = bx + i * (bw + gap);
        rr(ctx, x, by, bw, bh, 12); ctx.fillStyle = C.paper; ctx.fill(); ctx.strokeStyle = C.line; ctx.lineWidth = 2; ctx.stroke();
        ctx.fillStyle = C.ink3; ctx.font = `700 17px ${SANS}`; ctx.textAlign = 'left'; ctx.fillText(b.k, x + 16, by + 30);
        ctx.fillStyle = C.ink; ctx.font = `900 40px ${SERIF}`; ctx.fillText(b.v, x + 16, by + 76);
        ctx.fillStyle = C.ink3; ctx.font = `500 14px ${SANS}`; ctx.fillText(b.s, x + 16, by + 97);
      });

      // 상위 5위
      let y = 630;
      const rowH = 96;
      wsorted.slice(0, 5).forEach((r, i) => {
        if (i === 0) { rr(ctx, 78, y - 8, CARD_W - 156, rowH + 4, 14); ctx.fillStyle = 'rgba(226,194,109,.18)'; ctx.fill(); ctx.strokeStyle = C.gold2; ctx.lineWidth = 2; ctx.stroke(); }
        ctx.textAlign = 'center'; ctx.fillStyle = i === 0 ? C.gold : C.ink; ctx.font = `900 50px ${SERIF}`;
        ctx.fillText(String(i + 1), 122, y + 54);
        ctx.textAlign = 'left';
        ctx.fillStyle = C.ink;
        const ns = fitFont(ctx, r.name, 560, 900, 31, true, 18);
        ctx.font = `900 ${ns}px ${SERIF}`; ctx.fillText(r.name, 172, y + 30);
        ctx.fillStyle = C.ink3; ctx.font = `700 16px ${SANS}`;
        ctx.fillText(`공식 ${r.officialRank == null ? '-' : r.officialRank + '위'} · ${r.badge.label} · 네이버 ${pct1(r.nRate)}% / 글로벌 ${pct1(r.gRate)}%`, 172, y + 52);
        // 바
        const bx2 = 172, bw2 = 560, by2 = y + 62;
        rr(ctx, bx2, by2, bw2, 14, 7); ctx.fillStyle = '#e6dcc4'; ctx.fill();
        rr(ctx, bx2, by2, Math.max(8, bw2 * r.wRate / Math.max(wsorted[0].wRate, 1e-9)), 14, 7); ctx.fillStyle = i === 0 ? C.gold : C.ink; ctx.fill();
        ctx.textAlign = 'right'; ctx.fillStyle = C.ink; ctx.font = `900 28px ${SERIF}`;
        ctx.fillText(`${pct1(r.wRate)}%`, CARD_W - 92, y + 42);
        ctx.textAlign = 'left';
        y += rowH;
      });

      // 발언록 질문(있으면)
      if (cat.witness) {
        ctx.fillStyle = C.gold; ctx.font = `800 16px ${SANS}`;
        ctx.fillText('배심원 발언록 — 가장 많이 묻는 질문', 88, y + 14);
        ctx.fillStyle = C.ink2;
        const qtxt = 'Q. ' + cat.witness.question.text;
        const qs = fitFont(ctx, qtxt, CARD_W - 176, 700, 22, true, 15);
        ctx.font = `700 ${qs}px ${SERIF}`;
        ctx.fillText(qtxt, 88, y + 42);
        y += 66;
      }
      // 설명
      ctx.fillStyle = C.ink2; ctx.font = `500 19px ${SANS}`;
      const lines = wrapLines(ctx, v.desc, CARD_W - 176, 2);
      const dy = Math.max(y + 10, 1188);
      lines.forEach((ln, i) => ctx.fillText(ln, 88, dy + i * 26));
    }
    return canvas;
  }

  function sanitizeName(s) { return String(s).replace(/[\\/:*?"<>|\u0000-\u001f]+/g, '').replace(/\s+/g, ' ').trim().slice(0, 60); }

  function cardFilename() {
    const cat = CATMAP[state.cat];
    if (state.mode === 'vs') {
      const A = STATS[state.cat].rows.find((r) => r.slug === state.a), B = STATS[state.cat].rows.find((r) => r.slug === state.b);
      return `AI배심원_판결서_${sanitizeName(cat.short)}_${sanitizeName(A.name)}_vs_${sanitizeName(B.name)}.png`;
    }
    return `AI배심원_판결서_${sanitizeName(cat.short)}_전체평결.png`;
  }

  async function saveCard() {
    const canvas = drawCard();
    const name = cardFilename();
    canvas.toBlob((blob) => {
      if (!blob) { toast('이미지 생성에 실패했습니다.'); return; }
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = name; a.style.display = 'none';
      document.body.appendChild(a); a.click(); a.remove();
      showCardModal(url, name, blob);
      toast('🖼️ 판결서 PNG를 만들었습니다 — ' + name);
    }, 'image/png');
  }

  function showCardModal(url, name, blob) {
    closeCardModal();
    const modal = document.createElement('div');
    modal.className = 'modal'; modal.id = 'cardModal'; modal.setAttribute('role', 'dialog'); modal.setAttribute('aria-modal', 'true'); modal.setAttribute('aria-label', 'AI 배심원 판결서 PNG 미리보기');
    modal.innerHTML = `<div class="modal-inner">
      <h3>🖼️ AI 배심원 판결서 PNG</h3>
      <img src="${url}" alt="AI 배심원 판결서 카드 미리보기 (${esc(name)})">
      <div class="modal-actions">
        <a class="btn btn-gold" id="modalDownload" href="${url}" download="${esc(name)}">⬇️ PNG 다시 저장</a>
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
      if (img && img.src.startsWith('blob:')) { /* keep blob alive for the modal link only */ URL.revokeObjectURL(img.src); }
      m.remove();
    }
  }

  /* ------------------------------ URL · 토스트 ------------------------------ */
  function syncUrl() {
    const p = new URLSearchParams();
    if (state.tab !== 'audit') p.set('tab', state.tab);
    p.set('cat', state.cat);
    if (state.tab === 'verdict') {
      if (state.mode === 'vs') {
        p.set('mode', 'vs');
        if (state.a) p.set('a', state.a);
        if (state.b) p.set('b', state.b);
      } else {
        p.set('mode', 'all');
      }
      if (state.w !== 50) p.set('w', String(state.w));
    }
    const q = p.toString();
    try { history.replaceState(null, '', q ? ('?' + q) : location.pathname); } catch (e) { /* ignore */ }
  }

  function parseUrl() {
    const p = new URLSearchParams(location.search);
    const tab = p.get('tab');
    if (tab === 'hall' || tab === 'audit' || tab === 'blind' || tab === 'wow' || tab === 'verdict') state.tab = tab;
    // 예전 딥링크(?cat=…&mode=vs&a=…&b=…)는 평결·대결 화면으로 연다
    else if (p.get('mode') || p.get('a') || p.get('b')) state.tab = 'verdict';
    const cat = p.get('cat');
    if (cat && CATMAP[cat]) state.cat = cat;
    if (p.get('mode') === 'vs') state.mode = 'vs';
    else if (p.get('mode') === 'all') state.mode = 'all';
    const w = parseInt(p.get('w'), 10);
    if (!isNaN(w)) state.w = clamp(Math.round(w / 5) * 5, 0, 100);
    state.a = p.get('a');
    state.b = p.get('b');
    ensureAB();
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
    toast(ok ? '🔗 링크가 복사되었습니다 — ' + url : '링크를 복사하지 못했습니다. 주소창의 주소를 복사해 주세요.');
  }

  /* ------------------------------ 이벤트 ------------------------------ */
  function selectCategory(key) {
    if (!CATMAP[key]) return;
    if (state.cat !== key) { state.brandQuery = ''; state.wowOnly = false; }
    state.cat = key;
    ensureAB();
    render();
  }

  function bindEvents() {
    // 탭
    $$('.tabs .tab').forEach((t) => t.addEventListener('click', () => {
      state.tab = t.dataset.tab;
      render();
      window.scrollTo({ top: 0, behavior: 'auto' });
    }));

    // 프리셋 칩
    $('#presetChips').addEventListener('click', (e) => {
      const b = e.target.closest('.pchip');
      if (b) selectCategory(b.dataset.cat);
    });

    // 카테고리 셀렉트
    $('#catSelect').addEventListener('change', (e) => selectCategory(e.target.value));

    // 검색
    const search = $('#catSearch'), suggest = $('#suggest');
    function updateSuggest() {
      const q = search.value.trim().toLowerCase();
      if (!q) { suggest.hidden = true; suggest.innerHTML = ''; return; }
      const hits = CATS.filter((c) =>
        c.short.toLowerCase().includes(q) || c.name.toLowerCase().includes(q) ||
        (c.name_en || '').toLowerCase().includes(q) || c.group.toLowerCase().includes(q) || c.key.toLowerCase().includes(q)
      ).slice(0, 8);
      suggest.innerHTML = hits.length
        ? hits.map((c) => `<button type="button" data-cat="${esc(c.key)}"><span>${esc(c.short)} <small style="color:var(--ink-3);font-weight:500">— ${esc(c.name)}</small></span><span class="sg-group">${esc(c.group)}</span></button>`).join('')
        : `<div class="sg-empty">검색 결과가 없습니다. (0건) 60개 카테고리 중에서 찾아보세요. <button type="button" class="btn btn-ghost btn-sm" id="btnSearchReset">↺ 검색어 지우기</button></div>`;
      suggest.hidden = false;
    }
    search.addEventListener('input', updateSuggest);
    search.addEventListener('focus', updateSuggest);
    search.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { suggest.hidden = true; search.blur(); }
      if (e.key === 'Enter') {
        const first = suggest.querySelector('button[data-cat]');
        if (first) { e.preventDefault(); selectCategory(first.dataset.cat); search.value = ''; suggest.hidden = true; }
      }
    });
    search.addEventListener('blur', () => setTimeout(() => { suggest.hidden = true; }, 160));
    suggest.addEventListener('mousedown', (e) => e.preventDefault());
    suggest.addEventListener('click', (e) => {
      if (e.target.closest('#btnSearchReset')) { search.value = ''; suggest.hidden = true; suggest.innerHTML = ''; search.focus(); return; }
      const b = e.target.closest('button[data-cat]');
      if (b) { selectCategory(b.dataset.cat); search.value = ''; suggest.hidden = true; }
    });

    // 모드 토글
    $$('.mode-btn').forEach((b) => b.addEventListener('click', () => {
      state.mode = b.dataset.mode;
      ensureAB();
      render();
    }));

    // 브랜드 선택
    $('#brandA').addEventListener('change', (e) => {
      state.a = e.target.value;
      if (state.a === state.b) { // 중복이면 다른 브랜드로 자동 교체
        const rows = STATS[state.cat].rows;
        const alt = rows.find((r) => r.slug !== state.a);
        state.b = alt ? alt.slug : state.b;
      }
      render();
    });
    $('#brandB').addEventListener('change', (e) => {
      state.b = e.target.value;
      if (state.a === state.b) {
        const rows = STATS[state.cat].rows;
        const alt = rows.find((r) => r.slug !== state.b);
        state.a = alt ? alt.slug : state.a;
      }
      render();
    });
    $('#btnRandom').addEventListener('click', () => {
      const rows = [...STATS[state.cat].rows].sort((x, y) => (x.officialRank == null ? 999 : x.officialRank) - (y.officialRank == null ? 999 : y.officialRank)).slice(0, 8);
      if (rows.length < 2) return;
      let i = Math.floor(Math.random() * rows.length), j = Math.floor(Math.random() * rows.length);
      while (j === i) j = Math.floor(Math.random() * rows.length);
      state.a = rows[i].slug; state.b = rows[j].slug; state.mode = 'vs';
      render();
    });

    // 가중치 슬라이더
    $('#weightSlider').addEventListener('input', (e) => {
      state.w = clamp(parseInt(e.target.value, 10) || 0, 0, 100);
      render();
    });
    $$('.weight-presets .chip').forEach((c) => c.addEventListener('click', () => {
      state.w = Number(c.dataset.w) || 0;
      render();
    }));

    // 스테이지 위임 클릭
    $('#stage').addEventListener('click', (e) => {
      if (e.target.closest('#btnPng')) { saveCard(); return; }
      if (e.target.closest('#btnCopy')) { copyLink(); return; }
      if (e.target.closest('#btnSwap')) {
        const t = state.a; state.a = state.b; state.b = t;
        render(); return;
      }
      if (e.target.closest('#btnResetFilter')) { state.brandQuery = ''; state.wowOnly = false; render(); return; }
      if (e.target.closest('#btnGotoAudit')) { state.tab = 'audit'; render(); window.scrollTo({ top: 0, behavior: 'auto' }); return; }
      const wowChip = e.target.closest('[data-wow-chip]');
      if (wowChip) { state.brandQuery = wowChip.dataset.wowChip; state.wowOnly = false; render(); return; }
      const vsBtn = e.target.closest('.br-vs-btn');
      if (vsBtn) {
        const st = STATS[state.cat];
        const wsorted = applyWeights(st, state.w);
        const top = wsorted[0];
        const target = vsBtn.dataset.slug;
        state.a = target;
        state.b = top.slug === target ? (wsorted[1] ? wsorted[1].slug : top.slug) : top.slug;
        state.mode = 'vs';
        render();
        $('#stage').scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
    // 브랜드 필터(0건 빈 상태) — 입력 중에는 목록만 다시 그려 포커스를 유지
    $('#stage').addEventListener('input', (e) => {
      if (e.target && e.target.id === 'brandFilter') { state.brandQuery = e.target.value; renderBrandList(); }
    });
    $('#stage').addEventListener('change', (e) => {
      if (e.target && e.target.id === 'wowOnly') { state.wowOnly = e.target.checked; renderBrandList(); }
    });

    // 배심원 발언록 → 출처 감사 / 블라인드 판결 이동
    $('#witness').addEventListener('click', (e) => {
      if (e.target.closest('[data-goto-audit]')) {
        const cur = CATMAP[state.cat];
        if (!cur || !cur.witness) { const f = auditedCats()[0]; if (f) state.cat = f.key; }
        state.tab = 'audit'; render(); window.scrollTo({ top: 0, behavior: 'auto' }); return;
      }
      if (e.target.closest('[data-goto-blind]')) { state.tab = 'blind'; render(); window.scrollTo({ top: 0, behavior: 'auto' }); }
    });

    // 출처 감사 탭
    $('#view-audit').addEventListener('click', (e) => {
      if (e.target.closest('#btnAuditToVerdict')) { state.tab = 'verdict'; render(); window.scrollTo({ top: 0, behavior: 'auto' }); return; }
      if (e.target.closest('#btnAuditReset')) { const f = auditedCats()[0]; if (f) state.cat = f.key; render(); return; }
      const chip = e.target.closest('button[data-cat]');
      if (chip) { selectCategory(chip.dataset.cat); return; }
    });

    // 주간 급변 탭 (전역 레이더)
    $('#view-wow').addEventListener('click', (e) => {
      const catBtn = e.target.closest('[data-wow-cat]');
      if (catBtn) {
        state.cat = catBtn.dataset.wowCat; state.mode = 'all'; state.wowOnly = true; state.brandQuery = ''; state.tab = 'verdict';
        render(); window.scrollTo({ top: 0, behavior: 'auto' }); return;
      }
      if (e.target.closest('#btnWowReset')) { state.wowQuery = ''; render(); return; }
    });
    $('#view-wow').addEventListener('input', (e) => {
      if (e.target && e.target.id === 'wowQuery') { state.wowQuery = e.target.value; renderWowList(); }
    });

    // 블라인드 근거 판결 탭
    $('#view-blind').addEventListener('click', (e) => {
      if (e.target.closest('#btnBlindToVerdict')) { state.tab = 'verdict'; render(); window.scrollTo({ top: 0, behavior: 'auto' }); return; }
      if (e.target.closest('#btnBlindReset')) { const f = auditedCats()[0]; if (f) state.cat = f.key; render(); return; }
      const chip = e.target.closest('button[data-cat]');
      if (chip) { selectCategory(chip.dataset.cat); return; }
      if (e.target.closest('#btnBlindAgain')) {
        const cat = CATMAP[state.cat];
        const ids = blindItems(cat).map((x) => x.modelId);
        state.blindSeed = (state.blindSeed || 0) + 1;
        state.blindPick = null;
        state.blindCat = cat.key;
        state.blindOrder = shuffleWith(ids, mulberry32(hashStr(cat.key + '|again|' + state.blindSeed)));
        render(); return;
      }
      const pickBtn = e.target.closest('[data-pick]');
      if (pickBtn) { state.blindPick = pickBtn.dataset.pick; render(); return; }
    });

    // 명예의 전당 클릭
    $('#view-hall').addEventListener('click', (e) => {
      const el = e.target.closest('[data-cat]');
      if (!el) return;
      state.tab = 'verdict'; state.cat = el.dataset.cat; state.mode = 'all';
      ensureAB();
      render();
      window.scrollTo({ top: 0, behavior: 'auto' });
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
    SURF = DATA.surfaces;
    CATS = DATA.categories;
    CATS.forEach((c) => { CATMAP[c.key] = c; STATS[c.key] = buildStats(c); });
    if (!CATMAP[state.cat]) state.cat = CATS[0].key;
    renderHero();
    renderPresets();
    renderCatSelect();
    parseUrl();
    if (!CATMAP[state.cat]) state.cat = CATS[0].key;
    if (!bound) { bindEvents(); bound = true; }
    ensureAB();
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
