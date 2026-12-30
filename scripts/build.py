#!/usr/bin/env python3
"""정적 사이트 생성기 — 「접수 마감 전에」 v10 (GenRank 개발 트랙 출품작 0151)

입력
  data/jury_data.json      GenRank.com API v2 주간 스냅샷 (측정 주 {WEEK}, 방법론 {METH}) — 값은 main()에서 채움
  data/prev_week.json      직전 측정 주 축약본 (주간 변동 비교용, fetch_genrank.py save-prev)
  data/exam_schedule.json  2027년 시험 일정(공식 공고 확인분) · 권장 학습시간 기준 · AI 추천 준비처 매핑

출력 (JavaScript 없이 열리는 정적 HTML)
  index.html                 정적 본문에 오늘(TODAY) 기준 판별표·수치·주간 변동·GenRank 링크·출처를 직접 렌더
  e/{시험}/index.html         시험 9종 — 2027 전 회차 일정 · 오늘 기준 판별 · AI 추천 준비처 · .ics
  c/{카테고리}/index.html     교육 카테고리 4곳 — GenRank 공식 순위 Top 15 · AI별 언급률 · AI 1순위
  q/{질문}/index.html        질문 4곳 — 6개 AI 실제 응답 발췌 · AI 1순위 브랜드 · 공식 1위 비교
  m/{AI}/index.html          AI 6곳 — 카테고리별 최다 언급 브랜드 · 질문별 1순위
  b/{카테고리}/{브랜드}/      교육 카테고리 Top 15 브랜드 60곳
  ics/{시험}.ics             2027 전 회차 캘린더 · ics/next-registrations.ics
  data/site_data.json          파생 데이터(검증·재현용)
  sitemap.xml · robots.txt · .nojekyll

실행:
    python3 scripts/build.py
"""
from __future__ import annotations

import html
import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = "https://lucyleeswiss-lab.github.io/genrank-ai-jury"
GR = "https://www.genrank.com/ko-kr"
BRAND = "접수 마감 전에"
TITLE = "접수 마감 전에 — AI 추천 자격증·어학원, 2027 시험일과 내 하루 공부시간으로 다시 짠 D-Day"
TAGLINE = "2027년 자격증·어학을 준비하는 직장인·취준생이 학원·인강 결제 전날 밤, AI 추천 1위보다 내 하루 공부시간과 다음 시험 접수일 기준 실제로 붙을 수 있는 조합을 확인하는 도구"
TODAY = date(2026, 12, 30)
AS_OF = TODAY.isoformat()
# 아래 5개는 main()에서 jury_data.json·prev_week.json 값으로 채운다(기본값은 현재 스냅샷)
WEEK = "2026-12-27"
PREV_WEEK = "2026-12-20"
METH = "7.3"
COLLECTED_UTC = "2026-12-26"
COLLECTION_ISO = "2026-12-26T16:29:18Z"
NEXT_REFRESH = "2027-01-03"
EDU_KEYS = [
    "services-education-certification",
    "services-education-language",
    "software-education-languages",
    "services-education-coding",
]
MODEL_SLUG = {
    "openai/gpt-6-luna": "gpt-6-luna",
    "serpapi/naver-ai-overview": "naver-ai-overview",
    "anthropic/claude-haiku-5.5": "claude-haiku-5.5",
    "google/gemini-3.5-flash-lite": "gemini-3.5-flash-lite",
    "serpapi/google-ai-overview": "google-ai-overview",
    "serpapi/naver-ai-mode": "naver-ai-mode",
}
# 질문 응답의 브랜드 표기와 카테고리 순위 브랜드 슬러그 연결 (표기 차이만 보정)
ALIAS = {
    "산타토익": "산타",
    "박문각 공무원": "박문각",
    "ybm어학원 신촌센터": "ybm-어학원",
    "시원스쿨랩 토익 기출 보카": "시원스쿨",
    "공무원 갤러리": "",
    "노량진 학원가": "",
    "한국공무원학원": "",
    "EBS 공무원": "",
    "넥스트공무원": "",
}
WD = ["월", "화", "수", "목", "금", "토", "일"]
GROUP_LABEL = {"tech": "국가기술자격", "gov": "공무원·한국사", "data": "데이터자격", "lang": "어학", "pro": "국가전문자격"}
GROUP_ORDER = ["tech", "gov", "data", "lang", "pro"]
BADGE_LABEL = {"ok": "추천", "warn": "주의", "next": "다음 회차", "pre": "공고 전"}
STALE_AFTER_DAYS = 8


def week_meta(jury):
    """공개 스냅샷 메타 — 브라우저가 5초 타임아웃으로 읽어 신선도(8일 만료)를 판단합니다."""
    ws = d_parse(jury["week_start"])
    return {
        "source": "GenRank.com API v2",
        "week_start": jury["week_start"],
        "previous_week": jury.get("previous_week"),
        "methodology_version": jury.get("methodology_version"),
        "generated_at": jury.get("generated_at"),
        "collection_completed_utc": (jury.get("latest_run") or {}).get("completed_at"),
        "build_as_of": TODAY.isoformat(),
        "next_refresh": (ws + timedelta(days=7)).isoformat(),
        "refresh_schedule": "매주 일요일 00:30 KST (토요일 15:30 UTC)",
        "stale_after_days": STALE_AFTER_DAYS,
        "site": SITE,
        "attribution": "Source: GenRank.com",
    }


# ────────────────────────────── 공통 유틸 ──────────────────────────────
def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def iso(s: str) -> date:
    return date.fromisoformat(s)


def d_parse(s: str) -> date:
    return date.fromisoformat(s)


def fmt_md(s: str) -> str:
    d = d_parse(s)
    return f"{d.month}/{d.day}({WD[d.weekday()]})"


def fmt_ymd(s: str) -> str:
    d = d_parse(s)
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"


def fmt_kr(s: str) -> str:
    d = d_parse(s)
    return f"{d.year}년 {d.month}월 {d.day}일({WD[d.weekday()]})"


def dday(n: int) -> str:
    if n == 0:
        return "D-DAY"
    if n > 0:
        return f"D-{n}"
    return f"D+{-n}"


def pct(m, t) -> int:
    return round(100 * m / t) if t else 0


def cat_url(key: str) -> str:
    return f"{GR}/c/{key}"


def q_url(slug: str) -> str:
    return f"{GR}/q/{slug}"


def e_url(slug: str) -> str:
    return f"{GR}/e/{quote(str(slug), safe='')}"


def slug_key(name: str) -> str:
    return str(name).strip().lower().replace(" ", "-")


# ────────────────────────────── 데이터 파생 ──────────────────────────────
def load_inputs():
    jury = json.loads((DATA / "jury_data.json").read_text(encoding="utf-8"))
    sched = json.loads((DATA / "exam_schedule.json").read_text(encoding="utf-8"))
    return jury, sched


def norm_entity(name: str, slug_map: dict) -> str:
    """질문 응답의 브랜드 표기를 카테고리 순위 브랜드 슬러그로 연결.
    괄호 부가설명("산타토익 (Santa TOEIC)")은 떼고 한 번 더 찾는다."""
    def _lookup(nm: str) -> str:
        raw = str(nm).strip()
        key = raw.lower().replace(" ", "")
        for a, b in ALIAS.items():
            if a.lower().replace(" ", "") == key:
                return b
        if raw in slug_map:
            return slug_map[raw]
        lk = raw.lower()
        for nm2, sl in slug_map.items():
            if nm2.lower() == lk or nm2.lower().replace(" ", "") == key:
                return sl
        return ""

    hit = _lookup(name)
    if hit:
        return hit
    import re as _re
    bare = _re.sub(r"\s*[\(（].*$", "", str(name).strip())
    if bare and bare != str(name).strip():
        return _lookup(bare)
    return ""


def build_edu(jury):
    surfaces = jury["surfaces"]
    model_ids = [s["model_id"] for s in surfaces]
    edu = {}
    for c in jury["categories"]:
        if c["key"] not in EDU_KEYS:
            continue
        duel = next(d for d in jury["duels"] if d["category_key"] == c["key"])
        rows = c["matrix"]["rows"]
        rank_by_slug = {x["slug"]: x for x in c.get("rankings", [])}
        slug_map = {r["name"]: r["slug"] for r in rows}

        # 질문 응답: AI별 1순위 / 상위 3위
        first_counts = Counter()
        top3_counts = Counter()
        first_by_model = {}
        alias_first_raw = Counter()
        for r in duel["responses"]:
            ents = sorted(r.get("entities") or [], key=lambda e: (e.get("rank") or 99))
            firsts = []
            for e in ents:
                if (e.get("rank") or 99) == 1:
                    alias_first_raw[e["name"]] += 1
                    nm = norm_entity(e["name"], slug_map)
                    if nm:
                        firsts.append(nm)
                        first_counts[nm] += 1
            first_by_model[r["model_id"]] = {
                "raw": [e["name"] for e in ents if (e.get("rank") or 99) == 1],
                "slugs": firsts,
            }
            for e in ents[:3]:
                nm = norm_entity(e["name"], slug_map)
                if nm:
                    top3_counts[nm] += 1

        out_rows = []
        model_top = {}
        for r in rows:
            cells = r.get("cells", {})
            models = {}
            for mid in model_ids:
                cell = cells.get(mid, {})
                t = cell.get("trials", 0)
                m = cell.get("mentions", 0)
                models[mid] = {"mentions": m, "trials": t, "pct": pct(m, t)}
            total = r.get("total", {})
            rk = rank_by_slug.get(r["slug"], {})
            prev_rank = rk.get("previous_rank", r.get("previous_rank"))
            out_rows.append({
                "rank": r["rank"],
                "prev": r.get("rank"),
                "previous_rank": prev_rank,
                "name": r["name"],
                "slug": r["slug"],
                "score": round(float(rk.get("score", r.get("score", 0)) or 0), 2),
                "mentions": total.get("mentions", 0),
                "trials": total.get("trials", 0),
                "pct": pct(total.get("mentions", 0), total.get("trials", 0)),
                "models": models,
                "ai_first": first_counts.get(r["slug"], 0),
                "ai_top3": top3_counts.get(r["slug"], 0),
                "prev_diff": ((prev_rank if prev_rank else r["rank"]) - r["rank"]),
            })
        # AI별 최다 언급 브랜드 (같으면 공식 순위가 높은 쪽)
        for mid in model_ids:
            best = max(out_rows, key=lambda x: (x["models"][mid]["pct"], x["models"][mid]["mentions"], -x["rank"]))
            model_top[mid] = {"slug": best["slug"], "name": best["name"], "rank": best["rank"],
                              "pct": best["models"][mid]["pct"], "mentions": best["models"][mid]["mentions"],
                              "trials": best["models"][mid]["trials"]}

        ranked_first_slugs = [slug for slug, _ in first_counts.most_common()]
        out_rows_sorted_first = sorted(first_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        responses = []
        for r in duel["responses"]:
            ents = sorted(r.get("entities") or [], key=lambda e: (e.get("rank") or 99))
            responses.append({
                "model_id": r["model_id"],
                "status": r.get("status"),
                "excerpt": r.get("excerpt") or "",
                "entities": ents[:8],
                "entities_total": r.get("entities_total") or len(ents),
                "citations_total": r.get("citations_total") or len(r.get("citations") or []),
                "citation_domains": sorted({c.get("domain", "") for c in (r.get("citations") or []) if c.get("domain")})[:4],
                "first_raw": first_by_model[r["model_id"]]["raw"],
                "first_slugs": first_by_model[r["model_id"]]["slugs"],
            })

        edu[c["key"]] = {
            "key": c["key"],
            "short": c.get("short"),
            "name": c["name"],
            "name_en": c.get("name_en"),
            "brands": c.get("brands"),
            "questions_count": c.get("questions_count"),
            "official_top": {"slug": out_rows[0]["slug"], "name": out_rows[0]["name"], "score": out_rows[0]["score"],
                             "pct": out_rows[0]["pct"]},
            "rows": out_rows,
            "row_by_slug": {r["slug"]: r for r in out_rows},
            "ai_first_counts": {k: v for k, v in first_counts.most_common()},
            "ai_first_raw": dict(alias_first_raw.most_common()),
            "ai_first_dist": out_rows_sorted_first,
            "model_top": model_top,
            "duel": {
                "slug": duel["slug"],
                "text": duel["text"],
                "intent": duel.get("intent"),
                "weeks_measured": duel.get("weeks_measured"),
                "week_start": duel.get("week_start"),
                "official_top": duel.get("official_top"),
                "responses": responses,
            },
        }
    return edu, surfaces


def load_prev_week():
    """직전 측정 주 축약본(data/prev_week.json — fetch_genrank.py save-prev가 만듦)."""
    p = DATA / "prev_week.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def build_weekly(jury, edu, prev):
    """v10 주간 변동 — 두 측정 주(직전 → 현재)의 GenRank API v2 스냅샷을 직접 비교해 계산한다.
    · 60개 카테고리 Top15 순위 변동(previous_rank)·1위 교체
    · 교육 4개 카테고리 순위 변동·AI 언급률 변동
    · 질문 4개 × AI 6곳 = 24개 응답의 1순위 변경(같은 브랜드 표기 차이는 제외)
    · 인용 도메인 의존도(네이버 도메인 비율)
    · AI 6곳 합의도(1순위 분포·공식 1위 일치 여부)"""
    surfaces = jury["surfaces"]
    model_ids = [s["model_id"] for s in surfaces]
    short = {s["model_id"]: s["short"] for s in surfaces}
    prev = prev or {}
    prev_cats = prev.get("categories", {}) or {}
    prev_duels = prev.get("duels", {}) or {}
    has_prev = bool(prev.get("week_start")) and prev.get("week_start") != jury["week_start"]

    rank_rows = 0
    rank_moved = 0
    cats_moved = 0
    top1_changed = []
    new_entrants = []
    movers_all = []
    for c in jury["categories"]:
        moved_here = 0
        for r in c.get("rankings") or []:
            rank_rows += 1
            pr = r.get("previous_rank")
            if pr is None:
                new_entrants.append({"cat": c.get("short"), "key": c["key"], "name": r["name"], "rank": r["rank"]})
            elif pr != r["rank"]:
                rank_moved += 1
                moved_here += 1
                movers_all.append({"cat": c.get("short"), "key": c["key"], "name": r["name"], "prev": pr, "rank": r["rank"], "delta": pr - r["rank"]})
        if moved_here:
            cats_moved += 1
        rk = c.get("rankings") or []
        if rk and rk[0].get("previous_rank") not in (None, 1):
            prev_name = rk[0]["name"]
            pc = prev_cats.get(c["key"], {}).get("rankings") or []
            if pc:
                prev_name = pc[0][1]
            top1_changed.append({"cat": c.get("short"), "key": c["key"], "from": prev_name, "to": rk[0]["name"]})
    movers_all.sort(key=lambda x: -x["delta"])
    risers = movers_all[:5]
    fallers = sorted(movers_all, key=lambda x: x["delta"])[:5]

    # 교육 4개 카테고리 — 순위 변동·AI 언급률 변동
    edu_movers = {}
    for k in EDU_KEYS:
        c = edu[k]
        pm = (prev_cats.get(k, {}) or {}).get("matrix") or []
        prev_cells = {row[0]: {x[0]: {"trials": x[1], "mentions": x[2]} for x in (row[4] or [])} for row in pm}
        mv = []
        for r in c["rows"]:
            pd = r.get("prev_diff", 0) or 0
            pcells = prev_cells.get(r["slug"], {})
            pt = sum(v["trials"] for v in pcells.values())
            pmn = sum(v["mentions"] for v in pcells.values())
            r["prev_pct"] = pct(pmn, pt) if pt else None
            r["mention_delta"] = (r["pct"] - r["prev_pct"]) if r["prev_pct"] is not None else None
            if pd:
                mv.append({"slug": r["slug"], "name": r["name"], "prev": r["previous_rank"], "rank": r["rank"], "delta": pd})
        mv.sort(key=lambda x: -abs(x["delta"]))
        edu_movers[k] = mv

    # AI 1순위 변경 (직전 주 duel top1 → 이번 주 duel 첫 엔티티) — 별칭 표기 차이는 제외
    ai_changes = []
    ai_alias = []
    ai_empty = []
    total_resp = 0
    for k in EDU_KEYS:
        c = edu[k]
        prev_d = prev_duels.get(k, {}) or {}
        prev_resp = prev_d.get("responses", {}) or {}
        prev_slug_map = {}
        pm = (prev_cats.get(k, {}) or {}).get("matrix") or []
        for row in pm:
            prev_slug_map[row[1]] = row[0]
        cur_slug_map = {row["name"]: row["slug"] for row in c["rows"]}
        merged_map = {**prev_slug_map, **cur_slug_map}
        for r in c["duel"]["responses"]:
            total_resp += 1
            mid = r["model_id"]
            r["prev_first"] = ((prev_resp.get(mid) or {}).get("top1"))
            cur_raw = r["first_raw"][0] if r.get("first_raw") else None
            pr = prev_resp.get(mid) or {}
            prev_raw = pr.get("top1")
            prev_norm = norm_entity(prev_raw, merged_map) if prev_raw else ""
            cur_norm = norm_entity(cur_raw, merged_map) if cur_raw else ""
            if prev_raw is None and cur_raw is None:
                continue
            if cur_raw is None:
                ai_empty.append({"cat": k, "cat_short": c["short"], "model_id": mid, "model": short[mid], "prev": prev_raw, "cur": None, "prev_norm": prev_norm})
                continue
            if prev_raw is None:
                ai_changes.append({"cat": k, "cat_short": c["short"], "model_id": mid, "model": short[mid], "prev": None, "prev_norm": "", "cur": cur_raw, "cur_norm": cur_norm})
                continue
            same = (prev_norm and cur_norm and prev_norm == cur_norm) or (prev_raw.strip().lower() == cur_raw.strip().lower())
            if same:
                if prev_raw.strip().lower() != cur_raw.strip().lower():
                    ai_alias.append({"cat": k, "cat_short": c["short"], "model_id": mid, "model": short[mid], "prev": prev_raw, "cur": cur_raw})
            else:
                ai_changes.append({"cat": k, "cat_short": c["short"], "model_id": mid, "model": short[mid], "prev": prev_raw, "prev_norm": prev_norm, "cur": cur_raw, "cur_norm": cur_norm})

    changed_pairs = {(x["cat"], x["model_id"]) for x in ai_changes}
    for k in EDU_KEYS:
        for r in edu[k]["duel"]["responses"]:
            r["first_changed"] = (k, r["model_id"]) in changed_pairs

    # 브랜드별 이번 주 1순위 획득/상실 (교육 4개 카테고리)
    gain = {k: {} for k in EDU_KEYS}
    lost = {k: {} for k in EDU_KEYS}
    for ch in ai_changes:
        k = ch["cat"]
        if ch.get("cur_norm"):
            gain[k].setdefault(ch["cur_norm"], []).append(ch["model"])
        if ch.get("prev_norm"):
            lost[k].setdefault(ch["prev_norm"], []).append(ch["model"])
    for k in EDU_KEYS:
        for r in edu[k]["rows"]:
            r["first_gained"] = gain[k].get(r["slug"], [])
            r["first_lost"] = lost[k].get(r["slug"], [])

    # 인용 도메인 의존도 — 교육 4개 질문의 실제 인용 목록에서 네이버 도메인 비율
    cit = {mid: {"domains": 0, "naver": 0, "responses": 0} for mid in model_ids}
    cit_rows = []
    for k in EDU_KEYS:
        for r in edu[k]["duel"]["responses"]:
            mid = r["model_id"]
            doms = r.get("citation_domains") or []
            cit[mid]["domains"] += len(doms)
            cit[mid]["naver"] += sum(1 for d in doms if "naver.com" in d)
            if doms:
                cit[mid]["responses"] += 1
            cit_rows.append({"cat": k, "cat_short": edu[k]["short"], "model_id": mid, "n": len(doms), "naver": sum(1 for d in doms if "naver.com" in d)})
    citation = []
    for s in surfaces:
        mid = s["model_id"]
        v = cit[mid]
        citation.append({"model_id": mid, "short": s["short"], "slug": MODEL_SLUG.get(mid, mid), "group": s.get("group"),
                         "domains": v["domains"], "naver": v["naver"], "pct": pct(v["naver"], v["domains"]) if v["domains"] else None})

    # AI 6곳 합의도 — 카테고리별 1순위 분포·공식 1위의 1순위 수·가중 언급률
    wsum = sum((s.get("weight") or 0) for s in surfaces) or 1
    for k in EDU_KEYS:
        c = edu[k]
        for r in c["rows"]:
            wp = sum(((s.get("weight") or 0) * r["models"][s["model_id"]]["pct"]) for s in surfaces) / wsum
            r["weighted_pct"] = round(wp, 1)
            r["models_mention"] = sum(1 for s in surfaces if r["models"][s["model_id"]]["mentions"] > 0)
        top1 = c["ai_first_dist"][0] if c["ai_first_dist"] else (None, 0)
        c["top_first"] = {"slug": top1[0], "name": c["row_by_slug"][top1[0]]["name"] if top1[0] in c["row_by_slug"] else (top1[0] or "—"), "count": top1[1]}
        _rawset = set()
        _smap = {row["name"]: row["slug"] for row in c["rows"]}
        for _r in c["duel"]["responses"]:
            for _n in (_r.get("first_raw") or []):
                _nm = norm_entity(_n, _smap) or _n.strip()
                _rawset.add(_nm)
        c["first_distinct"] = len(_rawset)
        off = c["official_top"]
        off_row = c["row_by_slug"][off["slug"]]
        c["official_matches_top_first"] = bool(top1[0]) and off_row["ai_first"] > 0 and off_row["ai_first"] >= top1[1]

    weekly = {
        "week": jury["week_start"], "prev_week": jury.get("previous_week"), "prev_data_week": prev.get("week_start"),
        "has_prev": has_prev, "categories": len(jury["categories"]), "rank_rows": rank_rows, "rank_moved": rank_moved,
        "cats_moved": cats_moved, "top1_changed": top1_changed, "new_entrants": new_entrants[:8], "new_entrants_total": len(new_entrants),
        "risers": risers, "fallers": fallers, "edu_movers": edu_movers,
        "ai_changes": ai_changes, "ai_alias": ai_alias, "ai_empty": ai_empty, "ai_total_resp": total_resp,
        "citation": citation,
    }
    return weekly


def eval_judge(exam, rnd, today: date, h: float):
    """판별 규칙 — 화면·문서에 그대로 적힌 규칙만 사용한다."""
    if exam.get("date_status") == "공고 전" or not rnd:
        return {"badge": "pre", "label": BADGE_LABEL["pre"], "reason": "시행기관 2027년 일정 공고 전 — 공고되면 계산합니다.",
                "days": None, "reg_days": None, "avail": None, "req": exam["recommended_hours"], "ratio": None,
                "deadline_days": None, "short": 0}
    ex = d_parse(rnd["exam_date"])
    reg_end = d_parse(rnd["reg_end"])
    days = (ex - today).days
    reg_days = (reg_end - today).days
    eff_end = d_parse(rnd.get("alt_reg_end") or rnd["reg_end"])
    if eff_end < reg_end:
        eff_end = reg_end
    deadline_days = (eff_end - today).days
    avail = round(days * h)
    req = exam["recommended_hours"]
    ratio = avail / req if req else 0
    if avail < req:
        badge = "next"
        reason = f"확보 {avail}h < 권장 {req}h — {req - avail}h 부족"
    elif ratio < 1.2:
        badge = "warn"
        reason = f"확보 {avail}h ≥ 권장 {req}h이지만 여유 20% 미만({round(ratio * 100)}%)"
    elif reg_days < 0:
        badge = "warn"
        reason = f"정기접수 마감(D{reg_days}) · 추가접수 D-{deadline_days}만 남음"
    elif reg_days < 14:
        badge = "warn"
        reason = f"확보 {avail}h ≥ 권장×1.2이지만 원서접수 마감이 D-{reg_days}(14일 미만)"
    else:
        badge = "ok"
        reason = f"확보 {avail}h ≥ 권장 {req}h×1.2({round(req * 1.2)}h) · 접수 마감 D-{reg_days}"
    return {
        "badge": badge, "label": BADGE_LABEL[badge], "reason": reason, "days": days, "reg_days": reg_days,
        "avail": avail, "req": req, "ratio": round(ratio, 3), "deadline_days": deadline_days,
        "short": max(0, req - avail),
    }


def next_round_index(exam, today: date):
    for i, r in enumerate(exam.get("rounds") or []):
        eff = d_parse(r.get("alt_reg_end") or r["reg_end"])
        if eff < d_parse(r["reg_end"]):
            eff = d_parse(r["reg_end"])
        if eff >= today and d_parse(r["exam_date"]) >= today:
            return i
    return None


def enrich_exams(sched, edu, surfaces):
    exams = []
    for e in sched["exams"]:
        ex = dict(e)
        g = ex.get("genrank") or {}
        ck = g.get("category_key")
        prep_out = []
        for p in ex.get("prep", []):
            slug = p["slug"]
            cat = edu.get(ck)
            row = cat["row_by_slug"].get(slug) if cat else None
            used_cat = ck
            if row is None:
                for k, c in edu.items():
                    if slug in c["row_by_slug"]:
                        row = c["row_by_slug"][slug]
                        used_cat = k
                        break
            if row is None:
                continue
            prep_out.append({
                "slug": slug,
                "name": row["name"],
                "category_key": used_cat,
                "category_name": edu[used_cat]["name"],
                "rank": row["rank"],
                "score": row["score"],
                "pct": row["pct"],
                "ai_first": row["ai_first"],
                "ai_top3": row["ai_top3"],
                "ai_first_out_of": len(surfaces),
                "verified": p.get("verified", ""),
                # v10 주간 변동 필드
                "prev_rank": row.get("previous_rank"),
                "rank_delta": row.get("prev_diff", 0) or 0,
                "prev_pct": row.get("prev_pct"),
                "mention_delta": row.get("mention_delta"),
                "first_gained": row.get("first_gained", []),
                "first_lost": row.get("first_lost", []),
                "weighted_pct": row.get("weighted_pct"),
            })
        # 같은 카테고리 안의 브랜드라도 질문(duel)의 1순위 수는 카테고리별 값으로 동일
        ex["prep_resolved"] = prep_out
        exams.append(ex)
    return exams


def josa(word, with_b, without_b):
    """받침에 맞는 조사 — '공단기' + 를 / '에듀윌' + 을"""
    w = str(word or "").strip()
    if not w:
        return without_b
    ch = w[-1]
    o = ord(ch)
    if 0xAC00 <= o <= 0xD7A3:
        return with_b if (o - 0xAC00) % 28 else without_b
    return without_b


def build_facts(edu, weekly=None):
    """숨은 사실 4 — 모든 수치·문장을 이번 측정 주 데이터에서 직접 계산한다(지난 주 값은 weekly에서)."""
    weekly = weekly or {}
    cert = edu["services-education-certification"]
    lang = edu["services-education-language"]
    lapp = edu["software-education-languages"]
    code = edu["services-education-coding"]
    changes = weekly.get("ai_changes") or []
    alias = weekly.get("ai_alias") or []

    def change_txt(key):
        ch = [x for x in changes if x["cat"] == key]
        if not ch:
            return ""
        parts = " · ".join(f"{x['model']}: {x['prev'] or '—'} → {x['cur']}" for x in ch)
        al = [x for x in alias if x["cat"] == key]
        al_txt = f" (같은 브랜드 표기만 바뀐 응답 {len(al)}개 제외)" if al else ""
        return f" 이번 주(측정 주 {WEEK})에는 지난주와 1순위가 달라진 응답이 {len(ch)}개입니다 — {parts}.{al_txt}"

    facts = []
    # 1) 자격증·공무원 학원 — 공식 1위 vs 질문 AI 1순위
    top1_slug, top1_n = cert["ai_first_dist"][0] if cert["ai_first_dist"] else (None, 0)
    top1_row = cert["row_by_slug"].get(top1_slug)
    top1_name = top1_row["name"] if top1_row else (top1_slug or "—")
    off = cert["official_top"]
    off_row = cert["row_by_slug"][off["slug"]]
    facts.append({
        "key": "cert",
        "eyebrow": f"공무원 및 자격증 학원 · '{cert['duel']['text']}'",
        "num": f"{top1_n}/6",
        "numlabel": f"AI 1순위 = {top1_name}",
        "title": f"AI 6곳 중 {top1_n}곳이 {top1_name}{josa(top1_name, '을', '를')} 1순위로 꼽았다 — GenRank 공식 1위는 {off['name']} ({off_row['ai_first']}/6)",
        "body": (f"이 질문의 6개 AI 응답에서 1순위로 가장 많이 꼽힌 곳은 {top1_name}({top1_n}/6)입니다. "
                 f"GenRank 종합 1위 {off['name']}{josa(off['name'], '은', '는')} 점수 {off['score']:.1f}·언급률 {off['pct']}%·가중 언급률 {off_row['weighted_pct']}%로 1위이고 "
                 f"6개 AI 중 {off_row['models_mention']}곳이 언급했지만, 이 질문에서 1순위로 꼽힌 횟수는 {off_row['ai_first']}/6, 상위 3위 안에 든 것도 {off_row['ai_top3']}/6뿐입니다."
                 + change_txt(cert["key"])),
        "cat": cert["key"], "q": cert["duel"]["slug"],
        "metrics": [
            (f"{top1_name} AI 1순위", f"{top1_n}/6"),
            (f"{off['name']} AI 1순위", f"{off_row['ai_first']}/6"),
            (f"{off['name']} GenRank 점수", f"{off['score']:.1f}"),
            (f"{off['name']} 언급률", f"{off['pct']}%"),
        ],
    })

    # 2) 언어 학습 앱 — 공식 1위 듀오링고 vs '토익 공부 앱' 질문 AI 1순위
    duo = lapp["row_by_slug"].get("듀오링고")
    if duo is None:
        duo = lapp["rows"][0]
    top_first_slug, top_first_n = lapp["ai_first_dist"][0] if lapp["ai_first_dist"] else (None, 0)
    tf_row = lapp["row_by_slug"].get(top_first_slug)
    tf_name = tf_row["name"] if tf_row else (top_first_slug or "—")
    top_models = sum(1 for mid, mt in lapp["model_top"].items() if mt["slug"] == duo["slug"])
    facts.append({
        "key": "toeic-app",
        "eyebrow": f"언어 학습 앱 · '{lapp['duel']['text']}'",
        "num": f"{duo['ai_first']}/6",
        "numlabel": f"토익 질문에서 {duo['name']} AI 1순위",
        "title": f"GenRank 언어 학습 앱 1위 {duo['name']}, 이 질문에서 AI 1순위는 {duo['ai_first']}/6 — 1순위는 {tf_name} {top_first_n}/6",
        "body": (f"{duo['name']}{josa(duo['name'], '은', '는')} '언어 학습 앱' 카테고리 공식 1위(점수 {duo['score']:.1f}, 언급률 {duo['pct']}%)이고 6개 AI 중 {top_models}곳이 가장 많이 언급한 브랜드입니다. "
                 f"그런데 이 질문의 6개 답변에서 {duo['name']}{josa(duo['name'], '을', '를')} 1순위로 꼽은 AI는 {duo['ai_first']}곳, 상위 3위 안에 넣은 AI도 {duo['ai_top3']}곳입니다. "
                 f"대신 1순위로 가장 많이 꼽힌 곳은 {tf_name}({top_first_n}/6)입니다."
                 + change_txt(lapp["key"])),
        "cat": lapp["key"], "q": lapp["duel"]["slug"],
        "metrics": [
            (f"{duo['name']} GenRank 점수", f"{duo['score']:.1f}"),
            (f"{duo['name']} 언급률", f"{duo['pct']}%"),
            (f"질문 {duo['name']} 1순위", f"{duo['ai_first']}/6"),
            (f"질문 {tf_name} 1순위", f"{top_first_n}/6"),
        ],
    })

    # 3) 외국어학원 — 공식 1위 파고다어학원 vs 스페인어·프랑스어 질문
    pag = lang["row_by_slug"].get("파고다어학원") or lang["rows"][0]
    dist = lang["ai_first_dist"]
    raw_dist = sorted(lang["ai_first_raw"].items(), key=lambda kv: (-kv[1], kv[0]))
    dist_txt = ", ".join(f"{nm} {n}곳" for nm, n in raw_dist[:8]) or "1순위로 꼽힌 브랜드 없음"
    dist_n = len(lang["ai_first_raw"])
    top_models_lang = sum(1 for mid, mt in lang["model_top"].items() if mt["slug"] == pag["slug"])
    facts.append({
        "key": "lang-school",
        "eyebrow": f"외국어학원 · '{lang['duel']['text']}'",
        "num": f"{pag['ai_first']}/6",
        "numlabel": f"{pag['name']} AI 1순위",
        "title": f"외국어학원 공식 1위 {pag['name']} — 이 질문의 AI 1순위는 {pag['ai_first']}/6, {dist_n}개 브랜드로 갈렸다",
        "body": (f"{pag['name']}{josa(pag['name'], '은', '는')} GenRank 외국어학원 1위(점수 {pag['score']:.1f}, 언급률 {pag['pct']}%)이고 6개 AI 중 {top_models_lang}곳이 가장 많이 언급했으며, "
                 f"이 질문에서 1순위로 꼽은 AI는 {pag['ai_first']}곳입니다. AI 1순위는 {dist_txt}으로 갈렸습니다."
                 + change_txt(lang["key"])),
        "cat": lang["key"], "q": lang["duel"]["slug"],
        "metrics": [
            (f"{pag['name']} GenRank 점수", f"{pag['score']:.1f}"),
            (f"{pag['name']} 언급률", f"{pag['pct']}%"),
            ("스페인어·프랑스어 질문 1순위", f"{pag['ai_first']}/6"),
            ("AI 1순위가 갈린 곳", f"{dist_n}곳"),
        ],
    })

    # 4) 코딩 부트캠프 — 한국 부트캠프 1순위 AI 수 vs Claude의 미국 나열
    ssafy = code["row_by_slug"].get("삼성청년sw아카데미") or code["rows"][0]
    claude_id = "anthropic/claude-haiku-5.5"
    claude_resp = next((r for r in code["duel"]["responses"] if r["model_id"] == claude_id), None)
    us_names = {"App Academy", "Hack Reactor", "Springboard", "General Assembly", "Lambda School"}
    kr_first = 0
    us_first = []
    no_first = 0
    for r in code["duel"]["responses"]:
        fr = (r.get("first_raw") or [None])[0]
        if not fr:
            no_first += 1
            continue
        if fr in us_names:
            us_first.append(r["model_id"])
        else:
            kr_first += 1
    first_slug, first_n = code["ai_first_dist"][0] if code["ai_first_dist"] else (None, 0)
    first_name = code["row_by_slug"][first_slug]["name"] if first_slug in code["row_by_slug"] else (first_slug or "—")
    claude_first = (claude_resp.get("first_raw") or ["—"])[0] if claude_resp else "—"
    facts.append({
        "key": "coding",
        "eyebrow": f"코딩 부트캠프 · '{code['duel']['text']}'",
        "num": f"{ssafy['ai_first']}/6",
        "numlabel": f"{ssafy['name']} AI 1순위",
        "title": f"{kr_first}개 AI는 한국 부트캠프를 1순위로 꼽았다 — Claude Haiku 5.5만 {claude_first} 등 미국 부트캠프를 나열" + (f" (1순위 판정 없음 {no_first}곳)" if no_first else ""),
        "body": (f"6개 AI 중 {kr_first}곳의 1순위는 한국 부트캠프였습니다(" + (f"{first_name} {first_n}/6)" if first_name == ssafy["name"] else f"{first_name} {first_n}/6, {ssafy['name']} {ssafy['ai_first']}/6)") + ". "
                 f"Claude Haiku 5.5는 {claude_first}{josa(claude_first, '을', '를')} 1순위로 꼽고 부트캠프 {claude_resp['entities_total'] if claude_resp else 0}곳을 나열했습니다." + (f" 나머지 {no_first}곳은 응답에 1순위 판정이 없었습니다." if no_first else "") + " "
                 f"GenRank 공식 1위 {ssafy['name']}의 점수는 {ssafy['score']:.1f}, 언급률 {ssafy['pct']}%입니다."
                 + change_txt(code["key"])),
        "cat": code["key"], "q": code["duel"]["slug"],
        "metrics": [
            (f"{ssafy['name']} GenRank 점수", f"{ssafy['score']:.1f}"),
            (f"{ssafy['name']} 언급률", f"{ssafy['pct']}%"),
            ("한국 부트캠프 1순위 AI", f"{kr_first}/6"),
            (f"Claude가 나열한 부트캠프", f"{claude_resp['entities_total'] if claude_resp else 0}곳"),
        ],
    })
    return facts


def registration_events(exams, today: date, limit=8):
    ev = []
    for e in exams:
        idx = next_round_index(e, today)
        if idx is None:
            continue
        r = e["rounds"][idx]
        rs = d_parse(r["reg_start"])
        re_ = d_parse(r["reg_end"])
        if rs >= today:
            ev.append({"date": r["reg_start"], "days": (rs - today).days, "kind": "접수 시작", "exam": e, "round": r})
        if re_ >= today:
            ev.append({"date": r["reg_end"], "days": (re_ - today).days, "kind": "접수 마감", "exam": e, "round": r})
        alt = r.get("alt_reg_end")
        if alt and d_parse(alt) >= today:
            ev.append({"date": alt, "days": (d_parse(alt) - today).days, "kind": r.get("alt_label") or "추가접수 마감", "exam": e, "round": r})
    ev.sort(key=lambda x: (x["days"], 0 if x["kind"] == "접수 마감" else 1))
    return ev[:limit]


# ────────────────────────────── ICS ──────────────────────────────
def ics_fold(line: str) -> str:
    out = []
    b = line.encode("utf-8")
    if len(b) <= 75:
        return line
    cur = b""
    for ch in line:
        cb = ch.encode("utf-8")
        if len(cur) + len(cb) > 73:
            out.append(cur.decode("utf-8"))
            cur = b" " + cb
        else:
            cur += cb
    if cur:
        out.append(cur.decode("utf-8"))
    return "\r\n".join(out)


def ics_escape(s: str) -> str:
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_event(uid, start: date, summary, desc, days=1, transp="TRANSPARENT"):
    dt = start.strftime("%Y%m%d")
    end = (start + timedelta(days=days)).strftime("%Y%m%d")
    return "\r\n".join([
        "BEGIN:VEVENT",
        f"UID:{uid}@genrank-ai-jury",
        "DTSTAMP:20261223T000000Z",
        f"DTSTART;VALUE=DATE:{dt}",
        f"DTEND;VALUE=DATE:{end}",
        f"SUMMARY:{ics_escape(summary)}",
        f"DESCRIPTION:{ics_escape(desc)}",
        f"TRANSP:{transp}",
        "BEGIN:VALARM",
        "TRIGGER:-P1D",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{ics_escape(summary)}",
        "END:VALARM",
        "END:VEVENT",
    ])


def exam_ics(exam) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//genrank-ai-jury//v9//KO",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{ics_escape('접수 마감 전에 · ' + exam['name'])}",
        "X-WR-TIMEZONE:Asia/Seoul",
    ]
    for i, r in enumerate(exam.get("rounds") or []):
        lab = f"{exam['name']} {r['label']}"
        pagelink = f"{SITE}/e/{exam['slug']}/"
        src = f"출처: {exam['source_name']} · 확인일 {exam['checked_at']} · GenRank.com(측정 주 {WEEK})"
        lines.append(ics_event(f"{exam['slug']}-{i}-regstart", d_parse(r["reg_start"]), f"[접수 마감 전에] {lab} 원서접수 시작",
                               f"{exam['issuer']} · 원서접수 {r['reg_start']} ~ {r['reg_end']} ({r.get('reg_time', '')})\n{pagelink}\n{src}"))
        lines.append(ics_event(f"{exam['slug']}-{i}-regend", d_parse(r["reg_end"]), f"[접수 마감 전에] {lab} 원서접수 마감",
                               f"마감 {r['reg_end']} {r.get('reg_time', '')} — 이 날을 놓치면 다음 회차로 넘어갑니다.\n{pagelink}\n{src}"))
        if r.get("alt_reg_end"):
            lines.append(ics_event(f"{exam['slug']}-{i}-altstart", d_parse(r["alt_reg_start"]), f"[접수 마감 전에] {lab} {r.get('alt_label') or '추가접수'} 시작",
                                   f"추가접수 {r['alt_reg_start']} ~ {r['alt_reg_end']}\n{pagelink}"))
            lines.append(ics_event(f"{exam['slug']}-{i}-altend", d_parse(r["alt_reg_end"]), f"[접수 마감 전에] {lab} {r.get('alt_label') or '추가접수'} 마감",
                                   f"추가접수 마감 {r['alt_reg_end']} {r.get('alt_time', r.get('alt_reg_time', ''))}\n{pagelink}"))
        ex_end = d_parse(r.get("exam_end") or r["exam_date"])
        span = (ex_end - d_parse(r["exam_date"])).days + 1
        lines.append(ics_event(f"{exam['slug']}-{i}-exam", d_parse(r["exam_date"]), f"[접수 마감 전에] {lab} 시험일 ({exam['stage_label']})",
                               f"{exam['name']} {r['label']} · {r['exam_date']}" + (f" ~ {r['exam_end']}" if span > 1 else "") + f"\n{r.get('note', '')}\n{pagelink}\n{src}", days=span, transp="OPAQUE"))
        if r.get("result_date"):
            lines.append(ics_event(f"{exam['slug']}-{i}-result", d_parse(r["result_date"]), f"[접수 마감 전에] {lab} 합격 발표",
                                   f"{exam['name']} {r['label']} 결과 발표일\n{pagelink}\n{src}"))
        s2 = r.get("second")
        if s2:
            if s2.get("reg_start"):
                lines.append(ics_event(f"{exam['slug']}-{i}-s2reg", d_parse(s2["reg_start"]), f"[접수 마감 전에] {lab} {s2['label']} 원서접수 시작",
                                       f"{s2['label']} 접수 {s2['reg_start']} ~ {s2['reg_end']}\n{pagelink}"))
                lines.append(ics_event(f"{exam['slug']}-{i}-s2regend", d_parse(s2["reg_end"]), f"[접수 마감 전에] {lab} {s2['label']} 원서접수 마감",
                                       f"{s2['label']} 접수 마감 {s2['reg_end']}\n{pagelink}"))
            lines.append(ics_event(f"{exam['slug']}-{i}-s2exam", d_parse(s2["exam_date"]), f"[접수 마감 전에] {lab} {s2['label']} 시험일",
                                   f"{exam['name']} {r['label']} {s2['label']} 시험일 {s2['exam_date']}" + (f" ~ {s2['exam_end']}" if s2.get("exam_end") else "") + f"\n{pagelink}", transp="OPAQUE"))
            if s2.get("result_date"):
                lines.append(ics_event(f"{exam['slug']}-{i}-s2result", d_parse(s2["result_date"]), f"[접수 마감 전에] {lab} 최종 합격 발표",
                                       f"{exam['name']} {r['label']} 최종 발표 {s2['result_date']}\n{pagelink}"))
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def next_ics(exams, today: date) -> str:
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//genrank-ai-jury//v9//KO", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:접수 마감 전에 · 2027 다음 원서접수", "X-WR-TIMEZONE:Asia/Seoul",
    ]
    for e in exams:
        idx = next_round_index(e, today)
        if idx is None:
            continue
        r = e["rounds"][idx]
        lab = f"{e['name']} {r['label']}"
        src = f"출처: {e['source_name']} · 확인일 {e['checked_at']}"
        if d_parse(r["reg_start"]) >= today:
            lines.append(ics_event(f"next-{e['slug']}-start", d_parse(r["reg_start"]), f"[접수 마감 전에] {lab} 원서접수 시작",
                                   f"{e['issuer']} · 접수 {r['reg_start']} ~ {r['reg_end']} ({r.get('reg_time', '')})\n{SITE}/e/{e['slug']}/\n{src}"))
        lines.append(ics_event(f"next-{e['slug']}-end", d_parse(r["reg_end"]), f"[접수 마감 전에] {lab} 원서접수 마감",
                               f"마감 {r['reg_end']} {r.get('reg_time', '')}\n{SITE}/e/{e['slug']}/\n{src}"))
        ex_end = d_parse(r.get("exam_end") or r["exam_date"])
        span = (ex_end - d_parse(r["exam_date"])).days + 1
        lines.append(ics_event(f"next-{e['slug']}-exam", d_parse(r["exam_date"]), f"[접수 마감 전에] {lab} 시험일 ({e['stage_label']})",
                               f"{e['name']} {r['label']} {r['exam_date']}\n{SITE}/e/{e['slug']}/\n{src}", days=span, transp="OPAQUE"))
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


# ────────────────────────────── HTML 조각 ──────────────────────────────
def head(title, desc, path, depth=0, og_title=None, extra_ld=None):
    p = "../" * depth
    url = f"{SITE}/{path}" if path else f"{SITE}/"
    og = og_title or title
    ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "접수 마감 전에",
        "url": f"{SITE}/",
        "applicationCategory": "EducationalApplication",
        "operatingSystem": "Any",
        "inLanguage": "ko-KR",
        "description": desc,
        "isPartOf": {"@type": "CreativeWork", "name": "GenRank 개발 트랙 출품작 0151", "url": "https://www.genrank.com/ko-kr/contest"},
        "citation": f"GenRank.com 주간 인덱스 (측정 주 {WEEK}, API v2)",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
    }
    lds = [ld] + (extra_ld or [])
    ld_html = "\n".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in lds)
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="접수 마감 전에">
<meta property="og:title" content="{esc(og)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/assets/og-image.png">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(og)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{SITE}/assets/og-image.png">
<meta name="theme-color" content="#14202E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;800;900&family=Noto+Serif+KR:wght@700;900&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{p}assets/styles.css">
{ld_html}
</head>
<body>
<a class="skip-link" href="#main">본문으로 건너뛰기</a>
"""


def topbar(depth=0, active=""):
    p = "../" * depth
    return f"""<header class="topbar">
  <div class="wrap topbar-inner">
    <a class="brand" href="{p or './'}">
      <span class="brand-seal" aria-hidden="true">D-DAY</span>
      <span class="brand-text"><strong>접수 마감 전에</strong><span>공부시간 × 권장시간 × 접수 마감 판별 계산기</span></span>
    </a>
    <div class="topbar-meta">
      <span class="week-tag">기준일 <b>{AS_OF}</b></span>
      <span class="week-tag">측정 주 <b>{WEEK}</b></span>
      <span class="week-tag">다음 갱신 <b>{NEXT_REFRESH}</b></span>
      <a class="src-link" href="{GR}" target="_blank" rel="noopener">출처: GenRank.com ↗</a>
    </div>
  </div>
</header>
"""


def footer(depth=0):
    p = "../" * depth
    return f"""<footer class="site-footer">
  <div class="wrap footer-inner">
    <div class="foot-brand">
      <strong>접수 마감 전에</strong>
      <p>2027년 자격증·어학을 준비하는 직장인·취준생이 학원·인강 결제 전날 밤, AI 추천 1위보다 내 하루 공부시간과 다음 시험 접수일 기준 실제로 붙을 수 있는 조합을 확인하는 도구.</p>
    </div>
    <div class="foot-cols">
      <div><b>데이터</b><span>GenRank.com 주간 인덱스(API v2) · 측정 주 {WEEK} · 방법론 {METH}</span><span>교육 카테고리 4곳 · 질문 4개의 6개 AI 응답 24개 · 브랜드 Top 15 × 4</span><span>마지막 수집 {COLLECTED_UTC} UTC · 다음 갱신 {NEXT_REFRESH} · 8일 경과 시 만료 경고</span></div>
      <div><b>일정 출처</b><span>한국산업인력공단(Q-Net) · 인사혁신처 · 국사편찬위원회 · 대한상공회의소 · 한국데이터산업진흥원 · YBM 한국TOEIC위원회 · JLPT 한국실시위원회</span><span>확인일 2026-12-23 · 일정·수수료는 접수 전 시행기관 공고 확인</span></div>
      <div><b>고지</b><span>권장 학습시간은 공식 기준이 아닌 이 도구의 가정입니다.</span><span>GenRank 개발 트랙 출품작 0151 · <a href="{SITE}/" target="_blank" rel="noopener">lucyleeswiss-lab.github.io/genrank-ai-jury</a></span></div>
    </div>
  </div>
</footer>
"""


def badge(kind, text=None):
    return f'<span class="badge badge-{kind}">{esc(text or BADGE_LABEL[kind])}</span>'


def tl_chart(exams, today: date):
    """2027 연간 타임라인 — 접수 기간 막대 · 시험일 점 · 발표일 점."""
    y0 = date(2027, 1, 1)
    y1 = date(2027, 12, 31)
    total = (y1 - y0).days + 1

    def x(s: str) -> float:
        d = d_parse(s)
        d = max(y0, min(y1, d))
        return (d - y0).days / total * 100

    months = "".join(f'<span class="tl-month">{m}월</span>' for m in range(1, 13))
    rows = []
    for e in exams:
        bars = []
        dots = []
        for r in e.get("rounds") or []:
            a = max(y0, d_parse(r["reg_start"]))
            b = min(y1, d_parse(r["reg_end"]) + timedelta(days=1))
            if b > a:
                left = x(a.isoformat())
                w = max(0.35, x(b.isoformat()) - left)
                lbl = f"{e['short']} {r['label']} 접수 {r['reg_start']}~{r['reg_end']}"
                bars.append(f'<span class="tl-bar" style="left:{left:.2f}%;width:{w:.2f}%" title="{esc(lbl)}"></span>')
            exd = d_parse(r["exam_date"])
            if y0 <= exd <= y1:
                dots.append(f'<span class="tl-dot" style="left:{x(r["exam_date"]):.2f}%" title="{esc(e["short"] + " " + r["label"] + " 시험 " + r["exam_date"])}"></span>')
            if r.get("result_date"):
                rd = d_parse(r["result_date"])
                if y0 <= rd <= y1:
                    dots.append(f'<span class="tl-dot tl-dot-res" style="left:{x(r["result_date"]):.2f}%" title="{esc(e["short"] + " " + r["label"] + " 발표 " + r["result_date"])}"></span>')
            s2 = r.get("second")
            if s2 and s2.get("exam_date"):
                exd2 = d_parse(s2["exam_date"])
                if y0 <= exd2 <= y1:
                    dots.append(f'<span class="tl-dot tl-dot-2" style="left:{x(s2["exam_date"]):.2f}%" title="{esc(e["short"] + " " + r["label"] + " " + s2["label"] + " " + s2["exam_date"])}"></span>')
        ref_note = ""
        if not e.get("rounds"):
            ref_note = '<span class="tl-none">2027 공고 전 (2026년: 7/5 · 12/6 시험)</span>'
        rows.append(f"""<div class="tl-row"><a class="tl-label" href="e/{e['slug']}/"><b>{esc(e['short'])}</b><span>{esc(GROUP_LABEL.get(e['group_key'], ''))}</span></a><div class="tl-track">{''.join(bars)}{''.join(dots)}{ref_note}</div></div>""")
    legend = f"""<div class="tl-legend"><span><i class="lg-bar"></i> 원서접수 기간</span><span><i class="lg-dot"></i> 시험일</span><span><i class="lg-dot lg-2"></i> 실기·면접</span><span><i class="lg-dot lg-res"></i> 합격 발표</span><span class="tl-note">가로로 스크롤해 2027년 1~12월을 볼 수 있습니다 · 오늘 {AS_OF}은 달력 왼쪽 밖(출발선)</span></div>"""
    return f"""<div class="timeline-wrap"><div class="timeline"><div class="tl-head"><span class="tl-label">시험</span><div class="tl-track tl-months">{months}</div></div><div class="tl-today"><span class="tl-today-flag">출발선 {AS_OF}</span></div>{''.join(rows)}</div>{legend}</div>"""


def prep_links(exam):
    out = []
    preps = exam["prep_resolved"]
    for p in preps[:3]:
        out.append(
            f'<span class="prep-item"><a href="b/{p["category_key"]}/{quote(p["slug"], safe="")}/"><b>{esc(p["name"])}</b></a>'
            f'<a class="prep-gr" href="{e_url(p["slug"])}" target="_blank" rel="noopener" title="GenRank 브랜드 페이지">GenRank ↗</a>'
            f'<span class="prep-meta">#{p["rank"]} · {p["score"]:.1f}점 · 언급률 {p["pct"]}% · AI 1순위 {p["ai_first"]}/6</span></span>'
        )
    if len(preps) > 3:
        out.append(f'<a class="prep-more" href="e/{exam["slug"]}/">+{len(preps) - 3}곳 더 보기 →</a>')
    return "".join(out)


# ────────────────────────────── index.html ──────────────────────────────

def delta_span(d):
    if d is None:
        return '<span class="mv flat">신규</span>'
    if d > 0:
        return f'<span class="mv up">▲{d}</span>'
    if d < 0:
        return f'<span class="mv down">▼{-d}</span>'
    return '<span class="mv flat">—</span>'


def build_weekly_sections(weekly, edu, surfaces):
    """주간 변동 다이제스트(#weekly-diff)와 합의·불일치·인용 의존도(#consensus) HTML."""
    w = weekly or {}
    short = {x["model_id"]: x["short"] for x in surfaces}
    changes = w.get("ai_changes") or []
    alias = w.get("ai_alias") or []
    empties = w.get("ai_empty") or []
    total_resp = w.get("ai_total_resp") or 24
    cit = w.get("citation") or []
    cit_nav = [c for c in cit if c.get("pct") is not None]
    top_cit = max(cit_nav, key=lambda c: c["pct"]) if cit_nav else None
    global_cit = [c for c in cit_nav if c.get("group") == "global"]
    gmax = max((c["pct"] for c in global_cit), default=0)
    n_days = (d_parse(NEXT_REFRESH) - TODAY).days if NEXT_REFRESH else None

    # ── 통계 4장
    stats = f"""<div class="wd-stats">
  <article class="wd-stat"><span class="wd-k">60개 카테고리 Top15 순위 변동</span><b>{w.get('rank_moved', 0)}<small>/{w.get('rank_rows', 0)}</small></b><span>순위가 바뀐 행 · {w.get('cats_moved', 0)}개 카테고리에서 변동 · 1위 교체 {len(w.get('top1_changed') or [])}개</span></article>
  <article class="wd-stat"><span class="wd-k">교육 질문 4개 × AI 6곳 — 1순위 변경</span><b>{len(changes)}<small>/{total_resp}</small></b><span>1순위가 바뀐 응답 · 같은 브랜드 표기만 바뀐 응답 {len(alias)}개·이름 없음 {len(empties)}개 제외</span></article>
  <article class="wd-stat"><span class="wd-k">{esc(top_cit['short']) if top_cit else '—'} 인용 중 네이버 도메인</span><b>{top_cit['pct'] if top_cit else 0}<small>%</small></b><span>{top_cit['naver'] if top_cit else 0}/{top_cit['domains'] if top_cit else 0} 인용 · 글로벌 3개 AI는 최대 {gmax}% · 4개 질문의 실제 인용 도메인 기준</span></article>
  <article class="wd-stat"><span class="wd-k">다음 측정 주 갱신</span><b class="wd-date">{esc(NEXT_REFRESH)}</b><span>매주 일요일 00:30 KST · 오늘 기준 D-{n_days if n_days is not None else 0} · 갱신되면 이 섹션의 수치가 바뀝니다</span></article>
</div>"""

    # ── 교육 4개 카테고리 순위 변동
    edu_rows = []
    for k in EDU_KEYS:
        mv = w.get("edu_movers", {}).get(k) or []
        chips = "".join(
            f'<a class="mv-chip" href="b/{k}/{quote(m["slug"], safe="")}/"><b>{esc(m["name"])}</b> {m["prev"]}→{m["rank"]} {delta_span(m["delta"])}</a>'
            for m in mv[:6]
        ) or '<span class="sub">Top15 안에서 순위 변동 없음</span>'
        big = mv[0] if mv else None
        edu_rows.append(
            f'<tr><td><a href="c/{k}/"><b>{esc(edu[k]["name"])}</b></a></td>'
            f'<td class="num"><b>{len(mv)}</b><span class="sub">/15곳</span></td>'
            f'<td>{"<b>" + esc(big["name"]) + "</b> " + str(big["prev"]) + "→" + str(big["rank"]) + " " + delta_span(big["delta"]) if big else "—"}</td>'
            f'<td class="mv-chips">{chips}</td></tr>'
        )
    edu_mover_table = (
        '<div class="table-wrap"><table class="data-table week-movers"><thead><tr><th>교육 카테고리</th><th>Top15 중 변동</th><th>가장 큰 변동</th><th>지난주 → 이번 주 순위가 바뀐 브랜드</th></tr></thead>'
        f'<tbody>{"".join(edu_rows)}</tbody></table></div>'
    )

    # ── AI 1순위 변경 목록
    if changes:
        ch_rows = "".join(
            f'<tr><td><a href="q/{edu[c["cat"]]["duel"]["slug"]}/">{esc(c["cat_short"])}</a></td>'
            f'<td><a href="m/{MODEL_SLUG.get(c["model_id"], c["model_id"])}/"><b>{esc(c["model"])}</b></a></td>'
            f'<td>{esc(c["prev"] or "—")}</td><td><b>{esc(c["cur"] or "—")}</b> {delta_span(None).replace("신규", "변경") if False else ""}'
            f'{" <span class=\"tag-new\">이번 주 새 1순위</span>" if c.get("cur") and not c.get("prev") else ""}</td></tr>'
            for c in changes
        )
        ch_html = ('<div class="table-wrap"><table class="data-table ai-changes"><thead><tr><th>질문</th><th>AI</th><th>지난주 1순위 (' + esc(w.get("prev_week") or PREV_WEEK) + ')</th><th>이번 주 1순위 (' + esc(w.get("week") or WEEK) + ')</th></tr></thead><tbody>' + ch_rows + '</tbody></table></div>')
    else:
        ch_html = '<p class="sub">이번 주에는 지난주와 1순위가 달라진 응답이 없습니다.</p>'

    # ── 60개 카테고리 1위 교체
    t1 = w.get("top1_changed") or []
    t1_html = " · ".join(f'<b>{esc(x["cat"])}</b> {esc(x["from"])}→{esc(x["to"])}' for x in t1) or "없음"
    risers = w.get("risers") or []
    fallers = w.get("fallers") or []
    movers_mini = "".join(
        f'<li><span class="mm-cat">{esc(x["cat"])}</span><b>{esc(x["name"])}</b><span class="mm-num">{x["prev"]}→{x["rank"]} {delta_span(x["delta"])}</span></li>'
        for x in risers + fallers
    )

    digest = f"""<section class="wrap section" id="weekly-diff">
  <div class="section-head">
    <span class="kicker">주간 변동 리포트 · 측정 주 {esc(w.get('prev_week') or PREV_WEEK)} → {esc(w.get('week') or WEEK)} · GenRank API v2 두 스냅샷 직접 비교</span>
    <h2>이번 주 바뀐 것 — AI 추천은 매주 움직인다</h2>
    <p class="lede">지난주 스냅샷(<code>data/prev_week.json</code>)과 이번 주 스냅샷(<code>data/jury_data.json</code>)을 빌드가 직접 비교해 계산한 수치입니다. 순위·1순위·인용 도메인이 매주 바뀌므로, <b>일요일마다 이 화면은 새 수치로 다시 계산됩니다</b>. 아래 <a href="#calculator">계산기</a>에서 내 시험을 <b>워치리스트</b>에 저장하면 이번 주 변동을 시험별로 바로 볼 수 있습니다.</p>
  </div>
  {stats}
  <div class="wd-grid">
    <article class="panel wd-panel">
      <h3>교육 4개 카테고리 — 이번 주 순위 변동</h3>
      {edu_mover_table}
    </article>
    <article class="panel wd-panel">
      <h3>AI 1순위가 바뀐 응답 — 질문 4개 × AI 6곳</h3>
      {ch_html}
      <p class="table-note">1위가 바뀐 카테고리 {len(t1)}곳: {t1_html}</p>
    </article>
  </div>
  <details class="weekly-more">
    <summary>전체 60개 카테고리 — 이번 주 상승·하락 Top 5</summary>
    <ul class="movers-mini">{movers_mini}</ul>
    <p class="table-note"><a href="weekly/">주간 변동 리포트 전체 보기 ＞</a></p>
  </details>
</section>"""

    # ── 불일치 히트맵 (질문 4개 × AI 6곳)
    ch_map = {(c["cat"], c["model_id"]): c for c in changes}
    al_map = {(c["cat"], c["model_id"]): c for c in alias}
    hm_rows = []
    for k in EDU_KEYS:
        c = edu[k]
        off_slug = c["official_top"]["slug"]
        off_row = c["row_by_slug"][off_slug]
        cells = []
        for x in surfaces:
            mid = x["model_id"]
            r = next((rr for rr in c["duel"]["responses"] if rr["model_id"] == mid), None)
            raw = (r["first_raw"][0] if r and r.get("first_raw") else None)
            slugs = r.get("first_slugs") if r else []
            match = bool(slugs and off_slug in slugs)
            if not raw:
                cells.append('<td><span class="hm-cell hm-none" title="응답에 추천 브랜드 이름이 없음">—</span></td>')
                continue
            ch = ch_map.get((k, mid))
            al = al_map.get((k, mid))
            mark = ""
            tip = esc(raw)
            if ch:
                mark = f'<span class="hm-chg" title="지난주 1순위: {esc(ch["prev"] or "—")}">↺</span>'
                tip += f' · 지난주: {ch["prev"] or "—"}'
            elif al:
                mark = '<span class="hm-alias" title="같은 브랜드, 표기만 바뀜">≈</span>'
            cls = "hm-match" if match else "hm-diff"
            cells.append(f'<td><span class="hm-cell {cls}" title="{tip}"><span class="hm-brand">{esc(raw)}</span>{mark}</span></td>')
        hm_rows.append(
            f'<tr><th scope="row"><a href="q/{c["duel"]["slug"]}/">{esc(c["duel"]["text"])}</a>'
            f'<span class="sub">{esc(c["name"])} · 공식 1위 {esc(off_row["name"])} (AI 1순위 {off_row["ai_first"]}/6)</span></th>{"".join(cells)}</tr>'
        )
    hm_head = "".join(f'<th><a href="m/{MODEL_SLUG[x["model_id"]]}/">{esc(x["short"])}</a></th>' for x in surfaces)
    heatmap = (
        '<div class="table-wrap"><table class="data-table heatmap"><thead><tr><th>질문 (GenRank 원문 질문)</th>'
        + hm_head + '</tr></thead><tbody>' + "".join(hm_rows) + '</tbody></table></div>'
        '<p class="table-note"><span class="hm-key hm-match">초록</span> = 그 AI가 꼽은 1순위가 카테고리 공식 1위와 같음 · '
        '<span class="hm-key hm-diff">회색</span> = 다른 브랜드를 1순위로 꼽음 · '
        '<span class="hm-chg">↺</span> = 지난주와 1순위가 바뀜(커서를 올리면 지난주 값) · '
        '<span class="hm-alias">≈</span> = 같은 브랜드인데 표기만 바뀜 · <span class="hm-key hm-none">—</span> = 응답에 브랜드 이름 판정 없음. 셀 안 글자는 그 AI 응답의 <code>entities</code> 1순위 원문입니다.</p>'
    )

    # ── 합의도 표
    cons_rows = []
    for k in EDU_KEYS:
        c = edu[k]
        off = c["official_top"]
        off_row = c["row_by_slug"][off["slug"]]
        tf = c.get("top_first") or {"name": "—", "count": 0, "slug": None}
        agree = c.get("official_matches_top_first")
        cons_rows.append(
            f'<tr><td><a href="c/{k}/"><b>{esc(c["name"])}</b></a></td>'
            f'<td><b>{esc(off["name"])}</b><span class="sub">{off["score"]:.1f}점 · 가중 언급률 {off_row["weighted_pct"]}% · AI {off_row["models_mention"]}/6 언급</span></td>'
            f'<td><b>{esc(tf["name"])}</b><span class="sub">1순위 {tf["count"]}/6 · {c.get("first_distinct", 0)}개 브랜드에 분산</span></td>'
            f'<td class="num"><b>{off_row["ai_first"]}/6</b></td>'
            f'<td>{"<span class=\"agree-yes\">최다</span>" if agree else "<span class=\"agree-no\">다름</span>"}</td></tr>'
        )
    cons_table = (
        '<div class="table-wrap"><table class="data-table consensus"><thead><tr><th>교육 카테고리</th><th>GenRank 공식 1위</th><th>AI 1순위 최다 (6곳 중)</th><th>공식 1위가 받은 1순위</th><th>공식 1위 = 최다?</th></tr></thead>'
        f'<tbody>{"".join(cons_rows)}</tbody></table></div>'
    )

    # ── 인용 도메인 의존도
    bars = []
    for c in cit:
        pct_v = c.get("pct")
        width = pct_v if pct_v is not None else 0
        cls = "cit-high" if (pct_v or 0) >= 40 else ("cit-mid" if (pct_v or 0) >= 15 else "cit-low")
        bars.append(
            f'<div class="cit-row"><a class="cit-name" href="m/{c["slug"]}/">{esc(c["short"])}</a>'
            f'<div class="cit-bar"><i class="{cls}" style="width:{width}%"></i></div>'
            f'<span class="cit-num"><b>{pct_v if pct_v is not None else "—"}%</b><span class="sub">{c["naver"]}/{c["domains"]} 인용</span></span></div>'
        )
    cit_block = (
        '<div class="cit-list">' + "".join(bars) + '</div>'
        '<p class="table-note">교육 질문 4개의 6개 AI 응답이 실제로 단 인용(citations)의 도메인 목록에서 <code>naver.com</code> 하위 도메인(blog·cafe·kin 등) 비율을 센 값입니다. '
        '글로벌 AI 3곳(Claude·Gemini·GPT-6 Luna)은 인용 도메인 중 네이버 비율이 0%이고, 네이버 AI 3곳은 응답의 상당 부분을 네이버 안 글에서 가져옵니다. '
        '같은 질문에 다른 추천이 나오는 이유를 출처 쪽에서 보여 주는 지표입니다.</p>'
    )

    consensus = f"""<section class="wrap section" id="consensus">
  <div class="section-head">
    <span class="kicker">GenRank API v2 응답 직접 계산 · 측정 주 {esc(WEEK)} · 질문 4개 × AI 6곳 · 방법론 {esc(METH)}</span>
    <h2>AI 6곳은 어디서 갈리는가 — 1순위 불일치 히트맵 · 합의도 · 인용 도메인 의존도</h2>
    <p class="lede">GenRank가 같은 질문을 6개 AI에 던져 받은 실제 응답의 1순위(<code>entities</code>)와 인용(<code>citations</code>)을 그대로 세었습니다. 어떤 AI는 공식 1위를 꼽고, 어떤 AI는 다른 브랜드를 꼽으며, 어떤 AI는 지난주와 다른 답을 합니다 — 그 차이가 내가 결제할 학원을 바꾸는 지점입니다.</p>
  </div>
  <div class="hm-wrap">{heatmap}</div>
  <div class="grid-2 cons-grid">
    <article class="panel"><h3>1순위 합의도 — 공식 1위 vs AI 합의 1위</h3>{cons_table}
      <p class="table-note">가중 언급률 = 6개 AI 언급률을 GenRank 가중치(GPT-6 Luna 25% · 네이버 브리핑 23% · Claude 19% · Gemini 16% · 구글 AI 요약 9% · 네이버 AI탭 8%)로 가중 평균한 값.</p></article>
    <article class="panel"><h3>인용 도메인 의존도 — 네이버 도메인 비율</h3>{cit_block}</article>
  </div>
</section>"""
    return digest, consensus


def render_index(edu, surfaces, exams, facts, events, sched, weekly=None):
    h2 = eval_judge
    weekly = weekly or {}
    weekly_digest, consensus_block = build_weekly_sections(weekly, edu, surfaces)
    w_changes_n = len(weekly.get("ai_changes") or [])
    w_rank_moved = weekly.get("rank_moved", 0)
    w_top1_n = len(weekly.get("top1_changed") or [])
    # 기준 h=2 / h=4 판별표
    def table_rows(hours):
        rows = []
        for e in exams:
            idx = next_round_index(e, TODAY)
            rnd = e["rounds"][idx] if idx is not None else None
            j = eval_judge(e, rnd, TODAY, hours)
            rows.append((e, idx, rnd, j))
        return rows

    rows2 = table_rows(2)
    rows4 = table_rows(4)
    cnt2 = Counter(r[3]["badge"] for r in rows2)
    cnt4 = Counter(r[3]["badge"] for r in rows4)

    def row_html(e, rnd, j2, j4):
        slug = e["slug"]
        cat_key = (e.get("genrank") or {}).get("category_key", "")
        q_slug = (e.get("genrank") or {}).get("question_slug", "")
        exam_meta = f'{esc(GROUP_LABEL[e["group_key"]])} · <a href="c/{cat_key}/">순위표</a> · <a href="{q_url(q_slug)}" target="_blank" rel="noopener">GenRank 질문 ↗</a>'
        if rnd is None:
            return f"""<tr data-exam="{slug}" data-group="{e['group_key']}">
<td class="t-exam"><a class="exam-link" href="e/{slug}/"><b>{esc(e['short'])}</b></a><span class="grp">{exam_meta}</span></td>
<td class="t-round"><span class="sub">공고 전</span></td>
<td class="t-deadline"><span class="sub">2026년 기준: 4/1~4/19</span><span class="sub">2회 9/1~9/20</span></td>
<td class="t-examdate"><span class="sub">2026년 기준: 7/5 · 12/6</span></td>
<td class="t-budget"><span class="sub">공고 후 계산</span></td>
<td class="t-judge">{badge('pre')}<span class="sub">공고 전</span></td>
<td class="t-judge4">{badge('pre')}</td>
<td class="t-prep">{prep_links(e)}</td>
<td class="t-ics"><span class="sub">공고 후</span></td>
</tr>"""
        ex = d_parse(rnd["exam_date"])
        days = (ex - TODAY).days
        reg_days = (d_parse(rnd["reg_end"]) - TODAY).days
        ratio_w = min(100, round(j2["ratio"] * 100)) if j2["ratio"] else 0
        alt = ""
        if rnd.get("alt_reg_end"):
            alt = f'<span class="sub">추가 {fmt_md(rnd["alt_reg_end"])} (D-{(d_parse(rnd["alt_reg_end"]) - TODAY).days})</span>'
        exam_span = ""
        if rnd.get("exam_end") and rnd["exam_end"] != rnd["exam_date"]:
            exam_span = f'<span class="sub">~ {fmt_md(rnd["exam_end"])}</span>'
        ics = f'<a class="ics-link" href="ics/{slug}.ics" download>일정 .ics</a>' if e.get("rounds") else '<span class="sub">공고 후</span>'
        rtxt = "정기 " if rnd.get("alt_reg_end") else ""
        return f"""<tr data-exam="{slug}" data-group="{e['group_key']}">
<td class="t-exam"><a class="exam-link" href="e/{slug}/"><b>{esc(e['short'])}</b></a><span class="grp">{exam_meta}</span></td>
<td class="t-round"><b>{esc(rnd['label'])}</b><span class="sub">{esc(e['stage_label'])}</span></td>
<td class="t-deadline"><span class="num">{rtxt}{fmt_md(rnd['reg_end'])}</span> <span class="dday dday-{'near' if reg_days < 14 else 'far'}">{dday(reg_days)}</span><span class="sub">{fmt_md(rnd['reg_start'])}~{fmt_md(rnd['reg_end'])}</span>{alt}</td>
<td class="t-examdate"><span class="num">{fmt_md(rnd['exam_date'])}</span> <span class="dday">{dday(days)}</span>{exam_span}</td>
<td class="t-budget"><span class="num"><b>{j2['avail']}h</b> / {j2['req']}h</span><span class="meter"><i style="width:{ratio_w}%"></i></span><span class="sub">{round(j2['ratio']*100)}%</span></td>
<td class="t-judge">{badge(j2['badge'])}<span class="sub">{esc(j2['reason'])}</span></td>
<td class="t-judge4">{badge(j4['badge'])}<span class="sub">4h/일 · {j4['avail']}h</span></td>
<td class="t-prep">{prep_links(e)}</td>
<td class="t-ics">{ics}</td>
</tr>"""

    table_body = []
    for (e, idx, rnd, j2), (_, _, _, j4) in zip(rows2, rows4):
        table_body.append(row_html(e, rnd, j2, j4))
    table_html = "\n".join(table_body)

    # 다음 관문 카드
    next_deadline = next((ev for ev in events if ev["kind"] == "접수 마감" or "마감" in ev["kind"]), events[0] if events else None)
    next_exam = min(
        ((e, e["rounds"][next_round_index(e, TODAY)]) for e in exams if next_round_index(e, TODAY) is not None),
        key=lambda t: t[1]["exam_date"],
    )
    nd = next_deadline
    ne = next_exam

    # 요약 한 줄 (반복되던 KPI 카드 4개를 없애고 판별표 머리말에 한 줄로 합칩니다)
    summary_strip = (
        f'<p class="summary-strip" id="summaryStrip">'
        f'하루 2시간(직장인 기본): <b>추천 {cnt2.get("ok", 0)}</b> · 주의 {cnt2.get("warn", 0)} · 다음 회차 {cnt2.get("next", 0)} · 공고 전 {cnt2.get("pre", 0)}'
        f'<span class="ss-sep">|</span>'
        f'하루 4시간(취준생 기본): <b>추천 {cnt4.get("ok", 0)}</b> · 주의 {cnt4.get("warn", 0)} · 다음 회차 {cnt4.get("next", 0)} · 공고 전 {cnt4.get("pre", 0)}'
        f'<span class="ss-rule">확보 시간 = (시험일 − 오늘)일 × 하루 공부시간 · 권장 시간은 공식 기준이 아닌 이 도구의 가정</span></p>'
    )

    # 숨은 사실 총량 헤드라인 — data(jury_data.json → edu)에서 직접 계산합니다 (하드코딩 금지)
    zero_keys = [k for k in EDU_KEYS if edu[k]["rows"][0]["ai_first"] == 0]
    zero_txt = " · ".join(
        f'{edu[k]["official_top"]["name"]}({edu[k]["name"]}) AI 1순위 {edu[k]["rows"][0]["ai_first"]}/6' for k in zero_keys
    )
    coding_key = "services-education-coding"
    coding_top = edu[coding_key]["rows"][0]
    wow_headline = (
        f'<div class="wow-headline" id="wow-headline">'
        f'<span class="wh-k">총량 헤드라인 · GenRank 교육 4개 카테고리 공식 1위 × 해당 세부 질문 AI 1순위</span>'
        f'<p class="wh-title">교육 4개 카테고리 공식 1위 중 <b>{len(zero_keys)}곳</b>이 해당 세부 질문에서 <b>AI 1순위 0/6</b></p>'
        f'<p class="wh-sub">{esc(zero_txt)} — {esc(edu[coding_key]["name"])} 1위 {esc(coding_top["name"])}만 AI 1순위 {coding_top["ai_first"]}/6. '
        f'측정 주 {WEEK} · 질문 4개 × AI 6곳 실제 응답(entities 1순위) 기준.</p></div>'
    )

    # 이벤트 리스트
    ev_html = "\n".join(
        f'<li><span class="ev-date">{fmt_md(ev["date"])}</span><span class="ev-day">{dday(ev["days"])}</span><span class="ev-kind ev-{ "end" if "마감" in ev["kind"] else "start"}">{esc(ev["kind"])}</span><a href="e/{ev["exam"]["slug"]}/">{esc(ev["exam"]["short"])} {esc(ev["round"]["label"])}</a></li>'
        for ev in events
    )

    # 숨은 사실 카드
    facts_html = []
    for f in facts:
        m = "".join(f'<div><span>{esc(k)}</span><b>{esc(v)}</b></div>' for k, v in f["metrics"])
        facts_html.append(f"""<article class="fact-card" id="fact-{f['key']}">
  <div class="fact-top"><span class="fact-eyebrow">{esc(f['eyebrow'])}</span><span class="fact-num">{esc(f['num'])}</span><span class="fact-numlabel">{esc(f['numlabel'])}</span></div>
  <h3>{esc(f['title'])}</h3>
  <p>{esc(f['body'])}</p>
  <div class="fact-metrics">{m}</div>
  <div class="fact-links"><a href="q/{f['q']}/">질문별 6개 AI 답변 비교</a><a href="c/{f['cat']}/">카테고리 순위·AI별 언급</a><a href="{q_url(f['q'])}" target="_blank" rel="noopener">GenRank 질문 원문 ↗</a><a href="{cat_url(f['cat'])}" target="_blank" rel="noopener">GenRank 카테고리 ↗</a></div>
</article>""")
    facts_block = "\n".join(facts_html)

    # AI별 추천 순위 표 (카테고리별 AI 최다 언급 브랜드)
    cat_order = EDU_KEYS
    ai_head = "".join(f'<th><a href="c/{c}/">{esc(edu[c]["name"])}</a></th>' for c in cat_order)
    ai_rows = []
    for s in surfaces:
        mid = s["model_id"]
        cells = []
        for c in cat_order:
            mt = edu[c]["model_top"][mid]
            cells.append(f'<td><a class="ai-brand" href="b/{c}/{quote(mt["slug"], safe="")}/"><b>{esc(mt["name"])}</b></a><span class="sub">GenRank #{mt["rank"]} · {mt["pct"]}% 언급</span></td>')
        ai_rows.append(f'<tr><th scope="row"><a href="m/{MODEL_SLUG[mid]}/">{esc(s["short"])}</a><span class="sub">{esc(s["provider"])} · 가중치 {round(s["weight"]*100)}%</span></th>{"".join(cells)}</tr>')
    ai_table = f'<div class="table-wrap"><table class="data-table ai-matrix"><thead><tr><th>AI (GenRank 6곳)</th>{ai_head}</tr></thead><tbody>{"".join(ai_rows)}</tbody></table></div>'

    # 시험 출처 표
    src_rows = []
    seen = set()
    for e in exams:
        if e["source_url"] in seen and e["source_name"] in seen:
            continue
        seen.add(e["source_url"]); seen.add(e["source_name"])
        src_rows.append(f'<tr><td><a href="e/{e["slug"]}/"><b>{esc(e["short"])}</b></a></td><td>{esc(e["issuer"])}</td><td><a href="{esc(e["source_url"])}" target="_blank" rel="noopener">{esc(e["source_name"])}</a></td><td class="num">{esc(e["checked_at"])}</td><td>{badge("ok" if e["date_status"].startswith("공고 확정") else "pre", e["date_status"])}</td></tr>')
    src_table = f'<div class="table-wrap"><table class="data-table source-table"><thead><tr><th>시험</th><th>시행기관</th><th>공고·출처</th><th>확인일</th><th>상태</th></tr></thead><tbody>{"".join(src_rows)}</tbody></table></div>'

    # 정적 색인
    idx_exams = "".join(f'<a href="e/{e["slug"]}/"><b>{esc(e["short"])}</b> <span>{esc(e["date_status"])}</span></a>' for e in exams)
    idx_cats = "".join(f'<a href="c/{c}/"><b>{esc(edu[c]["name"])}</b> <span>{edu[c]["brands"]}개 브랜드</span></a>' for c in EDU_KEYS)
    idx_qs = "".join(f'<a href="q/{edu[c]["duel"]["slug"]}/"><b>{esc(edu[c]["duel"]["text"])}</b></a>' for c in EDU_KEYS)
    idx_models = "".join(f'<a href="m/{MODEL_SLUG[s["model_id"]]}/"><b>{esc(s["short"])}</b> <span>{esc(s["provider"])}</span></a>' for s in surfaces)
    idx_brands = "".join(
        f'<a href="b/{c}/{quote(r["slug"], safe="")}/"><b>{esc(r["name"])}</b> <span>#{r["rank"]}</span></a>'
        for c in EDU_KEYS for r in edu[c]["rows"]
    )

    # 방법론 표
    basis_rows = "".join(
        f'<tr><td><a href="e/{e["slug"]}/">{esc(e["short"])}</a></td><td class="num"><b>{e["recommended_hours"]}시간</b></td><td>{esc(e["recommended_basis"])}</td></tr>'
        for e in exams
    )

    # 앱용 데이터 (계산기) — fetch 없이 index.html 안에 포함
    app_exams = []
    for e in exams:
        app_exams.append({
            "slug": e["slug"], "name": e["name"], "short": e["short"], "group_key": e["group_key"],
            "group": GROUP_LABEL[e["group_key"]], "issuer": e["issuer"], "date_status": e["date_status"],
            "stage_label": e["stage_label"], "recommended_hours": e["recommended_hours"],
            "recommended_basis": e["recommended_basis"], "notes": e.get("notes", []),
            "source_name": e["source_name"], "source_url": e["source_url"], "scope": e.get("scope", ""),
            "genrank": e["genrank"], "prep": e["prep_resolved"], "rounds": e.get("rounds", []),
            "ref_2026": e.get("ref_2026", []), "checked_at": e["checked_at"],
        })
    app_payload = {
        "as_of": AS_OF, "week_start": WEEK, "methodology": METH, "site": SITE,
        "week_meta_url": "data/week_meta.json", "stale_after_days": STALE_AFTER_DAYS,
        "next_refresh": NEXT_REFRESH,
        "collection_completed_utc": COLLECTION_ISO,
        "groups": GROUP_ORDER, "group_label": GROUP_LABEL,
        "models": [{"id": s["model_id"], "short": s["short"], "name": s["name"], "provider": s["provider"], "slug": MODEL_SLUG[s["model_id"]]} for s in surfaces],
        "exams": app_exams,
        "weekly": {
            "week": WEEK, "prev_week": PREV_WEEK, "has_prev": bool(weekly.get("has_prev")),
            "next_refresh": NEXT_REFRESH, "rank_moved": weekly.get("rank_moved", 0), "rank_rows": weekly.get("rank_rows", 0),
            "ai_total_resp": weekly.get("ai_total_resp", 0),
            "ai_changes": [{"cat": c["cat"], "cat_short": c["cat_short"], "model": c["model"], "prev": c["prev"], "cur": c["cur"]} for c in (weekly.get("ai_changes") or [])],
        },
        "rule": sched["meta"]["rule"],
        "disclaimer": sched["meta"]["disclaimer"],
        "basis_note": sched["meta"]["required_hours_note"],
    }
    app_json = json.dumps(app_payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    # 오늘의 발견 (외부 일정 × GenRank × 내 시간)
    info = next(e for e in exams if e["slug"] == "jeongbogisa")
    i_idx = next_round_index(info, TODAY)
    i_j = eval_judge(info, info["rounds"][i_idx], TODAY, 2)
    toeic = next(e for e in exams if e["slug"] == "toeic")
    t_idx = next_round_index(toeic, TODAY)
    t_j = eval_judge(toeic, toeic["rounds"][t_idx], TODAY, 2)
    t_next = toeic["rounds"][t_idx + 1]
    t_next_j = eval_judge(toeic, t_next, TODAY, 2)
    comp = next(e for e in exams if e["slug"] == "computer-1")
    c_idx = next_round_index(comp, TODAY)
    c_j = eval_judge(comp, comp["rounds"][c_idx], TODAY, 2)
    g9 = next(e for e in exams if e["slug"] == "gongmuwon-9")
    g_idx = next_round_index(g9, TODAY)
    g_j = eval_judge(g9, g9["rounds"][g_idx], TODAY, 2)

    cert_tf = edu["services-education-certification"].get("top_first") or {"name": "—", "count": 0}
    lang_tf = edu["software-education-languages"].get("top_first") or {"name": "—", "count": 0}
    pag_name = edu["services-education-language"]["official_top"]["name"]
    eduwill_name = edu["services-education-certification"]["official_top"]["name"]
    discovery = f"""<div class="discovery">
  <div class="disc-item">
    <span class="disc-k">TOEIC 제587회 ({fmt_md(toeic['rounds'][t_idx]['exam_date'])}) · 하루 2시간</span>
    <p>오늘부터 <b>{t_j['days']}일 × 2h = {t_j['avail']}시간</b> — 권장 {t_j['req']}시간의 <b>{round((t_j['ratio'] or 0)*100)}%</b>. GenRank 질문의 AI 1순위 앱 <b>{esc(lang_tf['name'])}</b>({lang_tf['count']}/6)와 외국어학원 1위 <b>{esc(pag_name)}</b>을 지금 결제해도 <b>{t_j['short']}시간 부족</b>합니다. 다음 회차({fmt_md(t_next['exam_date'])})도 {t_next_j['avail']}시간({round((t_next_j['ratio'] or 0)*100)}%)입니다.</p>
  </div>
  <div class="disc-item">
    <span class="disc-k">컴퓨터활용능력 1급 상시 첫 시험 ({fmt_md(comp['rounds'][c_idx]['exam_date'])}) · 하루 2시간</span>
    <p>오늘부터 <b>{c_j['days']}일 × 2h = {c_j['avail']}시간</b> — 권장 {c_j['req']}시간의 <b>{round((c_j['ratio'] or 0)*100)}%</b>. GenRank 자격증 학원 1위 <b>{esc(eduwill_name)}</b>로 이번 상시 시험을 노리면 <b>{c_j['short']}시간 부족</b>합니다. 상시검정이라 접수 후 시험일을 뒤로 잡을 수 있습니다.</p>
  </div>
  <div class="disc-item">
    <span class="disc-k">정보처리기사 1회 필기 ({fmt_md(info['rounds'][i_idx]['exam_date'])}) · 하루 2시간</span>
    <p>오늘부터 <b>{i_j['days']}일 × 2h = {i_j['avail']}시간</b> — 권장 {i_j['req']}시간의 <b>{round((i_j['ratio'] or 0)*100)}%</b>. 판별은 <b>{i_j['label']}</b>입니다. 원서접수는 {fmt_md(info['rounds'][i_idx]['reg_start'])}~{fmt_md(info['rounds'][i_idx]['reg_end'])}(D-{i_j['reg_days']})이라 접수 마감이 먼저 옵니다.</p>
  </div>
  <div class="disc-item">
    <span class="disc-k">9급 공무원 ({fmt_md(g9['rounds'][g_idx]['exam_date'])}) · 하루 2시간</span>
    <p>오늘부터 <b>{g_j['days']}일 × 2h = {g_j['avail']}시간</b> — 권장 {g_j['req']}시간의 <b>{round((g_j['ratio'] or 0)*100)}%</b>. 판별은 <b>{g_j['label']}</b>. 이번 주 GenRank 질문에서 AI {cert_tf['count']}/6곳이 1순위로 꼽은 <b>{esc(cert_tf['name'])}</b>로 결제하기 전에, 접수 마감(D-{g_j['reg_days']})과 내 주당 시간을 먼저 맞춰 보세요.</p>
  </div>
</div>"""
    html_out = head(
        TITLE,
        "2027년 자격증·어학을 준비하는 직장인·취준생이 학원·인강 결제 전날 밤, AI 추천 1위보다 내 하루 공부시간과 다음 시험 접수일 기준 실제로 붙을 수 있는 조합을 확인하는 도구. GenRank 교육 카테고리 4곳·AI 6곳 실제 응답과 2027 공식 시험 일정(확인일 2026-12-23) 결합.",
        "",
        0,
        extra_ld=[{
            "@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": "2027년 정보처리기사 1회 원서접수는 언제인가요?",
                 "acceptedAnswer": {"@type": "Answer", "text": "2027년 정보처리기사 정기 기사 1회 필기 원서접수는 2027-01-18 ~ 01-21, 필기시험은 2027-02-12 ~ 03-02입니다. 출처: Q-Net 2027년도 국가기술자격검정 시행공고(공고 제2026-195호)."}},
                {"@type": "Question", "name": "2027년 토익 첫 정기시험은 언제인가요?",
                 "acceptedAnswer": {"@type": "Answer", "text": "2027년 제587회 TOEIC은 2027-01-16(토)이며 정기접수는 2027-01-04 10:00까지, 특별추가접수는 01-13까지입니다. 출처: YBM 한국TOEIC위원회 2027년 TOEIC 정기시험 일정."}},
                {"@type": "Question", "name": "AI가 추천한 학원을 지금 결제해도 다음 회차에 붙을 수 있나요?",
                 "acceptedAnswer": {"@type": "Answer", "text": f"오늘({AS_OF}) 기준 하루 2시간이면 9개 시험 중 추천 {cnt2.get('ok', 0)}·주의 {cnt2.get('warn', 0)}·다음 회차 {cnt2.get('next', 0)}·공고 전 {cnt2.get('pre', 0)}입니다. 확보 시간 = (시험일−오늘)일×하루 공부시간으로 계산하고, 권장 학습시간은 공식 기준이 아닌 이 도구의 가정입니다."}},
            ],
        }],
    )

    body = f"""<main id="main">
<section class="hero">
  <div class="wrap hero-grid">
    <div class="hero-copy">
      <p class="kicker">GenRank 개발 트랙 출품작 0151 · 공부시간 × 접수 마감 판별 계산기 + 주간 AI 추천 변동</p>
      <h1>접수 마감 전에</h1>
      <p class="hero-sub"><b>2027년 자격증·어학</b>, <b>학원 결제 전날 밤</b> — <b>내 하루 공부시간</b>과 <b>다음 접수 마감</b>으로 실제 붙을 수 있는 회차를 계산하고, <b>이번 주 GenRank AI 6곳의 추천이 바뀐 곳</b>을 시험별로 보여 줍니다.</p>
      <div class="hero-actions">
        <a class="btn btn-primary" href="#calculator">내 하루 공부시간으로 계산</a>
        <a class="btn btn-ghost" href="#weekly-diff">이번 주 바뀐 것</a>
        <a class="btn btn-ghost" href="#judge-table">오늘 기준 판별표</a>
      </div>
      <a class="hero-week" href="#weekly-diff" id="heroWeek"><span class="hw-k">이번 주 변동 (측정 주 {WEEK} · 지난주 {PREV_WEEK} 대비)</span><b>순위 변동 {w_rank_moved}건</b> · <b>AI 1순위 변경 {w_changes_n}/24</b> · <b>1위 교체 {w_top1_n}개 카테고리</b> <span class="hw-go">자세히 →</span></a>
      <p class="refresh-badge" id="refreshBadge"><span class="rb-dot" aria-hidden="true"></span>매주 일요일 측정 주 갱신 · 마지막 수집 <b>{COLLECTED_UTC} UTC</b> · 다음 갱신 <b>{NEXT_REFRESH}</b> · 8일 경과 시 만료 경고 · <a href="#stability">갱신·만료 기준</a></p>
      <div class="data-status" id="dataStatus" role="status" aria-live="polite" hidden></div>
    </div>
    <aside class="hero-card" aria-label="오늘의 다음 관문">
      <div class="hc-head"><span>오늘의 다음 관문</span><span class="hc-date">{AS_OF}(수)</span></div>
      <div class="hc-row hc-hot">
        <span class="hc-label">가장 가까운 원서접수 마감</span>
        <span class="hc-dday">{dday(nd['days'])}</span>
        <span class="hc-what">{esc(nd['exam']['short'])} {esc(nd['round']['label'])} · {esc(nd['kind'])}</span>
        <span class="hc-when">{fmt_kr(nd['date'])}</span>
      </div>
      <div class="hc-row">
        <span class="hc-label">가장 가까운 시험일</span>
        <span class="hc-dday">{dday((d_parse(ne[1]['exam_date']) - TODAY).days)}</span>
        <span class="hc-what">{esc(ne[0]['short'])} {esc(ne[1]['label'])} · {esc(ne[1]['exam_date'])}</span>
        <span class="hc-when">오늘부터 {(d_parse(ne[1]['exam_date']) - TODAY).days}일</span>
      </div>
      <div class="hc-next">
        <b>다음 접수 일정 8개</b>
        <ul class="ev-list">{ev_html}</ul>
      </div>
    </aside>
  </div>
</section>

{weekly_digest}

<section class="wrap section" id="judge-table">
  <div class="section-head">
    <span class="kicker">오늘 기준 정적 판별표 · 기준일 {AS_OF} · 자바스크립트 없이도 이 표가 먼저 보입니다</span>
    <h2>2027 시험별 D-Day와 내 시간 — 지금 결제해도 다음 회차에 붙을 수 있나</h2>
    {summary_strip}
    <p class="lede"><b>추천</b> = 확보 시간 ≥ 권장×1.2이고 원서접수 마감까지 D-14 이상 · <b>주의</b> = 확보 시간 ≥ 권장이지만 1.2배 미만, 또는 접수 마감 D-14 미만 · <b>다음 회차</b> = 확보 시간 &lt; 권장 · <b>공고 전</b> = 시행기관 2027년 일정 미공고. 각 시험 이름을 누르면 전체 회차 일정·AI 추천 준비처·체크리스트가 있는 시험 페이지로 갑니다.</p>
  </div>
  <div class="table-wrap">
    <table class="data-table judge-table">
      <thead><tr>
        <th>시험</th><th>다음 회차</th><th>원서접수 마감</th><th>시험일</th><th>확보 2h/일 vs 권장</th><th>판별 2h/일</th><th>판별 4h/일</th><th>AI 추천 준비처 (GenRank 순위)</th><th>캘린더</th>
      </tr></thead>
      <tbody>
{table_html}
      </tbody>
    </table>
  </div>
  <p class="table-note">GenRank 순위는 '공무원 및 자격증 학원'(231개 브랜드)·'외국어학원'(278)·'언어 학습 앱'(200)·'코딩 부트캠프'(206) 카테고리의 측정 주 {WEEK} 공식 순위입니다. 각 브랜드가 그 시험 과정을 여는지는 브랜드마다 다릅니다 — 과정 개설은 학원에서 확인하세요. 준비처를 누르면 브랜드별 AI 언급률 페이지로, 이름 옆 'GenRank' 링크는 genrank.com으로 연결됩니다.</p>
</section>

<section class="wrap section" id="calculator">
  <div class="section-head">
    <span class="kicker">내 조건 계산기 · 자바스크립트로 오늘 날짜 기준 실시간 계산</span>
    <h2>하루 공부시간을 바꾸면 판별이 바뀐다</h2>
    <p class="lede">슬라이더를 움직이면 아래 표·판별·확보 시간이 즉시 다시 계산됩니다. 시험을 고르면 전체 회차 일정, 주차별 체크리스트, 결제 전 체크 질문 3개, 선택한 회차의 <code>.ics</code> 캘린더 파일을 내려받을 수 있습니다.</p>
  </div>
  <div class="calc-panel" id="calcPanel">
    <div class="calc-controls">
      <div class="calc-hours">
        <label for="hoursRange">하루 공부시간 <output id="hoursOut" for="hoursRange">2.0</output>시간</label>
        <input type="range" id="hoursRange" min="0.5" max="6" step="0.5" value="2" list="hourTicks" aria-label="하루 공부시간">
        <datalist id="hourTicks"><option value="0.5"></option><option value="1"></option><option value="1.5"></option><option value="2"></option><option value="3"></option><option value="4"></option><option value="5"></option><option value="6"></option></datalist>
        <div class="range-ticks"><span>0.5h</span><span>2h</span><span>4h</span><span>6h</span></div>
      </div>
      <div class="calc-presets" role="group" aria-label="하루 공부시간 프리셋">
        <button type="button" class="chip preset" data-hours="1">직장인 1h</button>
        <button type="button" class="chip preset" data-hours="2">직장인 2h</button>
        <button type="button" class="chip preset" data-hours="4">취준생 4h</button>
        <button type="button" class="chip preset" data-hours="6">집중 6h</button>
      </div>
      <div class="calc-filters" role="group" aria-label="시험군 필터">
        <button type="button" class="chip filter is-active" data-group="all">전체</button>
        <button type="button" class="chip filter" data-group="tech">국가기술자격</button>
        <button type="button" class="chip filter" data-group="gov">공무원·한국사</button>
        <button type="button" class="chip filter" data-group="data">데이터자격</button>
        <button type="button" class="chip filter" data-group="lang">어학</button>
        <button type="button" class="chip filter" data-group="pro">국가전문자격</button>
      </div>
      <div class="calc-search">
        <label for="examSearch">시험·준비처 검색</label>
        <input type="search" id="examSearch" placeholder="예: 정보처리, 토익, 에듀윌" autocomplete="off" spellcheck="false">
        <span class="search-hint">검색·필터 결과가 0건이면 빈 결과 안내와 <b>필터·검색 초기화</b> 버튼이 나타납니다.</span>
      </div>
      <p class="calc-summary" id="calcSummary" aria-live="polite">하루 2시간 기준 · 오늘 {AS_OF} · 9개 시험: 추천 {cnt2.get('ok', 0)} · 주의 {cnt2.get('warn', 0)} · 다음 회차 {cnt2.get('next', 0)} · 공고 전 {cnt2.get('pre', 0)}</p>
    </div>
    <div class="watch-panel" id="watchPanel" hidden aria-live="polite">
      <div class="wp-head"><b>내 워치리스트</b><span class="wp-meta" id="watchMeta"></span></div>
      <p class="wp-empty" id="watchEmpty">아직 저장한 시험이 없습니다. 아래 표의 <b>☆</b> 버튼으로 시험을 저장하면, 이번 주 GenRank AI 추천 변동과 다음 갱신일을 여기에 모아 보여 줍니다. (이 브라우저에만 저장 · <b>워치리스트 링크 복사</b>로 공유)</p>
      <div class="watch-list" id="watchList"></div>
      <div class="wp-actions">
        <button type="button" class="btn btn-ghost btn-small" id="btnWatchShare">워치리스트 링크 복사</button>
        <button type="button" class="btn btn-ghost btn-small" id="btnWatchClear">워치리스트 비우기</button>
      </div>
    </div>
    <div class="table-wrap">
      <table class="data-table calc-table" id="calcTable">
        <thead><tr><th>시험</th><th>다음 회차</th><th>원서접수 마감</th><th>시험일</th><th>확보 시간 / 권장</th><th>판별</th><th>AI 추천 준비처</th><th>상세</th></tr></thead>
        <tbody id="calcRows">
          <tr><td colspan="8" class="calc-fallback">계산기를 쓰려면 자바스크립트가 필요합니다. 위의 정적 판별표({AS_OF} · 2h/4h 기준)는 자바스크립트 없이도 그대로 읽을 수 있습니다.</td></tr>
        </tbody>
      </table>
    </div>
    <div class="detail-panel" id="examDetail" hidden aria-live="polite"></div>
  </div>
</section>

{consensus_block}

<section class="wrap section" id="hidden-facts">
  <div class="section-head">
    <span class="kicker">GenRank 주간 인덱스(API v2) · 측정 주 {WEEK} · 방법론 {METH} · 6개 AI × 4개 질문</span>
    <h2>GenRank 데이터에서 찾은 숨은 사실 4 — 공식 1위와 AI 1순위는 다르다</h2>
    <p class="lede">'AI가 추천한 학원'은 하나가 아닙니다. GenRank 종합 순위 1위와, 실제 질문에 6개 AI가 1순위로 꼽은 브랜드가 어긋나는 곳을 원문 응답에서 세었습니다. 모든 수치는 질문 4개 × AI 6곳의 실제 응답(<code>entities</code>의 1순위)과 카테고리 언급 행렬에서 직접 계산했습니다.</p>
  </div>
  {wow_headline}
  <div class="facts-grid">
{facts_block}
  </div>
</section>

<section class="wrap section" id="discovery-sec">
  <div class="section-head">
    <span class="kicker">이 서비스 아니면 알 수 없는 사실 · GenRank × 2027 공식 일정 × 내 하루 시간</span>
    <h2>오늘의 발견 — AI 1순위 추천을 결제 전에 시간으로 검산하면</h2>
  </div>
  {discovery}
</section>

<section class="wrap section" id="ai-ranking">
  <div class="section-head">
    <span class="kicker">AI별 추천 순위 — 같은 카테고리에서도 AI마다 1순위 브랜드가 다르다</span>
    <h2>AI 6곳의 카테고리별 최다 언급 브랜드 (측정 주 {WEEK})</h2>
    <p class="lede">각 칸은 그 AI의 응답(시험 시도) 중 해당 브랜드를 언급한 비율이 가장 높은 곳입니다. 브랜드 이름을 누르면 그 브랜드의 AI별 언급률 페이지로, AI 이름을 누르면 그 AI가 4개 카테고리에서 어떻게 추천했는지 볼 수 있습니다.</p>
  </div>
  {ai_table}
  <p class="table-note">GenRank 카테고리 원문: <a href="{cat_url('services-education-certification')}" target="_blank" rel="noopener">공무원 및 자격증 학원 ↗</a> · <a href="{cat_url('services-education-language')}" target="_blank" rel="noopener">외국어학원 ↗</a> · <a href="{cat_url('software-education-languages')}" target="_blank" rel="noopener">언어 학습 앱 ↗</a> · <a href="{cat_url('software-education-coding')}" target="_blank" rel="noopener">코딩 부트캠프 ↗</a> · 질문 원문: <a href="{q_url('education-certification-best-general')}" target="_blank" rel="noopener">9급 공무원 학원 ↗</a> · <a href="{q_url('education-language-best-general')}" target="_blank" rel="noopener">스페인어·프랑스어 학원 ↗</a> · <a href="{q_url('education-languages-best-general')}" target="_blank" rel="noopener">토익 공부 앱 ↗</a> · <a href="{q_url('education-coding-best-general')}" target="_blank" rel="noopener">코딩 부트캠프 ↗</a></p>
</section>

<section class="wrap section" id="calendar-2027">
  <div class="section-head">
    <span class="kicker">보조 자료 · 원서접수 기간과 시험일을 한 장에</span>
    <h2>2027 연간 일정표 펼쳐 보기</h2>
    <p class="lede">판별 계산에 쓰는 2027 공식 일정(시험 9종·원서접수 45회차)을 1~12월 타임라인으로 확인하려면 펼치세요. 막대는 원서접수 기간, 점은 시험일, 회색 점은 합격 발표, 파란 점은 실기·면접입니다.</p>
  </div>
  <details class="timeline-details">
    <summary>2027년 1~12월 원서접수 기간·시험일 타임라인 펼치기</summary>
    {tl_chart(exams, TODAY)}
  </details>
</section>

<section class="wrap section" id="method">
  <div class="section-head">
    <span class="kicker">데이터와 기준을 숨기지 않습니다</span>
    <h2>계산 방법·권장 학습시간 기준·출처</h2>
  </div>
  <div class="grid-2">
    <article class="panel">
      <h3>판별 규칙 (그대로 계산)</h3>
      <ul class="rule-list">
        <li><b>확보 시간</b> = (시험일 − 오늘)일 × 하루 공부시간. 오늘부터 시험 전날까지 매일 그 시간만큼 공부한다고 가정합니다.</li>
        <li><b>추천</b> — 확보 시간 ≥ 권장 시간 × 1.2이고, 원서접수 마감까지 D-14 이상.</li>
        <li><b>주의</b> — 확보 시간 ≥ 권장 시간이지만 1.2배 미만이거나, 정기접수 마감이 D-14 미만.</li>
        <li><b>다음 회차</b> — 확보 시간 &lt; 권장 시간. 지금 결제해도 이번 회차에는 시간이 모자랍니다.</li>
        <li><b>공고 전</b> — 시행기관이 2027년 일정을 아직 공고하지 않은 시험(JLPT).</li>
        <li>일정이 지난 회차는 자동으로 건너뛰고 다음 회차로 계산합니다. 토익은 정기접수 마감을 기준으로 하고 특별추가접수 마감을 함께 표시합니다.</li>
      </ul>
      <h3>권장 학습시간 — 공식 기준이 아닌 이 도구의 가정</h3>
      <div class="table-wrap"><table class="data-table basis-table"><thead><tr><th>시험</th><th>권장 시간</th><th>계산 근거(가정)</th></tr></thead><tbody>{basis_rows}</tbody></table></div>
      <p class="table-note">권장 학습시간은 시험 구성(과목·영역·단계)에서 이 도구가 정한 <b>가정값</b>이며 시행기관의 공식 기준이 아닙니다. 판별의 목적은 “공식 합격 예측”이 아니라 “결제 전날 밤에 내 시간과 접수 마감을 먼저 확인”하는 것입니다.</p>
    </article>
    <article class="panel">
      <h3>GenRank 데이터</h3>
      <ul class="rule-list">
        <li>출처: <a href="{GR}" target="_blank" rel="noopener">GenRank.com</a> 주간 인덱스 API v2 · <b>측정 주 {WEEK}</b> · 방법론 {METH} (수집 완료 {COLLECTED_UTC} UTC).</li>
        <li>교육 카테고리 4곳: 공무원 및 자격증 학원(231개 브랜드) · 외국어학원(278) · 언어 학습 앱(200) · 코딩 부트캠프(206).</li>
        <li>질문 4개의 실제 AI 응답 24개(질문 1개 × AI 6곳). 발췌는 원문에서 마크다운만 정리했고 지어낸 문장은 없습니다. 추천 브랜드·순위·인용 수·공식 1위는 API 값 그대로입니다.</li>
        <li>AI 6곳: GPT-6 Luna · 네이버 AI 브리핑 · Claude Haiku 5.5 · Gemini 3.5 Flash-Lite · 구글 AI 요약 · 네이버 AI탭.</li>
        <li>수집 API 경로: <code>GET /api/v2/categories/{{key}}/rankings</code> · <code>/matrix</code> · <code>/questions</code> · <code>GET /api/v2/questions/{{slug}}/results</code> (인증: <code>Authorization: Bearer $GENRANK_API_KEY</code>, 환경변수에서만 읽음).</li>
        <li>주간 자동 갱신: 매주 일요일 00:30 KST(토 15:30 UTC)에 <code>fetch_genrank.py save-prev</code>(직전 주 축약본) → 수집 → <code>build</code> → <code>scripts/build.py</code> → <code>main</code>·<code>gh-pages</code> 푸시를 실행합니다. 실행 경로는 ① 주간 예약 실행(<code>scripts/weekly-refresh.sh</code>) ② GitHub Actions <code>.github/workflows/weekly-refresh.yml</code>(정의: <code>scripts/weekly-refresh.workflow.yml</code> — GitHub Secret <code>GENRANK_API_KEY</code> 참조, 코드·화면·문서에는 키 미기재).</li>
        <li>주간 변동: 직전 측정 주 축약본 <code>data/prev_week.json</code>과 이번 주 <code>data/jury_data.json</code>을 비교해 순위 변동·AI 1순위 변경·인용 도메인 비율을 <code>scripts/build.py</code>가 직접 계산합니다(수동 입력 없음).</li>
      </ul>
      <h3>2027 시험 일정 출처 (확인일 2026-12-23)</h3>
      {src_table}
    </article>
  </div>
  <article class="panel stability-panel" id="stability">
    <h3>상태 처리·안정성 — 느린 응답 · API 오류 · 빈 결과 · 스냅샷 만료 안내</h3>
    <p class="lede">브라우저는 페이지를 열 때 공개 스냅샷 메타 <code>data/week_meta.json</code>을 5초 타임아웃으로 확인합니다. GenRank API 호출은 빌드·주간 갱신 스크립트에서만 서버 쪽(환경변수 <code>GENRANK_API_KEY</code>)으로 일어나고 브라우저에는 키가 전달되지 않습니다. 네 상태 모두 실제 화면 캡처가 README 상단에 있습니다.</p>
    <div class="stability-grid">
      <div><b>느린 응답 — 5초 타임아웃</b><span><code>fetchWithTimeout("data/week_meta.json", 5000)</code>이 5초 안에 응답을 받지 못하면 “응답이 느립니다” 안내와 <b>재시도</b> 버튼을 보여 주고, 내장 스냅샷(측정 주 {WEEK})으로 계속 계산합니다.</span></div>
      <div><b>API 오류</b><span>HTTP 4xx·5xx 또는 네트워크 오류면 상태 코드와 함께 “스냅샷을 불러오지 못했습니다 — 내장 스냅샷으로 계속 계산” 안내와 <b>재시도</b> 버튼을 띄웁니다. 마지막 성공 스냅샷은 index.html 안에 들어 있어 화면이 비지 않습니다.</span></div>
      <div><b>빈 결과</b><span>계산기의 검색·시험군 필터 결과가 0건이면 “조건에 맞는 시험이 없습니다” 안내와 <b>필터·검색 초기화</b> 버튼을 보여 줍니다.</span></div>
      <div><b>스냅샷 만료 — 8일 경과</b><span>측정 주 시작일({WEEK})부터 <b>8일</b>이 지나면 상단에 “오래된 스냅샷” 경고 배너가 뜨고 마지막 수집({COLLECTED_UTC} UTC)·다음 갱신일({NEXT_REFRESH})을 안내합니다. 갱신은 <b>매주 일요일 00:30 KST 주간 예약 실행</b>과 GitHub Actions <code>.github/workflows/weekly-refresh.yml</code>이 같은 순서로 수집→빌드→검증합니다. 워크플로우 정의는 <code>scripts/weekly-refresh.workflow.yml</code>(GitHub Secret <code>GENRANK_API_KEY</code> 참조)에 있으며, 로컬에서는 <code>scripts/weekly-refresh.sh</code>를 실행합니다.</span></div>
    </div>
  </article>
</section>

<section class="wrap section" id="index">
  <div class="section-head">
    <span class="kicker">정적 페이지 색인 — JavaScript 없이 열리는 페이지와 GenRank 원문 링크</span>
    <h2>시험·카테고리·질문·AI·브랜드별 페이지</h2>
  </div>
  <div class="index-grid">
    <div class="index-block"><h3>주간 변동 리포트 <span>매주 일요일 갱신</span></h3><div class="index-links"><a href="weekly/"><b>이번 주 변동표 ({PREV_WEEK} → {WEEK})</b> <span>60개 카테고리 순위 변동 · AI 1순위 변경</span></a></div></div>
    <div class="index-block"><h3>시험별 페이지 <span>9곳</span></h3><div class="index-links">{idx_exams}</div></div>
    <div class="index-block"><h3>GenRank 교육 카테고리 <span>4곳</span></h3><div class="index-links">{idx_cats}</div></div>
    <div class="index-block"><h3>GenRank 질문·6개 AI 응답 <span>4곳</span></h3><div class="index-links">{idx_qs}</div></div>
    <div class="index-block"><h3>AI별 프로필 <span>6곳</span></h3><div class="index-links">{idx_models}</div></div>
  </div>
  <details class="brand-index">
    <summary>교육 카테고리 Top 15 브랜드 60곳 보기</summary>
    <div class="index-links">{idx_brands}</div>
  </details>
</section>
</main>
"""

    script_data = f'<script type="application/json" id="site-data">{app_json}</script>\n'
    tail = f"""{script_data}<script src="assets/app.js" defer></script>
{footer(0)}
</body>
</html>
"""
    return html_out + topbar(0) + body + tail



# ────────────────────────────── 주간 변동 리포트 weekly/ ──────────────────────────────
def render_weekly_page(weekly, edu, surfaces, exams):
    w = weekly or {}
    short = {x["model_id"]: x["short"] for x in surfaces}
    changes = w.get("ai_changes") or []
    alias = w.get("ai_alias") or []
    empties = w.get("ai_empty") or []
    prev_w = w.get("prev_data_week") or PREV_WEEK
    h1 = f"GenRank 주간 변동 리포트 — 측정 주 {WEEK} vs 지난주 {prev_w}"
    desc = (f"GenRank.com API v2 주간 인덱스 두 스냅샷({prev_w} → {WEEK})을 직접 비교: 60개 카테고리 Top15 순위 변동 {w.get('rank_moved', 0)}건, "
            f"1위 교체 {len(w.get('top1_changed') or [])}개 카테고리, 교육 질문 4개 × AI 6곳 중 1순위 변경 {len(changes)}개 응답, 인용 도메인 의존도. 출처 GenRank.com.")

    # 교육 4개 카테고리 전체 순위 변동
    edu_blocks = []
    for k in EDU_KEYS:
        c = edu[k]
        mv = w.get("edu_movers", {}).get(k) or []
        rows = []
        for r in c["rows"]:
            d = r.get("prev_diff", 0) or 0
            md = r.get("mention_delta")
            md_txt = "—" if md is None else (f'<span class="mv up">+{md}%p</span>' if md > 0 else (f'<span class="mv down">{md}%p</span>' if md < 0 else '<span class="mv flat">0%p</span>'))
            fg = r.get("first_gained") or []
            fl = r.get("first_lost") or []
            chg = ""
            if fg:
                chg += f'<span class="tag-new">1순위 획득: {esc(", ".join(fg))}</span> '
            if fl:
                chg += f'<span class="tag-old">1순위 상실: {esc(", ".join(fl))}</span>'
            rows.append(
                f'<tr><td class="num"><b>#{r["rank"]}</b><span class="sub">전주 {r.get("previous_rank") or "—"}</span></td>'
                f'<td><a href="../../b/{k}/{quote(r["slug"], safe="")}/"><b>{esc(r["name"])}</b></a> {chg}</td>'
                f'<td class="num">{delta_span(d if r.get("previous_rank") is not None else None)}</td>'
                f'<td class="num">{r["pct"]}%<span class="sub">이번 주 언급률</span></td>'
                f'<td class="num">{md_txt}</td>'
                f'<td class="num">{r["ai_first"]}/6</td></tr>'
            )
        edu_blocks.append(
            f'<article class="panel"><h2><a href="../../c/{k}/">{esc(c["name"])}</a> — 이번 주 변동 {len(mv)}/15곳</h2>'
            f'<div class="table-wrap"><table class="data-table"><thead><tr><th>순위</th><th>브랜드</th><th>전주 대비</th><th>언급률</th><th>언급률 변동</th><th>AI 1순위</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<p class="table-note"><a href="../../c/{k}/">카테고리 순위·AI별 언급률 ＞</a> · <a href="{cat_url(k)}" target="_blank" rel="noopener">GenRank 카테고리 원문 ↗</a></p></article>'
        )

    # AI 1순위 변경
    if changes:
        ch_rows = "".join(
            f'<tr><td><a href="../../q/{edu[c["cat"]]["duel"]["slug"]}/">{esc(c["cat_short"])}</a></td>'
            f'<td><a href="../../m/{MODEL_SLUG.get(c["model_id"], c["model_id"])}/">{esc(c["model"])}</a></td>'
            f'<td>{esc(c["prev"] or "—")}</td><td><b>{esc(c["cur"] or "—")}</b></td></tr>' for c in changes
        )
        ch_tbl = f'<div class="table-wrap"><table class="data-table"><thead><tr><th>질문 카테고리</th><th>AI</th><th>지난주 ({prev_w}) 1순위</th><th>이번 주 ({WEEK}) 1순위</th></tr></thead><tbody>{ch_rows}</tbody></table></div>'
    else:
        ch_tbl = '<p class="sub">이번 주에는 1순위가 달라진 응답이 없습니다.</p>'
    alias_txt = ", ".join(f'{x["cat_short"]}·{x["model"]} “{x["prev"]}”→“{x["cur"]}”' for x in alias) or "없음"
    empty_txt = ", ".join(f'{x["cat_short"]}·{x["model"]}' for x in empties) or "없음"

    # 60개 카테고리 상승·하락
    def mover_rows(items):
        return "".join(
            f'<tr><td>{esc(x["cat"])}</td><td><b>{esc(x["name"])}</b></td><td class="num">{x["prev"]}→{x["rank"]}</td><td class="num">{delta_span(x["delta"])}</td></tr>'
            for x in items
        )
    t1_rows = "".join(f'<tr><td>{esc(x["cat"])}</td><td>{esc(x["from"])}</td><td><b>{esc(x["to"])}</b></td></tr>' for x in (w.get("top1_changed") or [])) or '<tr><td colspan="3">없음</td></tr>'
    new_txt = ", ".join(f'{x["cat"]} · {x["name"]} (#{x["rank"]})' for x in (w.get("new_entrants") or [])) or "없음"

    cit_rows = "".join(
        f'<tr><td><a href="../../m/{c["slug"]}/">{esc(c["short"])}</a></td><td class="num">{c["naver"]}/{c["domains"]}</td><td class="num"><b>{c["pct"] if c["pct"] is not None else "—"}%</b></td></tr>'
        for c in (w.get("citation") or [])
    )

    page_html = head(h1, desc, "weekly/", 1)
    body = topbar(1) + f"""<main id="main" class="wrap subpage">
<nav class="crumbs" aria-label="위치"><a href="../../">접수 마감 전에</a> <span>›</span> <span>주간 변동 리포트</span></nav>
<p class="kicker">GenRank.com 주간 인덱스 · 방법론 {esc(METH)} · 직전 측정 주 {esc(prev_w)} → 이번 측정 주 {esc(WEEK)} · 출처 GenRank.com</p>
<h1>{esc(h1)}</h1>
<p class="lede">지난주 스냅샷과 이번 주 스냅샷을 비교해 계산한 주간 변동입니다. 60개 카테고리 Top15 <b>{w.get('rank_rows', 0)}개 행 중 {w.get('rank_moved', 0)}개</b>의 순위가 바뀌었고, {w.get('cats_moved', 0)}개 카테고리에서 변동이 있었습니다. 질문 4개 × AI 6곳 = {w.get('ai_total_resp', 0)}개 응답 중 <b>{len(changes)}개</b>의 1순위가 바뀌었습니다. 매주 일요일 00:30 KST에 다시 계산됩니다(다음 갱신 {esc(NEXT_REFRESH)}). <a href="../../#weekly-diff">홈의 이번 주 바뀐 것 ＞</a> · <a href="{GR}" target="_blank" rel="noopener">GenRank.com ↗</a></p>

<section class="panel">
  <h2>교육 4개 카테고리 — 이번 주 순위·AI 언급률 변동</h2>
  {''.join(edu_blocks)}
</section>

<section class="panel">
  <h2>AI 1순위가 바뀐 응답 ({len(changes)}/{w.get('ai_total_resp', 0)})</h2>
  {ch_tbl}
  <p class="table-note">같은 브랜드인데 표기만 바뀐 응답(변경 아님): {esc(alias_txt)} · 응답에 브랜드 이름 판정이 없던 곳: {esc(empty_txt)}</p>
</section>

<section class="panel">
  <h2>60개 카테고리 — 이번 주 상승·하락 Top 5</h2>
  <div class="grid-2">
    <div><h3>▲ 상승</h3><div class="table-wrap"><table class="data-table"><thead><tr><th>카테고리</th><th>브랜드</th><th>순위</th><th>변동</th></tr></thead><tbody>{mover_rows(w.get('risers') or [])}</tbody></table></div></div>
    <div><h3>▼ 하락</h3><div class="table-wrap"><table class="data-table"><thead><tr><th>카테고리</th><th>브랜드</th><th>순위</th><th>변동</th></tr></thead><tbody>{mover_rows(w.get('fallers') or [])}</tbody></table></div></div>
  </div>
  <h3>1위가 바뀐 카테고리 {len(w.get('top1_changed') or [])}곳</h3>
  <div class="table-wrap"><table class="data-table"><thead><tr><th>카테고리</th><th>지난주 1위</th><th>이번 주 1위</th></tr></thead><tbody>{t1_rows}</tbody></table></div>
  <p class="table-note">Top15에 새로 들어온 브랜드: {esc(new_txt)}</p>
</section>

<section class="panel">
  <h2>인용 도메인 의존도 — 교육 질문 4개에서 네이버 도메인 비율</h2>
  <div class="table-wrap"><table class="data-table"><thead><tr><th>AI</th><th>네이버 도메인 인용 / 전체 인용</th><th>비율</th></tr></thead><tbody>{cit_rows}</tbody></table></div>
  <p class="table-note">6개 AI 응답의 <code>citations</code> 도메인 목록에서 <code>naver.com</code> 하위 도메인 비율을 센 값입니다. 글로벌 AI 3곳(Claude·Gemini·GPT-6 Luna)은 0%, 네이버 AI 3곳은 더 높습니다.</p>
</section>
</main>
{footer(1)}
</body>
</html>"""
    return page_html + body


def week_delta_line(p):
    """준비처 카드용 주간 변동 한 줄 — 순위·언급률·AI 1순위 획득/상실."""
    bits = []
    if p.get("prev_rank") is not None and p.get("prev_rank") != p.get("rank"):
        bits.append(f"순위 {p['prev_rank']}→{p['rank']} ({'▲' + str(p['rank_delta']) if p['rank_delta'] > 0 else '▼' + str(-p['rank_delta'])})")
    md = p.get("mention_delta")
    if md is not None and md != 0:
        bits.append(f"언급률 {md:+d}%p")
    if p.get("first_gained"):
        bits.append(f"AI 1순위 획득: {', '.join(p['first_gained'])}")
    if p.get("first_lost"):
        bits.append(f"AI 1순위 상실: {', '.join(p['first_lost'])}")
    if not bits:
        return "이번 주 변동 없음 — 지난주와 같은 순위·언급률·1순위입니다."
    return "이번 주 변동: " + " · ".join(bits)


# ────────────────────────────── 시험 페이지 e/ ──────────────────────────────
def render_exam_page(e, edu, surfaces, exams):
    idx = next_round_index(e, TODAY)
    r = e["rounds"][idx] if idx is not None and e["rounds"] else None
    j2 = eval_judge(e, r, TODAY, 2)
    j4 = eval_judge(e, r, TODAY, 4)
    h1 = f"{e['name']} 2027년 시험일정 — 접수 마감과 내 하루 공부시간으로 다시 짠 D-Day"
    desc = f"{e['name']} 2027년 원서접수·시험일({e['source_name']})과 GenRank AI 추천 준비처를 오늘({AS_OF}) 기준 하루 2시간·4시간으로 판별. " + (f"다음 회차 {r['label']} 접수 마감 {r['reg_end']}({dday(j2['reg_days'])}) · 시험일 {r['exam_date']}({dday(j2['days'])})." if r else "2027년 일정은 아직 공고 전입니다.")

    # 헤더 판별 카드
    if r:
        judge_card = f"""<div class="judge-cards">
  <div class="jc jc-main"><span class="jc-k">다음 회차</span><b>{esc(r['label'])}</b><span class="jc-sub">{esc(e['stage_label'])}</span></div>
  <div class="jc"><span class="jc-k">원서접수 마감</span><b class="num">{fmt_md(r['reg_end'])}</b><span class="dday dday-{'near' if j2['reg_days'] < 14 else 'far'}">{dday(j2['reg_days'])}</span><span class="jc-sub">{fmt_md(r['reg_start'])}~{fmt_md(r['reg_end'])} {esc(r.get('reg_time', ''))}</span></div>
  <div class="jc"><span class="jc-k">시험일</span><b class="num">{fmt_md(r['exam_date'])}</b><span class="dday">{dday(j2['days'])}</span><span class="jc-sub">{esc(e['stage_label'])}</span></div>
  <div class="jc jc-judge"><span class="jc-k">하루 2시간 판별</span>{badge(j2['badge'])}<span class="jc-sub">확보 {j2['avail']}h / 권장 {j2['req']}h ({round(j2['ratio']*100)}%) — {esc(j2['reason'])}</span></div>
  <div class="jc jc-judge"><span class="jc-k">하루 4시간 판별</span>{badge(j4['badge'])}<span class="jc-sub">확보 {j4['avail']}h / 권장 {j4['req']}h ({round(j4['ratio']*100)}%) — {esc(j4['reason'])}</span></div>
</div>"""
    else:
        judge_card = f"""<div class="judge-cards">
  <div class="jc jc-main"><span class="jc-k">2027년 일정</span><b>공고 전</b><span class="jc-sub">{esc(e['issuer'])}</span></div>
  <div class="jc jc-judge"><span class="jc-k">판별</span>{badge('pre')}<span class="jc-sub">시행기관이 2027년 일정을 발표하지 않아 계산을 보류합니다. 공고가 나오면 갱신합니다.</span></div>
</div>"""

    # 회차 표
    round_rows = []
    for i, rr in enumerate(e.get("rounds") or []):
        s2 = rr.get("second")
        s2_html = "—"
        if s2:
            reg_part = f"접수 {fmt_md(s2['reg_start'])}~{fmt_md(s2['reg_end'])} · " if s2.get("reg_start") else ""
            exam_part = f"{fmt_md(s2['exam_date'])}" + (f"~{fmt_md(s2['exam_end'])}" if s2.get("exam_end") else "")
            s2_html = f"{esc(s2['label'])} {reg_part}시험 {exam_part}" + (f" · 발표 {fmt_md(s2['result_date'])}" if s2.get("result_date") else "")
        alt = ""
        if rr.get("alt_reg_end"):
            alt = f"<span class='sub'>{esc(rr.get('alt_label') or '추가접수')} {fmt_md(rr['alt_reg_start'])}~{fmt_md(rr['alt_reg_end'])}</span>"
        ex_end = f"~ {fmt_md(rr['exam_end'])}" if rr.get("exam_end") and rr["exam_end"] != rr["exam_date"] else ""
        is_next = (i == idx)
        round_rows.append(f"""<tr class="{'is-next' if is_next else ''}">
<td><b>{esc(rr['label'])}</b>{' <span class="tag-next">다음 회차</span>' if is_next else ''}{'<span class="sub">상시검정</span>' if rr.get('std') else ''}</td>
<td class="num">{fmt_md(rr['reg_start'])} ~ {fmt_md(rr['reg_end'])}<span class="sub">{esc(rr.get('reg_time', ''))}</span>{alt}</td>
<td class="num">{fmt_md(rr['exam_date'])} {ex_end}<span class="sub">{esc(rr.get('note') or rr.get('exam_time', ''))}</span></td>
<td class="num">{fmt_md(rr['result_date']) if rr.get('result_date') else '—'}</td>
<td>{s2_html}</td>
</tr>""")
    if e.get("ref_2026"):
        round_rows.append(f"""<tr class="is-ref"><td><b>2026년 (참고)</b><span class="sub">2027년 공고 전</span></td><td colspan="4">""" + " · ".join(f"{esc(x['label'])} 접수 {fmt_md(x['reg_start'])}~{fmt_md(x['reg_end'])} → 시험 {fmt_md(x['exam_date'])}" for x in e["ref_2026"]) + "</td></tr>")
    rounds_table = f'<div class="table-wrap"><table class="data-table"><thead><tr><th>회차</th><th>원서접수</th><th>시험일</th><th>발표</th><th>다음 단계(실기·면접)</th></tr></thead><tbody>{"".join(round_rows)}</tbody></table></div>'

    # 준비처
    prep_cards = []
    for p in e["prep_resolved"]:
        prep_cards.append(f"""<article class="prep-card">
  <div class="prep-head"><a href="../../b/{p['category_key']}/{quote(p['slug'], safe='')}/"><b>{esc(p['name'])}</b></a><span class="prep-rank">GenRank #{p['rank']} · {p['score']:.1f}점</span></div>
  <div class="prep-stats"><span>언급률 <b>{p['pct']}%</b></span><span>AI 1순위 <b>{p['ai_first']}/6</b></span><span>AI 상위 3위 <b>{p['ai_top3']}/6</b></span><span>전주 대비 순위 <b>{'▲' + str(p['rank_delta']) if p['rank_delta'] > 0 else ('▼' + str(-p['rank_delta']) if p['rank_delta'] < 0 else '—')}</b></span></div>
  <p class="prep-week">{week_delta_line(p)}</p>
  <p class="prep-note">{esc(p['verified'])}</p>
  <div class="prep-links"><a href="{e_url(p['slug'])}" target="_blank" rel="noopener">GenRank 브랜드 페이지 ↗</a><a href="{cat_url(p['category_key'])}" target="_blank" rel="noopener">GenRank 카테고리 ↗</a></div>
</article>""")
    if not prep_cards:
        prep_cards.append('<p class="sub">연결된 준비처가 없습니다.</p>')

    notes = "".join(f"<li>{esc(n)}</li>" for n in e.get("notes", []))
    ics_links = f'<a class="btn btn-primary" href="../../ics/{e["slug"]}.ics" download>2027 전 회차 .ics 내려받기</a>' if e.get("rounds") else '<span class="sub">2027년 일정 공고 후 .ics를 제공합니다.</span>'
    cat = edu[e["genrank"]["category_key"]]
    qs = e["genrank"]["question_slug"]
    related = [x for x in exams if x["slug"] != e["slug"]]
    related_html = "".join(f'<a href="../{x["slug"]}/"><b>{esc(x["short"])}</b> <span>{esc(GROUP_LABEL[x["group_key"]])}</span></a>' for x in related)

    page = head(h1, desc, f"e/{e['slug']}/", 2, extra_ld=[{
        "@context": "https://schema.org", "@type": "Event",
        "name": f"{e['name']} 2027" + (f" {r['label']}" if r else ""),
        "startDate": r["exam_date"] if r else "2027",
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "eventStatus": "https://schema.org/EventScheduled",
        "location": {"@type": "Place", "name": "대한민국", "address": "대한민국"},
        "organizer": {"@type": "Organization", "name": e["issuer"], "url": e["issuer_url"]},
        "description": desc,
    }])
    body = topbar(2) + f"""<main id="main" class="wrap subpage">
<nav class="crumbs" aria-label="위치"><a href="../../">접수 마감 전에</a> <span>›</span> <a href="../../#judge-table">판별표</a> <span>›</span> <span>{esc(e['short'])}</span></nav>
<p class="kicker">{esc(GROUP_LABEL[e['group_key']])} · {esc(e['issuer'])} · {esc(e['date_status'])}</p>
<h1>{esc(h1)}</h1>
<p class="lede">{esc(desc)}</p>
{judge_card}

<section class="panel">
  <h2>2027년 회차별 원서접수·시험일</h2>
  {rounds_table}
  <p class="table-note">출처: <a href="{esc(e['source_url'])}" target="_blank" rel="noopener">{esc(e['source_name'])}</a> · 확인일 {esc(e['checked_at'])} · 일정은 변경될 수 있으니 접수 전 시행기관 공고를 다시 확인하세요.</p>
  <ul class="notes">{notes}</ul>
  <div class="cta-row">{ics_links}<a class="btn btn-ghost" href="../../#calculator">계산기에서 내 시간으로 다시 계산</a></div>
</section>

<section class="panel">
  <h2>GenRank AI 추천 준비처 — {esc(cat['name'])}</h2>
  <p class="lede">GenRank 주간 인덱스(측정 주 {WEEK})의 <b>{esc(cat['name'])}</b> 카테고리 공식 순위와, 질문 “{esc(cat['duel']['text'])}”의 6개 AI 실제 응답에서 1순위·상위 3위로 꼽힌 횟수입니다. <a href="../../c/{cat['key']}/">카테고리 상세 ＞</a> · <a href="../../q/{qs}/">질문의 6개 AI 답변 ＞</a> · <a href="{q_url(qs)}" target="_blank" rel="noopener">GenRank 질문 원문 ↗</a> · <a href="{cat_url(cat['key'])}" target="_blank" rel="noopener">GenRank 카테고리 ↗</a></p>
  <div class="prep-grid">{''.join(prep_cards)}</div>
</section>

<section class="panel">
  <h2>권장 학습시간 기준과 판별</h2>
  <p><b>권장 {e['recommended_hours']}시간</b> — {esc(e['recommended_basis'])}. 확보 시간 = (시험일 − 오늘)일 × 하루 공부시간, 오늘은 {AS_OF}입니다. 판별 규칙: 확보 ≥ 권장×1.2 &amp; 접수 마감 D-14 이상 → <b>추천</b>, 확보 ≥ 권장이지만 1.2배 미만 또는 접수 마감 D-14 미만 → <b>주의</b>, 확보 &lt; 권장 → <b>다음 회차 권장</b>.</p>
  <h3>결제 전 체크 질문 3개</h3>
  <ol class="step-list">
    <li>이 학원·인강을 지금 결제하면, 원서접수 마감({fmt_md(r['reg_end']) if r else '—'}) 전에 준비를 마치고 시험일({fmt_md(r['exam_date']) if r else '—'})까지 하루 2시간으로 {j2['avail'] if r else '—'}시간(권장 {e['recommended_hours']}시간)을 채울 수 있나요?</li>
    <li>수업 일정이 내 하루 2시간·주 5일(주 10시간)과 맞나요? 내 속도로는 권장 시간의 {round(j2['ratio']*100) if r else '—'}%입니다.</li>
    <li>이 회차 접수를 놓치면 다음 회차는 언제 시작하나요? 환불·재수강 규정도 확인했나요?</li>
  </ol>
</section>

<section class="panel">
  <h2>다른 시험</h2>
  <div class="related">{related_html}</div>
</section>
</main>
{footer(2)}
</body>
</html>
"""
    return page + body


# ────────────────────────────── 카테고리 c/ ──────────────────────────────
def render_cat_page(c, edu, surfaces, exams):
    rows = c["rows"]
    h1 = f"{c['name']} GenRank 순위 {WEEK} — 공식 1위 vs 6개 AI 1순위"
    desc = f"GenRank '{c['name']}' 카테고리(브랜드 {c['brands']}개) 공식 순위 Top 15와 6개 AI의 브랜드별 언급률·1순위를 정리. 공식 1위 {c['official_top']['name']}({c['official_top']['score']:.1f}점)과 질문 '{c['duel']['text']}'의 AI 1순위를 비교합니다. 측정 주 {WEEK} · 출처 GenRank.com."
    model_ids = [s["model_id"] for s in surfaces]
    short = {s["model_id"]: s["short"] for s in surfaces}

    head_cells = "".join(f"<th>{esc(short[m])}</th>" for m in model_ids)
    body_rows = []
    for r in rows:
        cells = "".join(f'<td class="num">{r["models"][m]["mentions"]}/{r["models"][m]["trials"]}<span class="sub">{r["models"][m]["pct"]}%</span></td>' for m in model_ids)
        diff = r["prev_diff"]
        diff_txt = "—" if not diff else (f"▲{diff}" if diff > 0 else f"▼{-diff}")
        first_txt = f'{r["ai_first"]}/6' + (f'<span class="sub">Top3 {r["ai_top3"]}</span>' if r["ai_top3"] else "")
        body_rows.append(f"""<tr>
<td class="num"><b>#{r['rank']}</b><span class="sub">{diff_txt}</span></td>
<td><a href="../../b/{c['key']}/{quote(r['slug'], safe='')}/"><b>{esc(r['name'])}</b></a>{' <span class="tag-off">공식 1위</span>' if r['rank']==1 else ''}</td>
<td class="num"><b>{r['score']:.1f}</b></td>
<td class="num"><b>{r['pct']}%</b><span class="sub">{r['mentions']}/{r['trials']}</span>{('<span class="sub mv ' + ('up' if r['mention_delta'] > 0 else 'down') + '">전주 대비 ' + ('+' if r['mention_delta'] > 0 else '') + str(r['mention_delta']) + '%p</span>') if r.get('mention_delta') not in (None, 0) else ''}</td>
{cells}
<td class="num">{first_txt}</td>
<td><a href="{e_url(r['slug'])}" target="_blank" rel="noopener">/e/{esc(r['slug'])} ↗</a></td>
</tr>""")

    # AI별 최다 언급
    mt_rows = []
    for s in surfaces:
        mid = s["model_id"]
        mt = c["model_top"][mid]
        mt_rows.append(f'<tr><th scope="row"><a href="../../m/{MODEL_SLUG[mid]}/">{esc(s["short"])}</a></th><td><a href="../../b/{c["key"]}/{quote(mt["slug"], safe="")}/"><b>{esc(mt["name"])}</b></a></td><td class="num">{mt["pct"]}%<span class="sub">{mt["mentions"]}/{mt["trials"]}</span></td><td class="num">#{mt["rank"]}</td></tr>')

    dist = c["ai_first_dist"]
    dist_html = " · ".join(f'<b>{esc(c["row_by_slug"][s]["name"] if s in c["row_by_slug"] else s)}</b> {n}/6' for s, n in dist) or "1순위로 꼽힌 브랜드 없음"
    qs = c["duel"]["slug"]

    exam_links = [e for e in exams if (e.get("genrank") or {}).get("category_key") == c["key"]]
    exam_links_html = "".join(f'<a href="../../e/{e["slug"]}/"><b>{esc(e["short"])}</b> <span>{esc(e["date_status"])}</span></a>' for e in exam_links) or '<span class="sub">연결된 시험 없음</span>'

    resp_rows = []
    for r in c["duel"]["responses"]:
        firsts = " · ".join(r["first_raw"]) or "—"
        top3 = ", ".join(f'{e["name"]}({e["rank"]})' for e in r["entities"][:3])
        resp_rows.append(f"""<tr><th scope="row"><a href="../../m/{MODEL_SLUG[r['model_id']]}/">{esc(short[r['model_id']])}</a></th><td><b>{esc(firsts)}</b></td><td>{esc(top3)}</td><td class="num">{r['citations_total']}</td></tr>""")

    page = head(h1, desc, f"c/{c['key']}/", 2)
    body = topbar(2) + f"""<main id="main" class="wrap subpage">
<nav class="crumbs" aria-label="위치"><a href="../../">접수 마감 전에</a> <span>›</span> <a href="../../#hidden-facts">GenRank 숨은 사실</a> <span>›</span> <span>{esc(c['name'])}</span></nav>
<p class="kicker">GenRank.com 주간 인덱스 · 측정 주 {WEEK} · 방법론 {METH} · 출처 GenRank.com</p>
<h1>{esc(h1)}</h1>
<p class="lede">{esc(desc)}</p>
<div class="judge-cards">
  <div class="jc jc-main"><span class="jc-k">GenRank 공식 1위</span><b>{esc(c['official_top']['name'])}</b><span class="jc-sub">점수 {c['official_top']['score']:.1f} · 언급률 {c['official_top']['pct']}%</span></div>
  <div class="jc"><span class="jc-k">대표 질문</span><b class="q-text">“{esc(c['duel']['text'])}”</b><span class="jc-sub">6개 AI 실제 응답 · {c['duel']['weeks_measured']}주 측정</span></div>
  <div class="jc"><span class="jc-k">이 질문의 AI 1순위</span><b class="q-text">{dist_html}</b><span class="jc-sub">공식 1위 {esc(c['official_top']['name'])}의 AI 1순위: {c['row_by_slug'][c['official_top']['slug']]['ai_first']}/6</span></div>
</div>
<p class="lede"><a href="{cat_url(c['key'])}" target="_blank" rel="noopener">GenRank 카테고리 원문 ↗</a> · <a href="{q_url(qs)}" target="_blank" rel="noopener">GenRank 질문 원문 ↗</a> · <a href="../../q/{qs}/">이 질문의 6개 AI 답변 ＞</a> · <a href="../../#calculator">계산기에서 이 카테고리의 준비처로 2027 시험 계산 ＞</a></p>

<section class="panel">
  <h2>공식 순위 Top 15 · 브랜드별 AI 언급률 (6개 AI)</h2>
  <div class="table-wrap"><table class="data-table"><thead><tr><th>순위</th><th>브랜드</th><th>점수</th><th>언급률</th>{head_cells}<th>이 질문 1순위</th><th>GenRank</th></tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>
  <p class="table-note">언급률 = 그 브랜드를 언급한 응답 수 / 해당 AI의 시험 시도 수. '이 질문 1순위'는 질문 “{esc(c['duel']['text'])}”의 6개 AI 응답에서 브랜드를 1순위로 꼽은 횟수입니다. 브랜드 이름을 누르면 브랜드 페이지로 갑니다. 전주 대비 = 지난 측정 주 {esc(PREV_WEEK)} 대비 순위·언급률 변동(<a href="../../weekly/">주간 변동 리포트 ＞</a>).</p>
</section>

<section class="panel">
  <h2>AI별 최다 언급 브랜드</h2>
  <div class="table-wrap"><table class="data-table"><thead><tr><th>AI</th><th>최다 언급 브랜드</th><th>언급률</th><th>GenRank 순위</th></tr></thead><tbody>{''.join(mt_rows)}</tbody></table></div>
</section>

<section class="panel">
  <h2>질문 “{esc(c['duel']['text'])}” — AI별 1순위와 상위 3위</h2>
  <div class="table-wrap"><table class="data-table"><thead><tr><th>AI</th><th>1순위</th><th>상위 3위</th><th>인용 출처 수</th></tr></thead><tbody>{''.join(resp_rows)}</tbody></table></div>
  <p class="lede"><a href="../../q/{qs}/">6개 AI 실제 응답 발췌 보기 ＞</a></p>
</section>

<section class="panel">
  <h2>이 카테고리의 준비처로 계산하는 2027 시험</h2>
  <div class="related">{exam_links_html}</div>
</section>
</main>
{footer(2)}
</body>
</html>"""
    return page + body


# ────────────────────────────── 질문 q/ ──────────────────────────────
def render_q_page(c, surfaces, exams):
    duel = c["duel"]
    short = {s["model_id"]: s["short"] for s in surfaces}
    h1 = f"“{duel['text']}” — 6개 AI 실제 응답과 1순위 브랜드 (GenRank {WEEK})"
    desc = f"GenRank 질문 '{duel['text']}'에 6개 AI가 실제로 답한 내용을 발췌와 함께 비교. 공식 1위 {c['official_top']['name']} vs AI 1순위 {', '.join(c['ai_first_raw'].keys())[:80]}. 측정 주 {WEEK} · 출처 GenRank.com."
    cards = []
    for r in duel["responses"]:
        ents = "".join(f'<li><span class="ent-rank">{e.get("rank") or "—"}</span><span class="ent-name">{esc(e["name"])}</span></li>' for e in r["entities"][:6])
        firsts = " · ".join(r["first_raw"]) or "—"
        cards.append(f"""<article class="resp-card">
  <header><a href="../../m/{MODEL_SLUG[r['model_id']]}/"><b>{esc(short[r['model_id']])}</b></a><span class="resp-first">1순위: {esc(firsts)}</span>{' <span class="tag-new">이번 주 1순위 변경 · 지난주 ' + esc(r.get("prev_first") or "—") + '</span>' if r.get("first_changed") else ''}</header>
  <blockquote>{esc(r['excerpt'])}</blockquote>
  <div class="resp-meta"><span>추천 브랜드 {r['entities_total']}개</span><span>인용 출처 {r['citations_total']}개</span><span>도메인: {esc(', '.join(r['citation_domains']) or '—')}</span></div>
  <ol class="ent-list">{ents}</ol>
</article>""")

    dist_rows = "".join(f'<tr><td><b>{esc(c["row_by_slug"][s]["name"] if s in c["row_by_slug"] else s)}</b></td><td class="num">{n}/6</td><td><a href="../../b/{c["key"]}/{quote(s, safe="")}/">브랜드 페이지</a></td><td><a href="{e_url(s)}" target="_blank" rel="noopener">GenRank ↗</a></td></tr>' for s, n in c["ai_first_dist"])
    raw_rows = "".join(f'<tr><td>{esc(k)}</td><td class="num">{v}/6</td></tr>' for k, v in c["ai_first_raw"].items())

    exam_links = [e for e in exams if (e.get("genrank") or {}).get("question_slug") == duel["slug"]]
    exam_links_html = "".join(f'<a href="../../e/{e["slug"]}/"><b>{esc(e["short"])}</b> <span>{esc(e["date_status"])}</span></a>' for e in exam_links) or '<span class="sub">이 질문에 직접 연결된 시험 없음</span>'

    page = head(h1, desc, f"q/{duel['slug']}/", 2, extra_ld=[{
        "@context": "https://schema.org", "@type": "QAPage",
        "mainEntity": {"@type": "Question", "name": duel["text"],
                       "datePublished": WEEK,
                       "answerCount": len(duel["responses"]),
                       "suggestedAnswer": [{"@type": "Answer", "text": r["excerpt"], "author": {"@type": "Organization", "name": short[r["model_id"]]}} for r in duel["responses"][:3]]},
    }])
    body = topbar(2) + f"""<main id="main" class="wrap subpage">
<nav class="crumbs" aria-label="위치"><a href="../../">접수 마감 전에</a> <span>›</span> <a href="../../#hidden-facts">GenRank 숨은 사실</a> <span>›</span> <span>{esc(c['name'])}</span></nav>
<p class="kicker">GenRank.com 질문 원문 · 측정 주 {WEEK} · 방법론 {METH} · {duel['weeks_measured']}주 측정 · 출처 GenRank.com</p>
<h1>“{esc(duel['text'])}”</h1>
<p class="lede">6개 AI가 실제로 남긴 응답 발췌(최대 230자)와 각 응답이 꼽은 추천 브랜드입니다. 발췌는 원문에서 마크다운만 정리했고 지어낸 문장은 없습니다. <a href="{q_url(duel['slug'])}" target="_blank" rel="noopener">GenRank 질문 원문 보기 ↗</a> · <a href="../../c/{c['key']}/">카테고리 순위·AI별 언급률 ＞</a></p>
<div class="judge-cards">
  <div class="jc jc-main"><span class="jc-k">GenRank 공식 1위</span><b>{esc(c['official_top']['name'])}</b><span class="jc-sub">점수 {c['official_top']['score']:.1f} · 언급률 {c['official_top']['pct']}%</span></div>
  <div class="jc"><span class="jc-k">6개 AI 중 1순위로 꼽은 횟수</span><b class="q-text">{' · '.join(f'{esc(k)} {v}/6' for k, v in c['ai_first_raw'].items())}</b><span class="jc-sub">공식 1위 {esc(c['official_top']['name'])}: {c['row_by_slug'][c['official_top']['slug']]['ai_first']}/6</span></div>
</div>
<section class="panel">
  <h2>AI별 1순위 횟수</h2>
  <div class="grid-2"><div class="table-wrap"><table class="data-table"><thead><tr><th>브랜드(카테고리 순위 기준)</th><th>1순위</th><th></th><th>GenRank</th></tr></thead><tbody>{dist_rows}</tbody></table></div>
  <div class="table-wrap"><table class="data-table"><thead><tr><th>응답에 적힌 1순위 표기(원문)</th><th>AI 수</th></tr></thead><tbody>{raw_rows}</tbody></table></div></div>
</section>
<section class="panel">
  <h2>6개 AI 실제 응답</h2>
  <div class="resp-grid">{''.join(cards)}</div>
</section>
<section class="panel">
  <h2>이 질문에 연결된 2027 시험</h2>
  <div class="related">{exam_links_html}</div>
</section>
</main>
{footer(2)}
</body>
</html>"""
    return page + body


# ────────────────────────────── AI m/ ──────────────────────────────
def render_m_page(s, edu, surfaces):
    mid = s["model_id"]
    slug = MODEL_SLUG[mid]
    cats = [edu[k] for k in EDU_KEYS]
    picks = []
    for c in cats:
        mt = c["model_top"][mid]
        top5 = sorted(c["rows"], key=lambda r: (-r["models"][mid]["pct"], -r["models"][mid]["mentions"], r["rank"]))[:5]
        rows5 = "".join(f'<tr><td class="num">#{r["rank"]}</td><td><a href="../../b/{c["key"]}/{quote(r["slug"], safe="")}/"><b>{esc(r["name"])}</b></a></td><td class="num"><b>{r["models"][mid]["pct"]}%</b><span class="sub">{r["models"][mid]["mentions"]}/{r["models"][mid]["trials"]}</span></td><td class="num">{r["ai_first"]}/6</td></tr>' for r in top5)
        picks.append(f"""<article class="panel"><h2>{esc(c['name'])} · 최다 언급 <a href="../../b/{c['key']}/{quote(mt['slug'], safe='')}/">{esc(mt['name'])}</a> ({mt['pct']}%)</h2>
<div class="table-wrap"><table class="data-table"><thead><tr><th>GenRank 순위</th><th>브랜드</th><th>{esc(s['short'])} 언급률</th><th>질문 1순위</th></tr></thead><tbody>{rows5}</tbody></table></div>
<p class="lede">공식 1위 <b>{esc(c['official_top']['name'])}</b>의 {esc(s['short'])} 언급률: {c['rows'][0]['models'][mid]['pct']}% ({c['rows'][0]['models'][mid]['mentions']}/{c['rows'][0]['models'][mid]['trials']}) · <a href="../../c/{c['key']}/">카테고리 상세 ＞</a> · <a href="../../q/{c['duel']['slug']}/">질문 6개 AI 응답 ＞</a></p></article>""")

    qrows = []
    for c in cats:
        r = next(x for x in c["duel"]["responses"] if x["model_id"] == mid)
        firsts = " · ".join(r["first_raw"]) or "—"
        qrows.append(f'<tr><td><a href="../../q/{c["duel"]["slug"]}/">{esc(c["duel"]["text"])}</a></td><td><b>{esc(firsts)}</b></td><td>{esc(", ".join(e["name"] for e in r["entities"][:3]))}</td></tr>')

    h1 = f"{s['name']} ({s['provider']}) — GenRank 교육 4개 카테고리 추천 프로필"
    desc = f"GenRank AI '{s['name']}'(제공사 {s['provider']}, 가중치 {round(s['weight']*100)}%)가 공무원·자격증 학원, 외국어학원, 언어 학습 앱, 코딩 부트캠프에서 가장 많이 언급한 브랜드와 질문 4개의 1순위. 측정 주 {WEEK}."
    page = head(h1, desc, f"m/{slug}/", 2)
    body = topbar(2) + f"""<main id="main" class="wrap subpage">
<nav class="crumbs" aria-label="위치"><a href="../../">접수 마감 전에</a> <span>›</span> <a href="../../#ai-ranking">AI별 추천 순위</a> <span>›</span> <span>{esc(s['short'])}</span></nav>
<p class="kicker">GenRank AI 6곳 중 1곳 · 측정 주 {WEEK} · 방법론 {METH} · 출처 GenRank.com</p>
<h1>{esc(h1)}</h1>
<p class="lede">제공사 {esc(s['provider'])} · 수집 방식 {esc(s['collection'])} · 가중치 {round(s['weight']*100)}% · 웹 검색 {'사용' if s.get('web_search') else '미사용'}. 아래는 이 AI의 응답에서 <b>브랜드를 언급한 비율</b> 기준 상위 5곳과, 질문 4개에서 1순위로 꼽은 브랜드입니다. <a href="{GR}" target="_blank" rel="noopener">GenRank.com ↗</a></p>
{''.join(picks)}
<section class="panel">
  <h2>질문 4개에서 이 AI의 1순위</h2>
  <div class="table-wrap"><table class="data-table"><thead><tr><th>질문</th><th>1순위</th><th>상위 3위</th></tr></thead><tbody>{''.join(qrows)}</tbody></table></div>
</section>
</main>
{footer(2)}
</body>
</html>"""
    return page + body


# ────────────────────────────── 브랜드 b/{cat}/{slug}/ ──────────────────────────────
def render_brand_page(c, r, surfaces, exams):
    short = {s["model_id"]: s["short"] for s in surfaces}
    model_ids = [s["model_id"] for s in surfaces]
    biggest = max(r["models"].items(), key=lambda kv: kv[1]["pct"]) if r["models"] else None
    h1 = f"{r['name']} — GenRank '{c['name']}' {r['rank']}위 · AI 6곳 언급률"
    desc = f"GenRank '{c['name']}' 카테고리 {r['rank']}위 {r['name']}(점수 {r['score']:.1f}, 언급률 {r['pct']}%). 6개 AI의 브랜드별 언급률과 질문 '{c['duel']['text']}'에서 1순위로 꼽힌 횟수 {r['ai_first']}/6. 측정 주 {WEEK} · 출처 GenRank.com."
    cells = "".join(f'<tr><th scope="row"><a href="../../m/{MODEL_SLUG[m]}/">{esc(short[m])}</a></th><td class="num">{r["models"][m]["mentions"]}/{r["models"][m]["trials"]}</td><td class="num"><b>{r["models"][m]["pct"]}%</b></td></tr>' for m in model_ids)
    peers = [x for x in c["rows"] if x["slug"] != r["slug"]][:8]
    peer_html = "".join(f'<a href="../{quote(x["slug"], safe="")}/"><b>{esc(x["name"])}</b> <span>#{x["rank"]}</span></a>' for x in peers)
    exam_links = [e for e in exams if any(p["slug"] == r["slug"] for p in e["prep_resolved"])]
    exam_html = "".join(f'<a href="../../../e/{e["slug"]}/"><b>{esc(e["short"])}</b> <span>{esc(e["date_status"])}</span></a>' for e in exam_links) or '<span class="sub">이 브랜드로 계산하는 2027 시험 매핑은 아직 없습니다.</span>'

    page = head(h1, desc, f"b/{c['key']}/{r['slug']}/", 3)
    body = topbar(3) + f"""<main id="main" class="wrap subpage">
<nav class="crumbs" aria-label="위치"><a href="../../../">접수 마감 전에</a> <span>›</span> <a href="../../{c['key']}/">{esc(c['name'])}</a> <span>›</span> <span>{esc(r['name'])}</span></nav>
<p class="kicker">GenRank.com 주간 인덱스 · 측정 주 {WEEK} · 방법론 {METH} · 출처 GenRank.com</p>
<h1>{esc(h1)}</h1>
<div class="judge-cards">
  <div class="jc jc-main"><span class="jc-k">GenRank 순위</span><b>#{r['rank']}</b><span class="jc-sub">점수 {r['score']:.1f} · 전주 대비 {'▲' + str(r['prev_diff']) if r['prev_diff'] > 0 else ('▼' + str(-r['prev_diff']) if r['prev_diff'] < 0 else '—')}</span></div>
  <div class="jc"><span class="jc-k">전체 언급률</span><b>{r['pct']}%</b><span class="jc-sub">{r['mentions']}/{r['trials']} 응답{' · 전주 대비 ' + ('+' if r['mention_delta'] > 0 else '') + str(r['mention_delta']) + '%p' if r.get('mention_delta') not in (None, 0) else ''}</span></div>
  <div class="jc"><span class="jc-k">질문 “{esc(c['duel']['text'])}”</span><b>1순위 {r['ai_first']}/6</b><span class="jc-sub">상위 3위 {r['ai_top3']}/6</span></div>
  <div class="jc"><span class="jc-k">가장 많이 언급한 AI</span><b>{esc(short[biggest[0]]) if biggest else '—'}</b><span class="jc-sub">{biggest[1]['pct'] if biggest else '—'}% ({biggest[1]['mentions'] if biggest else 0}/{biggest[1]['trials'] if biggest else 0})</span></div>
</div>
<p class="lede"><a href="{e_url(r['slug'])}" target="_blank" rel="noopener">GenRank 브랜드 원문 ↗</a> · <a href="{cat_url(c['key'])}" target="_blank" rel="noopener">GenRank 카테고리 ↗</a> · <a href="../../{c['key']}/">카테고리 순위표 ＞</a> · <a href="../../q/{c['duel']['slug']}/">질문 6개 AI 응답 ＞</a></p>
<section class="panel">
  <h2>AI 6곳의 브랜드 언급률</h2>
  <div class="table-wrap"><table class="data-table"><thead><tr><th>AI</th><th>언급/시도</th><th>언급률</th></tr></thead><tbody>{cells}</tbody></table></div>
  <p class="table-note">언급률 = 그 AI의 시험 시도 중 이 브랜드를 언급한 응답의 비율. 질문 “{esc(c['duel']['text'])}”의 6개 응답에서 1순위로 꼽힌 횟수는 {r['ai_first']}/6입니다.</p>
</section>
<section class="panel">
  <h2>이 브랜드로 계산하는 2027 시험</h2>
  <div class="related">{exam_html}</div>
  <p class="lede">시험 과정 개설 여부는 브랜드마다 다릅니다 — 결제 전 학원에서 확인하세요. <a href="../../../#calculator">계산기에서 내 하루 공부시간으로 다시 계산 ＞</a></p>
</section>
<section class="panel">
  <h2>같은 카테고리 브랜드</h2>
  <div class="related">{peer_html}</div>
</section>
</main>
{footer(3)}
</body>
</html>"""
    return page + body


# ────────────────────────────── main ──────────────────────────────
def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main():
    global WEEK, PREV_WEEK, METH, COLLECTED_UTC, COLLECTION_ISO, NEXT_REFRESH
    jury, sched = load_inputs()
    WEEK = jury["week_start"]
    PREV_WEEK = jury.get("previous_week") or ""
    METH = jury.get("methodology_version") or ""
    lr = (jury.get("latest_run") or {}).get("completed_at") or ""
    if lr:
        COLLECTION_ISO = lr[:19] + "Z"
        COLLECTED_UTC = lr[:10]
    NEXT_REFRESH = (d_parse(WEEK) + timedelta(days=7)).isoformat()
    prev = load_prev_week()
    edu, surfaces = build_edu(jury)
    weekly = build_weekly(jury, edu, prev)
    exams = enrich_exams(sched, edu, surfaces)
    facts = build_facts(edu, weekly)
    events = registration_events(exams, TODAY, 8)

    # 정적 페이지 출력 전에 이전 생성물 정리 (교육 외 카테고리·v7 페이지)
    import shutil
    for d in ["g", "d"]:
        p = ROOT / d
        if p.exists():
            shutil.rmtree(p)
    for d in ["c", "q", "m", "e", "b", "ics", "weekly"]:
        p = ROOT / d
        if p.exists():
            shutil.rmtree(p)
        p.mkdir(parents=True)

    # index
    write(ROOT / "index.html", render_index(edu, surfaces, exams, facts, events, sched, weekly))
    # weekly/
    write(ROOT / "weekly" / "index.html", render_weekly_page(weekly, edu, surfaces, exams))

    # e/
    for e in exams:
        write(ROOT / "e" / e["slug"] / "index.html", render_exam_page(e, edu, surfaces, exams))

    # c/ q/ m/
    for k in EDU_KEYS:
        write(ROOT / "c" / k / "index.html", render_cat_page(edu[k], edu, surfaces, exams))
        write(ROOT / "q" / edu[k]["duel"]["slug"] / "index.html", render_q_page(edu[k], surfaces, exams))
    for s in surfaces:
        write(ROOT / "m" / MODEL_SLUG[s["model_id"]] / "index.html", render_m_page(s, edu, surfaces))

    # b/
    for k in EDU_KEYS:
        for r in edu[k]["rows"]:
            write(ROOT / "b" / k / r["slug"] / "index.html", render_brand_page(edu[k], r, surfaces, exams))

    # ics
    for e in exams:
        if e.get("rounds"):
            write(ROOT / "ics" / f"{e['slug']}.ics", exam_ics(e))
    write(ROOT / "ics" / "next-registrations.ics", next_ics(exams, TODAY))

    # site_data.json (검증·재현용 파생 데이터) + week_meta.json (브라우저가 읽는 공개 스냅샷 메타)
    out = {
        "meta": {"generated_for": "GenRank 개발 트랙 0151 · v10", "week_start": jury["week_start"],
                 "prev_week": jury.get("previous_week"),
                 "methodology_version": jury["methodology_version"], "generated_at": jury["generated_at"],
                 "as_of": TODAY.isoformat(), "source": "GenRank.com", "source_url": GR},
        "surfaces": surfaces,
        "categories": {k: {kk: vv for kk, vv in v.items() if kk != "row_by_slug"} for k, v in edu.items()},
        "weekly": weekly,
        "exams": [{
            "slug": e["slug"], "name": e["name"], "group_key": e["group_key"], "date_status": e["date_status"],
            "recommended_hours": e["recommended_hours"], "recommended_basis": e["recommended_basis"],
            "source_name": e["source_name"], "source_url": e["source_url"], "checked_at": e["checked_at"],
            "rounds": e.get("rounds", []), "ref_2026": e.get("ref_2026", []), "prep": e["prep_resolved"],
            "today_judge": {str(h): eval_judge(e, e["rounds"][next_round_index(e, TODAY)] if next_round_index(e, TODAY) is not None else None, TODAY, h) for h in (1, 2, 4, 6)},
        } for e in exams],
        "facts": facts,
    }
    write(ROOT / "data" / "site_data.json", json.dumps(out, ensure_ascii=False, indent=1))
    write(ROOT / "data" / "week_meta.json", json.dumps(week_meta(jury), ensure_ascii=False, indent=1) + "\n")

    # sitemap.xml · robots.txt · .nojekyll
    urls = [f"{SITE}/"]
    urls += [f"{SITE}/weekly/"]
    urls += [f"{SITE}/e/{e['slug']}/" for e in exams]
    urls += [f"{SITE}/c/{k}/" for k in EDU_KEYS]
    urls += [f"{SITE}/q/{edu[k]['duel']['slug']}/" for k in EDU_KEYS]
    urls += [f"{SITE}/m/{MODEL_SLUG[s['model_id']]}/" for s in surfaces]
    for k in EDU_KEYS:
        for r in edu[k]["rows"]:
            urls.append(f"{SITE}/b/{k}/{quote(r['slug'], safe='')}/")
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"  <url><loc>{html.escape(u)}</loc><lastmod>{AS_OF}</lastmod><changefreq>weekly</changefreq><priority>{'1.0' if u == SITE + '/' else '0.7'}</priority></url>")
    sm.append("</urlset>")
    write(ROOT / "sitemap.xml", "\n".join(sm) + "\n")
    write(ROOT / "robots.txt", "User-agent: *\nAllow: /\nSitemap: https://lucyleeswiss-lab.github.io/genrank-ai-jury/sitemap.xml\n")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")

    print(f"index.html: {(ROOT/'index.html').stat().st_size} bytes")
    print(f"pages: e/{len(exams)} c/{len(EDU_KEYS)} q/{len(EDU_KEYS)} m/{len(surfaces)} b/{sum(len(edu[k]['rows']) for k in EDU_KEYS)}  sitemap={len(urls)} urls")
    print("ics:", sorted(p.name for p in (ROOT/'ics').glob('*.ics')))


if __name__ == "__main__":
    main()
