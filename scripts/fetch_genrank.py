#!/usr/bin/env python3
"""GenRank API v2 데이터 수집 스크립트 — 「접수 마감 전에」 v9 (GenRank 개발 트랙 0151)

사용법:
    export GENRANK_API_KEY=...      # 또는 볼트 named secret (셸에서 이름으로 참조)
    python3 scripts/fetch_genrank.py discover
    python3 scripts/fetch_genrank.py fetch-cats --start 0 --count 30
    python3 scripts/fetch_genrank.py fetch-cats --start 30 --count 30
    python3 scripts/fetch_genrank.py fetch-witness      # 상위 10개 카테고리 원문 응답(180자 발췌, v6 정적 페이지용)
    python3 scripts/fetch_genrank.py fetch-duels --start 0 --count 30   # 60개 카테고리 대표 질문 1개씩 — 결투 풀(230자 발췌)
    python3 scripts/fetch_genrank.py fetch-duels --start 30 --count 30
    python3 scripts/fetch_genrank.py build-duels        # data/jury_data.json 에 duels[] 추가 (기존 데이터 보존)
    python3 scripts/fetch_genrank.py build              # 전체 재구성(캐시가 없으면 fetch-* 를 먼저 실행)

- API 키는 환경변수 GENRANK_API_KEY 에서만 읽으며, 어떤 파일에도 쓰지 않는다.
- 원본 응답은 data/_cache/ 에 캐시되어 재실행 시 네트워크 호출을 아낀다.
- 요청 간 최소 2.3초 간격(분당 약 26건)으로 대회 한도(30/분) 안에서 수집한다.
- 429/503 응답은 Retry-After 만큼 기다렸다가 재시도한다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://www.genrank.com/api/v2"
ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "_cache"
OUT = ROOT / "data" / "jury_data.json"
LANG = "ko"

MIN_INTERVAL = 2.3  # seconds between live requests
_last_call = 0.0
_stats = {"live": 0, "cache": 0, "retries": 0}


# --------------------------------------------------------------------------
# 선정 카테고리 (~60개): 일상 소비·결정·비교가 재미있는 대표 카테고리.
# 앞의 10개는 '인기 결정 주제'로, 질문/원문 응답(인용 출처) 데이터를 함께 수집한다.
# --------------------------------------------------------------------------
SELECTED: list[tuple[str, str, str]] = [
    # (key, 짧은 표시명, 대분류 그룹) — 앞의 10개는 인기 프리셋 + 원문 응답(인용 출처) 수집 대상
    ("services-restaurant-brands", "외식 프랜차이즈", "외식·카페"),
    ("software-entertainment-videostreaming", "영상 스트리밍", "미디어·콘텐츠"),
    ("services-financial-creditcards", "신용카드", "금융"),
    ("software-ecommerce-shopping", "쇼핑·오픈마켓", "쇼핑·플랫폼"),
    ("services-financial-banks", "은행", "금융"),
    ("places-study-cafes", "스터디카페", "공간"),
    ("places-cafes", "카페·베이커리", "외식·카페"),
    ("products-pets-cat-food", "고양이 사료·간식", "반려동물"),
    ("products-food-coffee", "커피", "식품·음료"),
    ("places-accommodations", "호텔·숙박", "여행·숙박"),
    # --- 나머지 50개 ---
    ("products-pets-dog-food", "강아지 사료·간식", "반려동물"),
    ("services-pets-vets", "동물병원", "반려동물"),
    ("software-entertainment-musicstreaming", "음악 스트리밍", "미디어·콘텐츠"),
    ("content-tv-kdramas", "K-드라마", "미디어·콘텐츠"),
    ("content-film-korean", "한국 영화", "미디어·콘텐츠"),
    ("content-film-japanese", "일본 영화", "미디어·콘텐츠"),
    ("content-film-european", "유럽 영화", "미디어·콘텐츠"),
    ("content-gaming-mobile", "모바일 게임", "게임"),
    ("software-ecommerce-sitebuilders", "웹사이트 빌더", "쇼핑·플랫폼"),
    ("software-ecommerce-secondhand", "중고거래 앱", "쇼핑·플랫폼"),
    ("software-lifestyle-navigation", "지도·내비 앱", "앱·AI"),
    ("software-social-messaging", "메신저 앱", "앱·AI"),
    ("software-lifestyle-translation", "번역 앱", "앱·AI"),
    ("software-ai-assistants", "AI 어시스턴트", "앱·AI"),
    ("services-financial-insurance", "보험", "금융"),
    ("services-financial-investing", "투자·증권", "금융"),
    ("services-financial-loans", "대출 서비스", "금융"),
    ("services-financial-payments", "간편결제", "금융"),
    ("services-telecom-mobile", "이동통신", "통신"),
    ("services-telecom-mvno", "알뜰폰", "통신"),
    ("services-education-certification", "자격증·공무원 학원", "교육·학습"),
    ("services-education-language", "외국어학원", "교육·학습"),
    ("software-education-languages", "언어 학습 앱", "교육·학습"),
    ("services-education-coding", "코딩 부트캠프", "교육·학습"),
    ("places-workspaces", "코워킹 스페이스", "공간"),
    ("places-travel-attractions", "관광 명소", "여행·숙박"),
    ("places-travel-mountains", "산·등산로", "여행·숙박"),
    ("places-travel-islands", "섬", "여행·숙박"),
    ("services-travel-airlines", "항공사", "여행·숙박"),
    ("places-campsites", "캠핑장·글램핑", "여행·숙박"),
    ("products-baby-toys", "장난감", "키즈·장난감"),
    ("products-baby-boardgames", "보드게임·퍼즐", "키즈·장난감"),
    ("products-baby-dolls", "인형·피규어", "키즈·장난감"),
    ("products-baby-strollers", "유모차·카시트", "키즈·장난감"),
    ("products-beauty-fragrance", "향수", "뷰티·패션"),
    ("products-beauty-suncare", "선케어", "뷰티·패션"),
    ("products-fashion-shoes", "신발·스니커즈", "뷰티·패션"),
    ("services-beauty-hair", "미용실", "뷰티·패션"),
    ("products-health-vitamins", "비타민·영양제", "건강"),
    ("products-health-otc", "일반의약품", "건강"),
    ("services-health-checkup", "건강검진센터", "건강"),
    ("products-home-mattresses", "매트리스", "홈·리빙"),
    ("products-home-vacuums", "청소기·로봇청소기", "홈·리빙"),
    ("products-electronics-computers", "컴퓨터·노트북", "전자기기"),
    ("products-electronics-phones", "스마트폰·태블릿", "전자기기"),
    ("products-vehicles-ev", "전기차", "자동차"),
    ("services-auto-wash", "세차·디테일링", "자동차"),
    ("services-fitness-yoga", "요가·필라테스", "피트니스"),
    ("services-fitness-gyms", "헬스장", "피트니스"),
    ("services-logistics-moving", "이삿짐센터", "생활 서비스"),
]


def _slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", s)[:180]


def _cache_path(path: str, params: dict) -> Path:
    q = urllib.parse.urlencode(sorted(params.items()))
    return CACHE / f"{_slug(path) }__{_slug(q)}.json"


def api_get(path: str, params: dict, use_cache: bool = True) -> dict:
    """GET one API route. Returns parsed JSON. Caches successful responses."""
    global _last_call
    params = {"language": LANG, **params}
    cp = _cache_path(path, params)
    if use_cache and cp.exists():
        _stats["cache"] += 1
        return json.loads(cp.read_text(encoding="utf-8"))

    key = os.environ.get("GENRANK_API_KEY", "")
    if not key:
        raise SystemExit("GENRANK_API_KEY environment variable is empty. Read it from the vault by name first.")
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    attempt = 0
    while True:
        wait = MIN_INTERVAL - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "User-Agent": "genrank-ai-jury/1.0 (hackathon development track)",
        })
        _last_call = time.time()
        _stats["live"] += 1
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                body = resp.read().decode("utf-8")
                data = json.loads(body)
                cp.parent.mkdir(parents=True, exist_ok=True)
                cp.write_text(body, encoding="utf-8")
                day_left = resp.headers.get("X-Quota-Remaining")
                print(f"  200 {path} {params} (day left: {day_left})", file=sys.stderr)
                return data
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code in (429, 503) and attempt < 4:
                attempt += 1
                _stats["retries"] += 1
                retry_after = e.headers.get("Retry-After")
                try:
                    retry_after = float(retry_after) if retry_after else None
                except ValueError:
                    retry_after = None
                if retry_after is None:
                    try:
                        retry_after = float(json.loads(body).get("retry_after_seconds", 60))
                    except Exception:
                        retry_after = 60.0
                sleep_s = min(max(retry_after, 1.0) + 1.0, 90.0) if e.code == 429 else max(retry_after, 2.0)
                print(f"  {e.code} on {path} -> wait {sleep_s:.1f}s (attempt {attempt})", file=sys.stderr)
                time.sleep(sleep_s)
                continue
            print(f"  {e.code} {path}: {body[:300]}", file=sys.stderr)
            raise


def surface_group(model: dict) -> str:
    """네이버 AI vs 글로벌 AI 분류."""
    prov = (model.get("provider") or "").lower()
    name = (model.get("name") or "").lower()
    mid = (model.get("model_id") or "").lower()
    if "naver" in prov or "naver" in name or "naver" in mid:
        return "naver"
    return "global"


def cmd_discover(_args):
    cats = api_get("/categories", {"limit": 1000})
    models = api_get("/models", {})
    runs = api_get("/runs", {"weeks": 6})
    print(json.dumps({
        "categories_total": cats.get("total"),
        "categories_returned": len(cats.get("categories", [])),
        "models": [{k: m.get(k) for k in ("model_id", "name", "provider", "weight", "role", "collection", "web_search")} for m in models.get("models", [])],
        "retired": models.get("retired"),
        "runs": [{k: r.get(k) for k in ("week_start", "scope", "language", "status", "questions_total", "questions_completed")} for r in runs.get("runs", [])],
    }, ensure_ascii=False, indent=1))


def cmd_fetch_cats(args):
    sel = SELECTED[args.start: args.start + args.count]
    if not sel:
        raise SystemExit("empty selection slice")
    for key, _short, _group in sel:
        api_get(f"/categories/{key}/matrix", {"limit": 15})
        api_get(f"/categories/{key}/rankings", {"limit": 15})
    print(f"done: {len(sel)} categories; stats={_stats}", file=sys.stderr)


# 대표 질문 1건 선정: 카테고리 순위와 가장 잘 맞는 일반 질문을 우선한다.
WITNESS_PICK: dict[str, str] = {
    "services-restaurant-brands": "restaurant-brands-best-general",
    "software-entertainment-videostreaming": "video-streaming-apps-ko",
    "services-financial-creditcards": "credit-cards-offer-rewards-ko",
    "software-ecommerce-shopping": "ecommerce-best-general",
    "services-financial-banks": "financial-banks-transactional-general",
    "places-study-cafes": "study-cafes-best-general",
    "places-cafes": "cafes-best-general",
    "products-pets-cat-food": "cat-food-brands-trusted-ko",
    "products-food-coffee": "coffee-brands-ko",
    "places-accommodations": "accommodations-best-hocance",
}


def pick_question(qs: list[dict], key: str | None = None) -> dict | None:
    """대표 질문 1건: WITNESS_PICK 우선, 없으면 general/브랜드 질문 우선."""
    if not qs:
        return None
    if key and WITNESS_PICK.get(key):
        for q in qs:
            if q.get("slug") == WITNESS_PICK[key]:
                return q
    def score(q):
        s = 0
        slug = q.get("slug", "")
        text = q.get("text", "")
        if "general" in slug:
            s += 80
        if slug.endswith("-ko") or "brands" in slug:
            s += 25
        if any(k in text for k in ("순위", "브랜드", "가장 좋은", "가장 믿을", "가장")):
            s += 20
        if q.get("status") == "active":
            s += 100
        if q.get("intent") in ("choose", "compare", "best"):
            s += 10
        return s
    return sorted(qs, key=score, reverse=True)[0]


def cmd_fetch_witness(args):
    """상위 인기 10개 카테고리: questions(limit=3) + 대표 질문 results."""
    top = SELECTED[:10]
    for key, _short, _group in top:
        data = api_get(f"/categories/{key}/questions", {"limit": 3})
        qs = data.get("questions", [])
        q = pick_question(qs, key)
        if q:
            api_get(f"/questions/{q['slug']}/results", {})
    print(f"done witness; stats={_stats}", file=sys.stderr)


# ---------------------------------------------------------------------------
# v7 결투(duel) 풀 — 60개 카테고리 대표 질문 1개씩 × 6개 AI 응답
# ---------------------------------------------------------------------------
DUEL_EXCERPT = 230
DUELS_INDEX = CACHE / "_duels_index.json"


def _load_duels_index() -> dict:
    if DUELS_INDEX.exists():
        try:
            return json.loads(DUELS_INDEX.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_duels_index(idx: dict) -> None:
    DUELS_INDEX.parent.mkdir(parents=True, exist_ok=True)
    DUELS_INDEX.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")


def _question_score(q: dict) -> int:
    s = 0
    slug = q.get("slug", "")
    text = q.get("text", "")
    if "general" in slug:
        s += 80
    if slug.endswith("-ko") or "brands" in slug:
        s += 25
    if any(k in text for k in ("순위", "브랜드", "가장 좋은", "가장 믿을", "추천", "가장")):
        s += 20
    if q.get("status") == "active":
        s += 100
    if q.get("intent") in ("choose", "compare", "best"):
        s += 10
    return s


def _duel_candidates(qs: list[dict], key: str | None = None) -> list[dict]:
    """대표 질문 우선: pick_question 결과 → 나머지는 점수순(active 우선)."""
    if not qs:
        return []
    first = pick_question(qs, key)
    rest = [q for q in qs if q is not first]
    out = ([first] if first else []) + sorted(rest, key=_question_score, reverse=True)
    return out


def cmd_fetch_duels(args):
    """60개 카테고리: questions(limit=50) 를 받아 대표 질문 1개를 골라 results 를 수집한다."""
    sel = SELECTED[args.start: args.start + args.count]
    idx = _load_duels_index()
    done = 0
    for key, _short, _group in sel:
        qdata = api_get(f"/categories/{key}/questions", {"limit": 50})
        qs = qdata.get("questions", [])
        picked = None
        for q in _duel_candidates(qs, key):
            slug = q.get("slug")
            if not slug:
                continue
            try:
                res = api_get(f"/questions/{slug}/results", {})
            except urllib.error.HTTPError as e:
                print(f"  skip {slug}: HTTP {e.code}", file=sys.stderr)
                continue
            ok = [r for r in res.get("responses", []) if r.get("status") == "ok" and (r.get("response_text") or "").strip()]
            if len(ok) >= 2:
                picked = {
                    "slug": slug, "text": q.get("text"), "intent": q.get("intent"),
                    "weeks_measured": q.get("weeks_measured"),
                    "week_start": res.get("week_start"),
                    "model_ids": [r.get("model_id") for r in ok],
                }
                idx[key] = picked
                print(f"  duel {key} -> {slug} ({len(ok)} ok)", file=sys.stderr)
                break
        if picked:
            done += 1
        else:
            print(f"  no duel for {key}", file=sys.stderr)
    _save_duels_index(idx)
    print(f"done duels: {done}/{len(sel)}; stats={_stats}", file=sys.stderr)


def _clean_for_duel(text: str) -> str:
    """결투 카드용 발췌 정리 — 원문의 말은 그대로 두고 마크다운 표·링크·이모지만 걷어 낸다."""
    t = text or ""
    t = re.sub(r"\[강조 표시 (?:시작|끝)\]", " ", t)

    def link_sub(m):
        label = (m.group(1) or "").strip()
        url = m.group(2) or ""
        if re.fullmatch(r"[a-z0-9.\-]+\.[a-z]{2,}", label.lower()) or label == url:
            return ""
        return label

    t = re.sub(r"\[([^\]]{1,80})\]\((https?://[^)]+)\)", link_sub, t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"(?m)^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$", " ", t)

    def row_sub(m):
        cells = [c.strip() for c in m.group(0).strip().strip("|").split("|")]
        cells = [c for c in cells if c and not re.fullmatch(r":?-{2,}:?", c)]
        return " · ".join(cells)

    t = re.sub(r"(?m)^\s*\|.*\|\s*$", row_sub, t)
    t = re.sub(r"\*\*|__|`", "", t)
    t = re.sub(r"(?m)^\s*#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*-{3,}\s*$", " ", t)
    t = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", "", t)
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]", "", t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _duel_excerpt(text: str, limit: int = DUEL_EXCERPT) -> str:
    t = _clean_for_duel(text)
    if len(t) <= limit:
        return t
    return t[: limit - 1].rstrip() + "…"


def _duel_from_cat(cat: dict, picked: dict) -> dict | None:
    key = cat["key"]
    slug = picked["slug"]
    rp = _cache_path(f"/questions/{slug}/results", {"language": LANG})
    if not rp.exists():
        return None
    res = json.loads(rp.read_text(encoding="utf-8"))
    responses = []
    for r in res.get("responses", []):
        status = r.get("status") or "ok"
        text = r.get("response_text") or ""
        cits = r.get("citations") or []
        ents = r.get("entities") or []
        doms = [c.get("domain") for c in cits if c.get("domain")]
        ok = status == "ok" and bool(text.strip())
        responses.append({
            "model_id": r.get("model_id"),
            "status": "ok" if ok else (status or "error"),
            "excerpt": _duel_excerpt(text, DUEL_EXCERPT) if ok else "",
            "entities": [{"name": e.get("name"), "rank": e.get("rank")} for e in ents if e.get("name")],
            "entities_total": len(ents),
            "citations_total": len(cits),
            "citation_domains": doms,
            "citations": [{"domain": c.get("domain"), "url": c.get("url"), "title": c.get("title")} for c in cits[:3]],
        })
    if sum(1 for r in responses if r["status"] == "ok" and r["excerpt"]) < 2:
        return None
    rankings = cat.get("rankings") or []
    top = rankings[0] if rankings else None
    return {
        "slug": slug,
        "text": picked.get("text") or (res.get("question") or {}).get("text"),
        "intent": picked.get("intent"),
        "weeks_measured": picked.get("weeks_measured"),
        "week_start": res.get("week_start"),
        "methodology_version": res.get("methodology_version"),
        "category_key": key,
        "category_short": cat.get("short"),
        "category_group": cat.get("group"),
        "official_top": ({"name": top.get("name"), "slug": top.get("slug")} if top else None),
        "responses": responses,
    }


def build_duels(payload: dict) -> list[dict]:
    """캐시된 questions/results 로 duels[] 를 만들어 payload 에 넣는다(기존 키는 보존)."""
    idx = _load_duels_index()
    duels = []
    seen: set[str] = set()
    by_key = {c["key"]: c for c in payload.get("categories", [])}
    for key, _short, _group in SELECTED:
        cat = by_key.get(key)
        if not cat:
            continue
        p = idx.get(key)
        if not p:
            qp = _cache_path(f"/categories/{key}/questions", {"language": LANG, "limit": 50})
            if qp.exists():
                qd = json.loads(qp.read_text(encoding="utf-8"))
                q = pick_question(qd.get("questions", []), key)
                if q:
                    p = {"slug": q.get("slug"), "text": q.get("text"), "intent": q.get("intent"), "weeks_measured": q.get("weeks_measured")}
        if not p:
            continue
        d = _duel_from_cat(cat, p)
        if d and d["slug"] not in seen:
            duels.append(d)
            seen.add(d["slug"])
    payload["duels"] = duels
    return duels


def cmd_build_duels(_args):
    payload = json.loads(OUT.read_text(encoding="utf-8"))
    duels = build_duels(payload)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    n_resp = sum(sum(1 for r in d["responses"] if r["status"] == "ok") for d in duels)
    print(f"built duels into {OUT}: duels={len(duels)} ok_responses={n_resp} week={duels[0]['week_start'] if duels else None}")


# ---------------------------------------------------------------------------
# v10 주간 변동 — 직전 측정 주의 축약본을 data/prev_week.json 으로 남긴다.
# 새 측정 주를 수집해 jury_data.json 을 덮어쓰기 전에 호출해야 두 주를 비교할 수 있다.
# ---------------------------------------------------------------------------
PREV_OUT = ROOT / "data" / "prev_week.json"
EDU_KEYS = {
    "services-education-certification", "services-education-language",
    "software-education-languages", "services-education-coding",
}


def cmd_save_prev(_args):
    if not OUT.exists():
        print("save-prev: no jury_data.json — skipped")
        return
    p = json.loads(OUT.read_text(encoding="utf-8"))
    prev = {
        "week_start": p.get("week_start"),
        "methodology_version": p.get("methodology_version"),
        "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "categories": {},
        "duels": {},
    }
    for c in p.get("categories", []):
        entry = {"rankings": [[r.get("slug"), r.get("name"), r.get("rank"), r.get("score")] for r in (c.get("rankings") or [])[:15]]}
        if c.get("key") in EDU_KEYS and (c.get("matrix") or {}).get("rows"):
            mrows = []
            for row in c["matrix"]["rows"][:15]:
                cells = row.get("cells") or {}
                mrows.append([row.get("slug"), row.get("name"), row.get("rank"), row.get("total"),
                              [[mid, (cell or {}).get("trials", 0), (cell or {}).get("mentions", 0)] for mid, cell in cells.items()]])
            entry["matrix"] = mrows
        prev["categories"][c["key"]] = entry
    for d in p.get("duels", []):
        resp = {}
        for r in d.get("responses", []):
            ents = r.get("entities") or []
            top1 = next((e.get("name") for e in ents if e.get("rank") == 1), None)
            if top1 is None and ents:
                top1 = ents[0].get("name")
            resp[r.get("model_id")] = {
                "status": r.get("status"),
                "top1": top1,
                "top3": [e.get("name") for e in ents if (e.get("rank") or 99) <= 3][:3] or [e.get("name") for e in ents[:3]],
                "citations_total": r.get("citations_total", 0),
                "domains": r.get("citation_domains") or [],
            }
        prev["duels"][d.get("category_key")] = {
            "slug": d.get("slug"), "text": d.get("text"), "official_top": d.get("official_top"), "responses": resp,
        }
    PREV_OUT.write_text(json.dumps(prev, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"save-prev: {PREV_OUT.name} week_start={prev['week_start']} categories={len(prev['categories'])} duels={len(prev['duels'])}")


def _excerpt(text: str, limit: int = 180) -> str:
    t = (text or "")
    t = re.sub(r"\[강조 표시 (?:시작|끝)\]", " ", t)
    t = re.sub(r"\*\*|__|`", "", t)
    t = re.sub(r"(?m)^\s*#{1,6}\s*", "", t)
    t = re.sub(r"\[\d+\]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= limit:
        return t
    return t[: limit - 1].rstrip() + "…"


def cmd_build(_args):
    cats_raw = api_get("/categories", {"limit": 1000})
    models_raw = api_get("/models", {})
    runs_raw = api_get("/runs", {"weeks": 6})

    models = models_raw.get("models", [])
    surfaces = [{
        "model_id": m["model_id"],
        "name": m["name"],
        "provider": m.get("provider"),
        "weight": m.get("weight"),
        "collection": m.get("collection"),
        "web_search": m.get("web_search"),
        "group": surface_group(m),
        "short": shorten_model(m["name"], m.get("provider", ""), m["model_id"]),
    } for m in models]

    cat_index = {c["key"]: c for c in cats_raw.get("categories", [])}

    latest_run = None
    for r in runs_raw.get("runs", []):
        if r.get("scope") == "national" and r.get("status") == "completed" and (r.get("language") in ("ko", None)):
            if latest_run is None or r["week_start"] > latest_run["week_start"]:
                latest_run = r
            elif r["week_start"] == latest_run["week_start"] and (r.get("questions_total") or 0) > (latest_run.get("questions_total") or 0):
                # 같은 측정 주에 완료된 실행이 여러 개면 전체 문항을 돈 실행(가장 큰 questions_total)을 대표 수집으로 남긴다
                latest_run = r

    out_cats = []
    week_start = None
    for key, short, group in SELECTED:
        ci = cat_index.get(key, {})
        matrix = api_get(f"/categories/{key}/matrix", {"limit": 15})
        rankings = api_get(f"/categories/{key}/rankings", {"limit": 15})

        if week_start is None:
            week_start = rankings.get("week_start") or (matrix.get("window") or {}).get("to_week")

        m_surfaces = matrix.get("surfaces", [])
        mat_rows = []
        for row in matrix.get("rows", []):
            cells = {c["model_id"]: {"trials": c.get("trials", 0), "mentions": c.get("mentions", 0)} for c in row.get("cells", [])}
            mat_rows.append({
                "id": row.get("id"),
                "slug": row.get("slug"),
                "name": row.get("name"),
                "rank": row.get("rank"),
                "cells": cells,
                "total": row.get("total"),
            })

        rank_rows = [{
            "id": r.get("id"),
            "slug": r.get("slug"),
            "name": r.get("name"),
            "rank": r.get("rank"),
            "previous_rank": r.get("previous_rank"),
            "score": r.get("score"),
        } for r in rankings.get("rankings", [])]

        # 질문 + 원문 응답·인용 출처 (상위 10개만)
        questions_out = []
        witness = None
        q_data_path = _cache_path(f"/categories/{key}/questions", {"language": LANG, "limit": 3})
        if q_data_path.exists():
            q_data = json.loads(q_data_path.read_text(encoding="utf-8"))
            for q in q_data.get("questions", []):
                questions_out.append({
                    "slug": q.get("slug"), "text": q.get("text"), "intent": q.get("intent"),
                    "topic": q.get("topic"), "status": q.get("status"),
                    "weeks_measured": q.get("weeks_measured"),
                    "gate": q.get("gate"),
                })
            q = pick_question(q_data.get("questions", []), key)
            if q:
                rp = _cache_path(f"/questions/{q['slug']}/results", {"language": LANG})
                if rp.exists():
                    res = json.loads(rp.read_text(encoding="utf-8"))
                    dom_count: dict[str, int] = {}
                    responses = []
                    for r in res.get("responses", []):
                        cits = r.get("citations") or []
                        for c in cits:
                            dom = c.get("domain")
                            if dom:
                                dom_count[dom] = dom_count.get(dom, 0) + 1
                        responses.append({
                            "model_id": r.get("model_id"),
                            "status": r.get("status"),
                            "excerpt": _excerpt(r.get("response_text"), 180),
                            "entities": [{"name": e.get("name"), "rank": e.get("rank")} for e in (r.get("entities") or [])],
                            "citations": [{"domain": c.get("domain"), "url": c.get("url"), "title": c.get("title")} for c in cits[:4]],
                        })
                    top_domains = [{"domain": d, "count": n} for d, n in sorted(dom_count.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
                    witness = {
                        "question": {"slug": q.get("slug"), "text": q.get("text"), "intent": q.get("intent"), "weeks_measured": q.get("weeks_measured")},
                        "week_start": res.get("week_start"),
                        "methodology_version": res.get("methodology_version"),
                        "responses": responses,
                        "top_domains": top_domains,
                    }

        out_cats.append({
            "key": key,
            "short": short,
            "group": group,
            "name": ci.get("name_ko") or rankings.get("category", {}).get("name_ko") or key,
            "name_en": ci.get("name_en") or rankings.get("category", {}).get("name_en"),
            "level": ci.get("level"),
            "parent_key": ci.get("parent_key"),
            "brands": ci.get("brands"),
            "questions_count": ci.get("questions"),
            "rankings": rank_rows,
            "matrix": {
                "surfaces": m_surfaces,
                "rows": mat_rows,
                "window": matrix.get("window"),
                "total": rankings.get("total"),
            },
            "questions": questions_out,
            "witness": witness,
        })

    surfaces_out = [{k: s[k] for k in ("model_id", "name", "short", "provider", "weight", "collection", "web_search", "group")} for s in surfaces]

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "GenRank.com",
        "source_url": "https://www.genrank.com/ko-kr",
        "attribution": "Source: GenRank.com",
        "week_start": week_start,
        "previous_week": None,
        "methodology_version": None,
        "surfaces": surfaces_out,
        "retired_models": [r.get("name") for r in models_raw.get("retired", [])],
        "latest_run": {k: latest_run.get(k) for k in ("week_start", "status", "questions_total", "questions_completed", "completed_at")} if latest_run else None,
        "categories": out_cats,
    }
    build_duels(payload)

    # previous_week / methodology_version from the first rankings cache
    if SELECTED:
        rp = _cache_path(f"/categories/{SELECTED[0][0]}/rankings", {"language": LANG, "limit": 15})
        if rp.exists():
            r0 = json.loads(rp.read_text(encoding="utf-8"))
            payload["previous_week"] = r0.get("previous_week")
            payload["methodology_version"] = r0.get("methodology_version")

    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    n_brands = sum(len(c["rankings"]) for c in out_cats)
    n_matrix = sum(len(c["matrix"]["rows"]) for c in out_cats)
    n_wit = sum(1 for c in out_cats if c.get("witness"))
    print(f"built {OUT}: categories={len(out_cats)} ranking_rows={n_brands} matrix_rows={n_matrix} witness={n_wit} week={week_start} gen={payload['generated_at']}")


def shorten_model(name: str, provider: str, mid: str) -> str:
    n = (name or "").strip()
    low = n.lower()
    if "naver" in (provider or "").lower() or "naver" in low:
        if "briefing" in low or "overview" in low:
            return "네이버 브리핑"
        if "tab" in low or "mode" in low:
            return "네이버 AI탭"
        return "네이버 AI"
    if "claude" in low or "anthropic" in low:
        return "Claude"
    if "gemini" in low:
        return "Gemini"
    if "gpt" in low or "openai" in low:
        return n.replace("ChatGPT", "GPT")
    if "overview" in low or "aio" in low:
        return "구글 AI 요약"
    if "copilot" in low:
        return "Copilot"
    if "grok" in low:
        return "Grok"
    return n or mid


def main():
    ap = argparse.ArgumentParser(description="GenRank API v2 collector for AI Jury Verdict")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("discover")
    p = sub.add_parser("fetch-cats")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--count", type=int, default=30)
    sub.add_parser("fetch-witness")
    pd = sub.add_parser("fetch-duels")
    pd.add_argument("--start", type=int, default=0)
    pd.add_argument("--count", type=int, default=30)
    sub.add_parser("build-duels")
    sub.add_parser("save-prev")
    sub.add_parser("build")
    args = ap.parse_args()
    {"discover": cmd_discover, "fetch-cats": cmd_fetch_cats, "fetch-witness": cmd_fetch_witness,
     "fetch-duels": cmd_fetch_duels, "build-duels": cmd_build_duels, "save-prev": cmd_save_prev,
     "build": cmd_build}[args.cmd](args)


if __name__ == "__main__":
    main()
