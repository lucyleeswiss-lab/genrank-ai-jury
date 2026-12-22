#!/usr/bin/env python3
"""정적 페이지 생성기 — 「AI 취향 블라인드 월드컵 (AI Taste Blind World Cup)」 v7

data/jury_data.json(GenRank.com API v2 주간 스냅샷, 측정 주 2026-12-20)만으로
JavaScript 없이 열리는 정적 HTML 페이지를 만든다.

  - g/{question slug}/index.html : 결투 질문 60곳 — 질문 1개 × 6개 AI 답변 발췌·추천 브랜드 Top 3·인용 출처 비교 + 블라인드 대결 링크
  - m/{model slug}/index.html    : AI 6곳 — 그 AI가 어떤 질문에 어떻게 답했는지 · 자주 1순위로 뽑은 브랜드 · 인용 도메인 · 공식 1위 일치율
  - c/{category key}/index.html  : 카테고리 60곳 — 공식 순위 Top 15, 주간 급변, (원문 응답 주제 10곳은) 출처 독립성 요약
  - q/{question slug}/index.html : 원문 응답이 공개된 질문 10곳 — 6개 AI 인용 출처 감사 요약 (v6 유지)
  - d/{domain}/index.html        : 도메인 X-Ray 21곳 (v6 유지)
  - sitemap.xml, robots.txt, .nojekyll
  - index.html 의 <!-- STATIC_INDEX_START --> ~ <!-- STATIC_INDEX_END --> 사이에 정적 페이지 색인을 갱신

실행:
    python3 scripts/build_static_pages.py
"""
from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "jury_data.json"
SITE = "https://lucyleeswiss-lab.github.io/genrank-ai-jury"
GR = "https://www.genrank.com/ko-kr"
BRAND = "AI 취향 블라인드 월드컵"
TAGLINE = "이름을 가린 두 AI의 답변, 당신의 취향은 어느 쪽?"

ANOM = 5
BIG = 10
SINGLE_AI_SHARE = 0.6


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def cat_url(key: str) -> str:
    return f"{GR}/c/{key}"


def q_url(slug: str) -> str:
    return f"{GR}/q/{slug}"


def e_url(slug: str) -> str:
    return f"{GR}/e/{quote(str(slug), safe='')}"


def load() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 브랜드명 정규화 비교 (assets/app.js 와 같은 규칙)
# ---------------------------------------------------------------------------
def norm_brand(s) -> str:
    import re
    t = str(s if s is not None else "").lower()
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)
    t = re.sub(r"[^0-9a-z가-힣]+", "", t)
    for w in ("주식회사", "브랜드", "brand"):
        t = t.replace(w, "")
    return t


def brand_match(a, b) -> bool:
    na, nb = norm_brand(a), norm_brand(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    if len(na) >= 3 and len(nb) >= 3 and (na in nb or nb in na):
        return True
    return False


def display_name(s: dict) -> str:
    return s.get("short") if s.get("collection") == "serp" else s.get("name")


def model_slug(s: dict) -> str:
    return str(s.get("model_id", "")).split("/")[-1]


def surface_list(data: dict) -> list[dict]:
    return data.get("surfaces") or []


# ---------------------------------------------------------------------------
# v6 유지: 출처 독립성 지수 · 도메인 레버리지 · 주간 급변
# ---------------------------------------------------------------------------
def is_audited(cat: dict) -> bool:
    w = cat.get("witness") or {}
    rs = w.get("responses") or []
    return any(r and r.get("status") == "ok" and r.get("excerpt") for r in rs)


def build_echo(cat: dict, surfaces: list[dict]) -> dict:
    w = cat.get("witness") or {}
    by_model = {r.get("model_id"): r for r in (w.get("responses") or []) if r}
    inst = []
    per_model = {}
    per_model_ents = {}
    for s in surfaces:
        r = by_model.get(s["model_id"])
        if not r or r.get("status") != "ok":
            continue
        seen = set()
        per_model[s["model_id"]] = []
        per_model_ents[s["model_id"]] = [e.get("name") for e in (r.get("entities") or []) if e and e.get("name")]
        for c in r.get("citations") or []:
            dom = (c.get("domain") or "").strip()
            url = c.get("url") or dom
            if not dom or url in seen:
                continue
            seen.add(url)
            x = {"model": s["model_id"], "domain": dom, "url": url, "title": c.get("title") or dom}
            inst.append(x)
            per_model[s["model_id"]].append(x)
    total = len(inst)
    dm = {}
    for x in inst:
        d = dm.setdefault(x["domain"], {"domain": x["domain"], "count": 0, "ais": set(), "urls": [], "titles": [], "per_ai": {}, "entities": set()})
        d["count"] += 1
        d["ais"].add(x["model"])
        d["urls"].append(x["url"])
        d["titles"].append(x["title"])
        d["per_ai"][x["model"]] = d["per_ai"].get(x["model"], 0) + 1
        for n in per_model_ents.get(x["model"], []):
            d["entities"].add(n)
    domains = sorted(dm.values(), key=lambda a: (-a["count"], -len(a["ais"]), a["domain"]))
    if not total or not domains:
        return {"empty": True, "total": 0, "domains": [], "distinct": 0}
    top = domains[0]
    top_share = top["count"] / total
    ind = round(100 * (1 - top_share))
    shared_cnt = sum(d["count"] for d in domains if len(d["ais"]) >= 2)
    shared_dom = sum(1 for d in domains if len(d["ais"]) >= 2)
    if ind >= 78:
        level, cls = "독립 출처 교차검증 우수", "good"
    elif ind >= 68:
        level, cls = "일부 쏠림 — 원문 확인 권장", "mid"
    else:
        level, cls = "특정 도메인 쏠림 — 에코 주의", "bad"
    per_ai = []
    for s in surfaces:
        r = by_model.get(s["model_id"])
        ok = bool(r and r.get("status") == "ok" and r.get("excerpt"))
        mi = per_model.get(s["model_id"], [])
        lc = {}
        for x in mi:
            lc[x["domain"]] = lc.get(x["domain"], 0) + 1
        my_doms = sorted(lc, key=lambda d: -lc[d])
        top_dom = my_doms[0] if my_doms else None
        top_cnt = lc[top_dom] if top_dom else 0
        conc = (top_cnt / len(mi)) if mi else 0
        if not mi:
            flag, fcls = "인용 출처 없음", "muted"
        elif conc >= 0.999 and len(mi) >= 2:
            flag, fcls = f"단일 도메인 집중 — {top_dom} {top_cnt}건", "warn"
        elif conc >= 0.75 and len(mi) >= 2:
            flag, fcls = f"한 도메인에 집중 ({round(conc * 100)}%)", "warn"
        elif len(my_doms) == 1:
            flag, fcls = f"단일 출처 — {top_dom}", "muted"
        else:
            flag, fcls = "여러 출처로 분산", "ok"
        per_ai.append({
            "surface": s, "ok": ok, "excerpt": (r or {}).get("excerpt") or "",
            "count": len(mi), "unique": len(my_doms), "top": top_dom, "topcnt": top_cnt,
            "flag": flag, "fcls": fcls, "citations": (r or {}).get("citations") or [],
            "entities": (r or {}).get("entities") or [],
        })
    return {
        "empty": False, "total": total, "distinct": len(domains), "domains": domains,
        "top": top["domain"], "topcnt": top["count"], "topshare": top_share,
        "ind": ind, "level": level, "cls": cls,
        "shared_dom": shared_dom, "shared_cnt": shared_cnt, "shared_share": shared_cnt / total,
        "single_share": (total - shared_cnt) / total, "per_ai": per_ai,
    }


def anomalies_for(cat: dict, surfaces: list[dict]) -> list[dict]:
    rk = {r["id"]: r for r in (cat.get("rankings") or [])}
    out = []
    for row in (cat.get("matrix") or {}).get("rows") or []:
        r = rk.get(row["id"])
        official = row.get("rank") if row.get("rank") is not None else (r or {}).get("rank")
        prev = (r or {}).get("previous_rank")
        if prev is None or official is None:
            continue
        delta = prev - official
        if abs(delta) < ANOM:
            continue
        mentions = 0
        top_s = None
        top_m = 0
        for s in surfaces:
            m = ((row.get("cells") or {}).get(s["model_id"]) or {}).get("mentions", 0)
            mentions += m
            if m > top_m:
                top_m, top_s = m, s
        share = (top_m / mentions) if mentions else 0
        sigs = []
        if abs(delta) >= BIG:
            sigs.append(f"대폭 급변 {'▲' if delta > 0 else '▼'}{abs(delta)}위")
        if delta > 0 and prev > 15 and official <= 15:
            sigs.append(f"전주 {prev}위(15위 밖) → 이번 주 {official}위 진입")
        if mentions >= 2 and share >= SINGLE_AI_SHARE:
            sigs.append(f"단일 AI 쏠림 — {top_s['short']} {top_m}/{mentions}건 ({round(share * 100)}%)")
        out.append({"name": row.get("name"), "slug": row.get("slug"), "prev": prev, "official": official,
                    "delta": delta, "mentions": mentions, "sigs": sigs})
    return out


def domain_stats(data: dict, surfaces: list[dict], echoes: dict) -> dict:
    aud = [c for c in data["categories"] if c["key"] in echoes]
    dmap = {}
    total_citations = 0
    for c in aud:
        e = echoes[c["key"]]
        total_citations += e["total"]
        for d in e["domains"]:
            x = dmap.setdefault(d["domain"], {"domain": d["domain"], "count": 0, "cats": [], "ais": set(), "entities": set(), "per_cat": {}})
            x["count"] += d["count"]
            x["cats"].append(c["key"])
            x["ais"] |= d["ais"]
            x["entities"] |= d["entities"]
            x["per_cat"][c["key"]] = {"count": d["count"]}
    doms = list(dmap.values())
    if not doms:
        return {"list": [], "aud": len(aud), "total_citations": total_citations}
    max_count = max(x["count"] for x in doms)
    max_brands = max(len(x["entities"]) for x in doms)
    for x in doms:
        x["leverage"] = round(35 * x["count"] / max_count + 25 * len(x["cats"]) / max(len(aud), 1)
                              + 20 * len(x["ais"]) / max(len(surfaces), 1) + 20 * len(x["entities"]) / max_brands)
    doms.sort(key=lambda x: (-x["leverage"], -x["count"], x["domain"]))
    for x in doms:
        rows = []
        for c in aud:
            e = echoes[c["key"]]
            if not any(d["domain"] == x["domain"] for d in e["domains"]):
                continue
            cur = [d for d in e["domains"] if d["domain"] == x["domain"]][0]
            rem = [d for d in e["domains"] if d["domain"] != x["domain"]]
            total2 = sum(d["count"] for d in rem)
            top2 = rem[0] if rem else None
            without = round(100 * (1 - top2["count"] / total2)) if (total2 and top2) else 0
            rows.append({"cat": c, "echo": e, "removed": cur["count"], "share": cur["count"] / e["total"],
                         "base": e["ind"], "without": without, "delta": without - e["ind"],
                         "new_top": top2["domain"] if top2 else None,
                         "new_top_count": top2["count"] if top2 else 0,
                         "new_top_share": (top2["count"] / total2) if (total2 and top2) else 0})
        rows.sort(key=lambda r: (-r["delta"], -r["removed"], r["cat"]["short"]))
        x["effect"] = rows
        x["mean_delta"] = (sum(r["delta"] for r in rows) / len(rows)) if rows else 0
    return {"list": doms, "aud": len(aud), "total_citations": total_citations}


def level_of(ind: int) -> str:
    if ind >= 78:
        return "독립 출처 교차검증 우수"
    if ind >= 68:
        return "일부 쏠림 — 원문 확인 권장"
    return "특정 도메인 쏠림 — 에코 주의"


# ---------------------------------------------------------------------------
# 공통 셸
# ---------------------------------------------------------------------------
PAGE_CSS = """
:root{--cream:#f4ecda;--paper:#fdf9ef;--ink:#14213d;--ink2:#2d3a5c;--ink3:#5a6684;--gold:#b98f2e;--gold2:#e2c26d;--gold3:#f3e2ad;--line:#d7c9a8;--red:#9d3026;--ok:#1f6f43;--serif:"Noto Serif KR","Noto Serif CJK KR",Georgia,serif;--sans:"Noto Sans KR","Noto Sans CJK KR",system-ui,sans-serif}
*{box-sizing:border-box}body{margin:0;background:var(--cream);color:var(--ink);font-family:var(--sans);line-height:1.62;word-break:keep-all;overflow-wrap:anywhere}
a{color:var(--ink);text-decoration-color:var(--gold);text-underline-offset:3px}
.wrap{max-width:940px;margin:0 auto;padding:0 18px}
header.bar{background:#14213d;color:#f6edd8;border-bottom:2px solid var(--gold)}
header.bar .wrap{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:12px 18px;flex-wrap:wrap}
header.bar b{font-family:var(--serif)}header.bar a{color:var(--gold2);font-size:.82rem;font-weight:700}
main{padding:26px 0 36px}
.kicker{margin:0 0 4px;font-size:.72rem;font-weight:800;letter-spacing:.12em;color:var(--gold);text-transform:uppercase}
h1{font-family:var(--serif);font-weight:900;font-size:clamp(1.7rem,4vw,2.5rem);line-height:1.15;margin:0 0 8px;letter-spacing:-.01em}
h2{font-family:var(--serif);font-size:1.25rem;margin:28px 0 8px;border-top:2px solid var(--ink);padding-top:14px}
h3{font-family:var(--serif);font-size:1.02rem;margin:18px 0 6px}
p{margin:0 0 10px;color:var(--ink2);font-size:.92rem}
.lede{max-width:54rem}
.scoreline{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;margin:12px 0;padding:14px 0;border-top:3px double var(--ink);border-bottom:1px solid var(--line)}
.score{font-family:var(--serif);font-weight:900;font-size:3.4rem;line-height:1}
.score small{font-family:var(--sans);font-size:.8rem;color:var(--ink3);font-weight:700;margin-left:3px}
.pill{font-size:.76rem;font-weight:900;border:1px solid var(--line);padding:2px 9px;border-radius:2px;display:inline-block}
.pill.good{color:var(--ok);border-color:#a9d9bd;background:#eef8f1}.pill.mid{color:#7a5c10;border-color:var(--gold2);background:#f8eed4}.pill.bad{color:var(--red);border-color:#e3b6ad;background:#fbeae5}
.metrics{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:.82rem;color:var(--ink2);margin:6px 0 12px}
.metrics b{font-family:var(--serif);color:var(--ink)}
table{width:100%;border-collapse:collapse;font-size:.86rem;margin:8px 0 14px}
th,td{text-align:left;padding:7px 6px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:.7rem;letter-spacing:.05em;color:var(--ink3);font-weight:800;border-bottom:1px solid var(--ink)}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.up{color:var(--ok);font-weight:800}.down{color:var(--red);font-weight:800}
.list{list-style:none;margin:0;padding:0}
.list li{padding:6px 0;border-bottom:1px solid var(--line);font-size:.86rem}
.muted{color:var(--ink3);font-size:.8rem}
.links{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:.82rem;margin:8px 0}
.links a{font-weight:700}
.cta{border:2px solid var(--ink);background:var(--paper);border-radius:4px;padding:12px 14px;margin:14px 0;box-shadow:4px 4px 0 rgba(20,33,61,.10)}
.cta a{font-family:var(--serif);font-size:1.02rem}
.box{border-top:2px solid var(--ink);border-bottom:1px solid var(--line);padding:14px 0;margin:14px 0}
.resp{border-bottom:1px solid var(--line);padding:12px 0}
.resp h4{margin:0 0 4px;font-family:var(--serif);font-size:.98rem}
.resp h4 span{font-family:var(--sans);font-weight:700;font-size:.7rem;color:var(--ink3);margin-left:6px}
.resp blockquote{margin:0 0 6px;font-size:.88rem;color:var(--ink2);line-height:1.68}
.brands{list-style:none;display:flex;flex-wrap:wrap;gap:5px;margin:4px 0 8px;padding:0}
.brands li{font-size:.76rem;font-weight:700;border:1px solid var(--line);background:#fffdf6;border-radius:999px;padding:2px 10px}
.brands li.one{border-color:var(--gold);background:#fff4d6}
.brands li i{font-style:normal;color:var(--gold);margin-right:4px;font-weight:900}
.cits{list-style:none;margin:0;padding:0}
.cits li{font-size:.74rem;padding:2px 0;color:var(--ink3)}
.cits a{color:var(--ink2)}
.match{color:var(--ok);font-weight:700}.dev{color:#7a5c10;font-weight:700}
footer{border-top:2px solid var(--gold);background:#101b33;color:#d9d0b8;font-size:.78rem;padding:18px 0 26px}
footer b{color:var(--gold2)}footer a{color:var(--gold2)}
@media(max-width:640px){.score{font-size:2.6rem}th:nth-child(2),td:nth-child(2){display:none}}
"""


def page(title: str, desc: str, canonical: str, body: str, og_title: str | None = None,
         og_desc: str | None = None, og_image: str | None = None) -> str:
    og_title = og_title or title
    og_desc = og_desc or desc
    og_image = og_image or f"{SITE}/assets/og-image.png"
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{esc(BRAND)}">
<meta property="og:title" content="{esc(og_title)}">
<meta property="og:description" content="{esc(og_desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(og_title)}">
<meta name="twitter:description" content="{esc(og_desc)}">
<meta name="twitter:image" content="{esc(og_image)}">
<style>{PAGE_CSS}</style>
</head>
<body>
<header class="bar"><div class="wrap"><b>{esc(BRAND)} · {esc(TAGLINE)}</b><span><a href="{SITE}/">월드컵 게임 하러 가기</a> · 측정 주 2026-12-20 · 출처: GenRank.com</span></div></header>
<main><div class="wrap">{body}</div></main>
<footer><div class="wrap">
<p><b>출처: GenRank.com</b> — <a href="{GR}">genrank.com</a> 주간 인덱스 API v2 · 측정 주 2026-12-20 · 방법론 7.2 · 전주 2026-12-13</p>
<p>이 페이지의 질문·AI 응답 발췌·추천 브랜드·인용 출처는 GenRank.com이 측정·공개한 값이며, 출처 독립성 지수·주간 급변·공식 1위 일치율 같은 지표는 이 앱이 공개 데이터로 재계산한 값으로 GenRank.com의 공식 판정이 아닙니다.</p>
</div></footer>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# c/ 카테고리
# ---------------------------------------------------------------------------
def category_page(cat: dict, surfaces: list[dict], echo: dict | None, anomalies: list[dict]) -> str:
    key = cat["key"]
    title = f"{cat['short']} — AI 추천 브랜드 순위·주간 급변·인용 출처 | {BRAND}"
    if echo and not echo.get("empty"):
        desc = (f"{cat['short']} GenRank.com 주간 순위(측정 주 2026-12-20) 상위 15개 브랜드와 주간 급변 {len(anomalies)}건. "
                f"출처 독립성 지수 {echo['ind']}/100 — {echo['level']}. 6개 AI 인용 {echo['total']}건, 최다 {echo['top']} {round(echo['topshare'] * 100)}%.")
    else:
        desc = (f"{cat['short']} GenRank.com 주간 순위(측정 주 2026-12-20) 상위 15개 브랜드와 전주 대비 ±5위 이상 급변 {len(anomalies)}건. "
                f"6개 AI 언급·순위 데이터, 측정 주·출처 표기. AI 취향 블라인드 월드컵.")
    body = []
    body.append('<p class="kicker">GENRANK.COM 주간 인덱스 · 카테고리 · 측정 주 2026-12-20 · 출처: GenRank.com</p>')
    body.append(f"<h1>{esc(cat['short'])} — AI가 추천한 브랜드 순위와 주간 급변</h1>")
    body.append(f'<p class="lede">{esc(cat["name"])} 카테고리(분류 {esc(cat["group"])})의 GenRank.com 주간 인덱스입니다. 질문 {cat["questions_count"]}개의 점수를 합산한 지수이며 브랜드 {cat["brands"]}개가 순위에 올랐습니다. 측정 주 2026-12-20 · 방법론 7.2 · 전주 2026-12-13.</p>')
    body.append(f'<p class="links"><a href="{esc(cat_url(key))}">GenRank.com에서 “{esc(cat["short"])}” 순위 원본 보기 ↗</a>'
                f'<a href="../../index.html">AI 취향 블라인드 월드컵 게임 →</a></p>')

    if echo and not echo.get("empty"):
        w = cat.get("witness") or {}
        q = w.get("question") or {}
        body.append('<section class="box">')
        body.append('<p class="kicker">출처 에코 감사 — 인용 출처 독립성</p>')
        body.append(f'<div class="scoreline"><span class="score">{echo["ind"]}<small>/100</small></span><span class="pill {echo["cls"]}">{esc(echo["level"])}</span></div>')
        body.append(f'<p>질문 “{esc(q.get("text"))}”에 대한 6개 AI 원문 응답의 인용 출처를 도메인 단위로 집계했습니다. '
                    f'총 인용 <b>{echo["total"]}건</b> · 도메인 <b>{echo["distinct"]}개</b> · 최다 인용 <b>{esc(echo["top"])}</b> {echo["topcnt"]}건({round(echo["topshare"] * 100, 1)}%) · '
                    f'교차 인용 출처 {round(echo["shared_share"] * 100, 1)}% · 단독 AI 전용 출처 {round(echo["single_share"] * 100, 1)}%.</p>')
        body.append('<h3>도메인 분포 상위 5곳</h3><ul class="list">')
        for d in echo["domains"][:5]:
            body.append(f'<li><b>{esc(d["domain"])}</b> — {d["count"]}건 ({round(d["count"] / echo["total"] * 100, 1)}%) · AI {len(d["ais"])}명 인용</li>')
        body.append('</ul>')
        body.append(f'<p class="links"><a href="../../g/{esc(q.get("slug"))}/">이 질문의 블라인드 대결 페이지 (6개 AI 답변 비교) →</a>'
                    f'<a href="../../q/{esc(q.get("slug"))}/">인용 출처 감사 페이지 →</a>'
                    f'<a href="{esc(q_url(q.get("slug")))}">GenRank.com 질문 원본 보기 ↗</a></p>')
        body.append('</section>')
    else:
        body.append('<section class="box"><p class="kicker">출처 에코 감사 안내</p>'
                    '<p>이 카테고리는 6개 AI의 원문 응답·인용 출처가 공개되지 않아 출처 감사(출처 독립성 지수)는 <b>인기 주제 10곳</b>에서만 제공됩니다. '
                    '이 페이지에서는 공식 순위 Top 15와 주간 급변 이상치를 보여 줍니다.</p></section>')

    body.append(f"<h2>GenRank.com 공식 순위 Top 15 — {esc(cat['short'])}</h2>")
    body.append('<p class="muted">공식 순위(previous_rank → rank)와 점수. 브랜드 이름은 GenRank.com의 해당 브랜드 페이지로 연결됩니다.</p>')
    body.append('<table><thead><tr><th>순위</th><th>전주</th><th>브랜드</th><th class="num">점수</th></tr></thead><tbody>')
    for r in (cat.get("rankings") or [])[:15]:
        prev = r.get("previous_rank")
        delta = (prev - r["rank"]) if prev is not None else None
        dcls = "up" if (delta or 0) > 0 else ("down" if (delta or 0) < 0 else "")
        dtxt = ""
        if delta is not None and delta != 0:
            dtxt = f' <span class="{dcls}">{"▲" if delta > 0 else "▼"}{abs(delta)}</span>'
        body.append(f'<tr><td class="num"><b>{r["rank"]}</b></td><td class="num">{"" if prev is None else prev}{dtxt}</td>'
                    f'<td><a href="{esc(e_url(r["slug"]))}">{esc(r["name"])} ↗</a></td><td class="num">{r["score"]:.1f}</td></tr>')
    body.append('</tbody></table>')

    body.append(f"<h2>주간 급변 — 전주(2026-12-13) → 이번 주(2026-12-20) ±{ANOM}위 이상 {len(anomalies)}건</h2>")
    if anomalies:
        body.append('<table><thead><tr><th>브랜드</th><th class="num">전주→이번 주</th><th>변동</th><th>의심 신호</th></tr></thead><tbody>')
        for a in sorted(anomalies, key=lambda x: -x["delta"]):
            cls = "up" if a["delta"] > 0 else "down"
            name = f'<a href="{esc(e_url(a["slug"]))}">{esc(a["name"])} ↗</a>' if a.get("slug") else esc(a["name"])
            sig = " · ".join(esc(s) for s in a["sigs"]) or "순위 변동만 관찰"
            body.append(f'<tr><td>{name}</td><td class="num">{a["prev"]}→{a["official"]}</td>'
                        f'<td class="{cls}">{"▲" if a["delta"] > 0 else "▼"}{abs(a["delta"])}</td><td class="muted">{sig}</td></tr>')
        body.append('</tbody></table>')
    else:
        body.append(f'<p class="muted">이 카테고리에는 전주 대비 ±{ANOM}위 이상 변동이 없습니다.</p>')
    body.append(f'<p class="links"><a href="{esc(cat_url(key))}">GenRank.com “{esc(cat["short"])}” 원본 보기 ↗</a>'
                f'<a href="../../index.html">AI 취향 블라인드 월드컵 게임 →</a></p>')
    canonical = f"{SITE}/c/{key}/"
    return page(title, desc, canonical, "".join(body), og_desc=desc)


# ---------------------------------------------------------------------------
# q/ 질문 (v6 인용 감사 — 10곳 유지)
# ---------------------------------------------------------------------------
def question_page(cat: dict, surfaces: list[dict], echo: dict, dom_pages: set | None = None) -> str:
    key = cat["key"]
    w = cat.get("witness") or {}
    q = w.get("question") or {}
    slug = q.get("slug")
    title = f'질문 “{q.get("text")}” — AI 6곳 인용 출처 감사 | {BRAND}'
    desc = (f'{cat["short"]} 질문 “{q.get("text")}”에 대한 6개 AI 원문 응답과 인용 출처(측정 주 2026-12-20). '
            f'출처 독립성 지수 {echo["ind"]}/100 — {echo["level"]}. 인용 {echo["total"]}건 · 도메인 {echo["distinct"]}개 · 최다 {echo["top"]} {round(echo["topshare"] * 100, 1)}%.')
    body = []
    body.append('<p class="kicker">GENRANK.COM 질문 · AI 6곳 원문 응답·인용 출처 · 측정 주 2026-12-20 · 출처: GenRank.com</p>')
    body.append(f'<h1>“{esc(q.get("text"))}”</h1>')
    body.append(f'<p class="lede">{esc(cat["short"])} 카테고리 질문입니다. 6개 AI의 실제 원문 응답 발췌(최대 180자)와 인용 링크를 보여 주고, '
                f'그 인용 출처를 도메인 단위로 집계해 <b>출처 독립성 지수</b>를 계산했습니다.</p>')
    body.append(f'<p class="links"><a href="../../g/{esc(slug)}/">이 질문 블라인드 대결 페이지 (6개 AI 답변 비교) →</a>'
                f'<a href="{esc(q_url(slug))}">GenRank.com 질문 원본 보기 ↗</a>'
                f'<a href="{esc(cat_url(key))}">GenRank.com “{esc(cat["short"])}” 카테고리 원본 ↗</a>'
                f'<a href="../../c/{esc(key)}/index.html">카테고리 정적 페이지 →</a>'
                f'<a href="../../index.html">월드컵 게임 →</a></p>')
    body.append('<section class="box">')
    body.append('<p class="kicker">출처 독립성 지수 · 출처 에코 감사</p>')
    body.append(f'<div class="scoreline"><span class="score">{echo["ind"]}<small>/100</small></span><span class="pill {echo["cls"]}">{esc(echo["level"])}</span></div>')
    body.append(f'<div class="metrics"><span>총 인용 <b>{echo["total"]}건</b></span><span>도메인 <b>{echo["distinct"]}개</b></span>'
                f'<span>최다 인용 <b>{esc(echo["top"])}</b> {echo["topcnt"]}건 ({round(echo["topshare"] * 100, 1)}%)</span>'
                f'<span>교차 인용 출처 <b>{round(echo["shared_share"] * 100, 1)}%</b></span><span>단독 AI 전용 <b>{round(echo["single_share"] * 100, 1)}%</b></span></div>')
    body.append('<p>출처 독립성 지수 = 100 × (1 − 최다 인용 도메인 점유율). 78 이상 ‘독립 출처 교차검증 우수’, 68~77 ‘일부 쏠림 — 원문 확인 권장’, 67 이하 ‘특정 도메인 쏠림 — 에코 주의’.</p>')
    body.append('</section>')
    body.append('<h2>도메인 분포 — 인용 도메인별 건수</h2><ul class="list">')
    for i, d in enumerate(echo["domains"], 1):
        ais = ", ".join(s["short"] for s in surfaces if s["model_id"] in d["ais"])
        dname = f'<a href="../../d/{esc(d["domain"])}/">{esc(d["domain"])}</a>' if (dom_pages and d["domain"] in dom_pages) else f'<b>{esc(d["domain"])}</b>'
        body.append(f'<li>{i}. {dname} — {d["count"]}건 ({round(d["count"] / echo["total"] * 100, 1)}%) · {esc(ais)}</li>')
    body.append('</ul>')
    body.append('<h2>AI별 인용 감사</h2><table><thead><tr><th>AI</th><th class="num">인용</th><th class="num">도메인</th><th>최다 도메인</th><th>판정</th></tr></thead><tbody>')
    for a in echo["per_ai"]:
        s = a["surface"]
        body.append(f'<tr><td>{esc(s["name"])}</td><td class="num">{a["count"]}</td><td class="num">{a["unique"]}</td>'
                    f'<td>{esc(a["top"] or "-")}</td><td class="muted">{esc(a["flag"])}</td></tr>')
    body.append('</tbody></table>')
    body.append('<h2>6개 AI 원문 응답 발췌와 인용 출처</h2>')
    for a in echo["per_ai"]:
        s = a["surface"]
        if not a["ok"]:
            body.append(f'<div class="resp"><h4>{esc(s["name"])} <span>{esc(s.get("provider") or "")}</span></h4><p class="muted">이 질문에 응답이 없습니다.</p></div>')
            continue
        cits = []
        seen = set()
        for c in a["citations"]:
            url = c.get("url") or ""
            if not url or url in seen:
                continue
            seen.add(url)
            cits.append(f'<li><a href="{esc(url)}">{esc(c.get("domain") or url)}</a> — {esc(c.get("title") or "")}</li>')
        body.append(f'<div class="resp"><h4>{esc(s["name"])} <span>{esc(s.get("provider") or "")} · 인용 {a["count"]}건 · 도메인 {a["unique"]}개 · {esc(a["flag"])}</span></h4>'
                    f'<blockquote>“{esc(a["excerpt"])}”</blockquote><ul class="cits">{"".join(cits) or "<li>인용 출처 없음</li>"}</ul></div>')
    body.append(f'<p class="muted">원문 응답 발췌·인용 링크는 GenRank.com이 공개한 값 그대로이며, 측정 주 2026-12-20 · 방법론 7.2 기준입니다. '
                f'이 페이지의 지수는 이 앱이 재계산한 분석으로 GenRank.com의 공식 판정이 아닙니다. · <a href="{esc(q_url(slug))}">GenRank.com 질문 원본 ↗</a></p>')
    canonical = f"{SITE}/q/{slug}/"
    return page(title, desc, canonical, "".join(body), og_desc=desc)


# ---------------------------------------------------------------------------
# d/ 도메인 X-Ray (v6 유지)
# ---------------------------------------------------------------------------
def domain_page(d: dict, surfaces: list[dict], dstats: dict, week: str) -> str:
    dom = d["domain"]
    title = f"{dom} — AI 6곳 인용 {d['count']}건·{len(d['cats'])}개 질문 | 도메인 X-Ray | {BRAND}"
    desc = (f"{dom}이 GenRank.com 주간 데이터(측정 주 {week})의 10개 인기 질문에서 6개 AI에게 인용된 {d['count']}건을 분석했습니다. "
            f"인용한 질문 {len(d['cats'])}/{dstats['aud']}곳 · AI {len(d['ais'])}/6곳 · 영향 브랜드 {len(d['entities'])}개 · 레버리지 {d['leverage']}/100. "
            f"이 도메인을 인용에서 빼면 질문별 출처 독립성 지수가 어떻게 바뀌는지 보여 줍니다.")
    body = []
    body.append(f'<p class="kicker">DOMAIN X-RAY · 도메인 레버리지 · 측정 주 {week} · 출처: GenRank.com</p>')
    body.append(f"<h1>{esc(dom)} — 6개 AI가 인용한 도메인 X-Ray</h1>")
    body.append(f'<p class="lede">이 도메인은 10개 인기 질문 중 <b>{len(d["cats"])}곳</b>에서 <b>{len(d["ais"])}개 AI</b>에게 인용되어 총 <b>{d["count"]}건</b>의 인용을 만들었고, 그 응답들이 추천한 서로 다른 브랜드는 <b>{len(d["entities"])}개</b>입니다. '
                f'레버리지 점수 <b>{d["leverage"]}/100</b>.</p>')
    body.append(f'<div class="scoreline"><span class="score">{d["leverage"]}<small>/100</small></span><span class="pill mid">도메인 레버리지</span></div>')
    body.append(f'<div class="metrics"><span>인용 <b>{d["count"]}건</b></span><span>질문 <b>{len(d["cats"])}/{dstats["aud"]}곳</b></span><span>AI <b>{len(d["ais"])}/6곳</b></span><span>영향 브랜드 <b>{len(d["entities"])}개</b></span></div>')
    body.append(f'<p class="links"><a href="{esc(GR)}/sources">GenRank.com 출처 순위 원본 보기 ↗</a>'
                f'<a href="../../index.html">월드컵 게임 →</a></p>')

    body.append('<h2>이 도메인을 인용한 AI</h2><ul class="list">')
    for s in surfaces:
        n = d.get("per_ai", {}).get(s["model_id"], 0)
        if n:
            body.append(f'<li><b>{esc(s["short"])}</b> <span class="muted">({esc(s.get("provider") or s.get("name") or "")})</span> — {n}건</li>')
    body.append('</ul>')

    body.append(f'<h2>도메인 제외 시뮬레이터 — {esc(dom)}을 인용에서 빼면</h2>')
    body.append(f'<p class="muted">질문별 출처 독립성 지수 = 100 × (1 − 최다 인용 도메인 점유율). 이 도메인의 인용 건수를 뺀 뒤 남은 인용으로 다시 계산했습니다. 영향받는 질문 {len(d["effect"])}곳 · 평균 변화 {"+" if d["mean_delta"] >= 0 else ""}{d["mean_delta"]:.1f}점.</p>')
    body.append('<table><thead><tr><th>질문</th><th class="num">인용</th><th class="num">현재 → 제외</th><th class="num">변화</th><th>판정</th></tr></thead><tbody>')
    for r in d["effect"]:
        c = r["cat"]
        q = (c.get("witness") or {}).get("question") or {}
        cls = "up" if r["delta"] > 0 else ("down" if r["delta"] < 0 else "muted")
        after_level = level_of(r["without"])
        verdict = f"{esc(level_of(r['base']))} → {esc(after_level)}" if level_of(r["base"]) != after_level else f"{esc(level_of(r['base']))} 유지"
        body.append(f'<tr><td><a href="../../q/{esc(q.get("slug"))}/">{esc(c["short"])}</a> <span class="muted">“{esc(q.get("text"))}”</span></td>'
                    f'<td class="num">{r["removed"]}건 <span class="muted">({r["share"]*100:.1f}%)</span></td>'
                    f'<td class="num">{r["base"]} → <b>{r["without"]}</b></td>'
                    f'<td class="num {cls}">{"+" if r["delta"] > 0 else ""}{r["delta"]}</td><td class="muted">{verdict}</td></tr>')
    body.append('</tbody></table>')

    body.append('<h2>이 도메인이 인용된 질문</h2><ul class="list">')
    for r in d["effect"]:
        c = r["cat"]
        q = (c.get("witness") or {}).get("question") or {}
        body.append(f'<li><a href="../../q/{esc(q.get("slug"))}/">“{esc(q.get("text"))}”</a> — {esc(c["short"])} · 인용 {r["removed"]}건 · 출처 독립성 {r["base"]}점</li>')
    body.append('</ul>')
    body.append(f'<p class="muted">출처: GenRank.com 주간 인덱스(측정 주 {week})의 인용 출처(citations)를 도메인 단위로 재집계한 이 앱의 분석이며 GenRank.com의 공식 판정이 아닙니다. · '
                f'<a href="{esc(GR)}/sources">GenRank.com 출처 순위 ↗</a></p>')
    canonical = f"{SITE}/d/{dom}/"
    return page(title, desc, canonical, "".join(body), og_desc=desc)


# ---------------------------------------------------------------------------
# v7 신규: g/ 질문별 블라인드 대결 페이지
# ---------------------------------------------------------------------------
def duel_page(cat: dict, duel: dict, surfaces: list[dict], week: str, has_q_page: bool) -> str:
    slug = duel["slug"]
    text = duel["text"]
    short = duel.get("category_short") or cat.get("short") or ""
    group = duel.get("category_group") or cat.get("group") or ""
    key = duel.get("category_key") or cat.get("key") or ""
    off = (duel.get("official_top") or {}).get("name")
    title = f'“{text}” — AI 6곳 블라인드 답변 비교 | {BRAND}'
    desc = (f'{short} 질문 “{text}”에 대한 6개 AI의 실제 응답 발췌(측정 주 {week}·출처 GenRank.com). '
            f'각 답변이 꼽은 추천 브랜드 Top 3와 인용 출처 수를 비교하고, 이 질문으로 이름을 가린 1:1 블라인드 대결을 해 보세요.')
    body = []
    body.append(f'<p class="kicker">GENRANK.COM 질문 · AI 6곳 블라인드 답변 비교 · 측정 주 {week} · 출처: GenRank.com</p>')
    body.append(f"<h1>“{esc(text)}”</h1>")
    body.append(f'<p class="lede">{esc(short)} 카테고리(분류 {esc(group)})의 질문입니다. 6개 AI의 실제 응답 발췌와 각 답변이 꼽은 추천 브랜드 Top 3, 인용 출처 수를 나란히 비교합니다. '
                f'이 질문 하나만으로 블라인드 1:1 대결을 해 볼 수도 있습니다.</p>')
    body.append('<div class="cta"><p class="links" style="margin:0">'
                f'<a href="../../index.html#q={esc(slug)}">이 질문으로 블라인드 대결 해 보기 →</a>'
                f'<a href="../../index.html">6경기 월드컵 시작 →</a>'
                f'<a href="{esc(q_url(slug))}">GenRank.com 질문 원본 ↗</a>'
                f'<a href="../../c/{esc(key)}/">“{esc(short)}” 카테고리 페이지 →</a>'
                + (f'<a href="../../q/{esc(slug)}/">인용 출처 감사 페이지 →</a>' if has_q_page else '') +
                '</p></div>')
    if off:
        body.append(f'<p class="muted">GenRank.com 공식 1위: <b>{esc(off)}</b> · 측정 주 {week} · 방법론 7.2 '
                    f'· <a href="{esc(cat_url(key))}">카테고리 순위 원본 ↗</a></p>')
    # 공식 순위 Top 5
    if cat and cat.get("rankings"):
        body.append(f"<h2>GenRank.com 공식 순위 Top 5 — {esc(short)}</h2>")
        body.append('<table><thead><tr><th>순위</th><th class="num">점수</th><th>브랜드</th></tr></thead><tbody>')
        for r in cat["rankings"][:5]:
            body.append(f'<tr><td class="num"><b>{r["rank"]}</b></td><td class="num">{r["score"]:.1f}</td>'
                        f'<td><a href="{esc(e_url(r["slug"]))}">{esc(r["name"])} ↗</a></td></tr>')
        body.append('</tbody></table>')

    body.append('<h2>6개 AI 답변 발췌 · 추천 브랜드 · 인용 출처</h2>')
    body.append(f'<p class="muted">발췌는 GenRank.com 원문 응답에서 마크다운 표·링크만 정리한 것입니다(최대 230자). 각 답변의 브랜드 순위는 응답이 제시한 순서(entities rank) 기준, 인용 출처 수는 citations 개수입니다.</p>')
    by_model = {r.get("model_id"): r for r in duel.get("responses", [])}
    for s in surfaces:
        r = by_model.get(s["model_id"])
        name = display_name(s)
        if not r or r.get("status") != "ok" or not r.get("excerpt"):
            body.append(f'<div class="resp"><h4>{esc(name)} <span>{esc(s.get("provider") or "")}</span></h4><p class="muted">이 질문에 응답이 없습니다.</p></div>')
            continue
        ents = sorted(r.get("entities") or [], key=lambda e: e.get("rank") if e.get("rank") is not None else 99)
        seen = set()
        top3 = []
        for e in ents:
            nm = e.get("name")
            if not nm or nm.strip().lower() in seen:
                continue
            seen.add(nm.strip().lower())
            top3.append((nm, e.get("rank")))
            if len(top3) == 3:
                break
        cit_n = r.get("citations_total", len(r.get("citation_domains") or r.get("citations") or []))
        ent_n = len({str(e.get("name", "")).strip().lower() for e in ents if e.get("name")})
        match_tag = ""
        if off and top3:
            if brand_match(top3[0][0], off):
                match_tag = ' · <span class="match">1순위가 공식 1위와 일치</span>'
            else:
                match_tag = ' · <span class="dev">1순위가 공식 1위와 다름</span>'
        brands_html = "".join(
            f'<li class="{"one" if i == 0 else ""}"><i>{i + 1}</i>{esc(nm)}</li>' for i, (nm, _rk) in enumerate(top3)
        ) or '<li>뽑은 브랜드 없음</li>'
        cits = []
        cseen = set()
        for c in (r.get("citations") or [])[:3]:
            url = c.get("url") or ""
            if not url or url in cseen:
                continue
            cseen.add(url)
            cits.append(f'<li><a href="{esc(url)}">{esc(c.get("domain") or url)}</a> — {esc(c.get("title") or "")}</li>')
        body.append(
            f'<div class="resp"><h4>{esc(name)} <span>{esc(s.get("provider") or "")} · 추천 브랜드 {ent_n}개 · 인용 출처 {cit_n}곳{"" }</span></h4>'
            f'<blockquote>“{esc(r["excerpt"])}”</blockquote>'
            f'<ul class="brands" aria-label="추천 브랜드 Top 3">{brands_html}</ul>'
            f'<p class="muted" style="margin:0 0 4px">추천 브랜드 {ent_n}개 · 인용 출처 {cit_n}곳{match_tag}</p>'
            f'<ul class="cits">{"".join(cits) or "<li>인용 출처 없음</li>"}</ul></div>'
        )
    body.append(f'<p class="muted">원문 응답·추천 브랜드·인용 출처는 GenRank.com이 공개한 값이며 측정 주 {week} · 방법론 7.2 기준입니다. '
                f'· <a href="../../index.html#q={esc(slug)}">이 질문으로 블라인드 대결 해 보기 →</a> · <a href="{esc(q_url(slug))}">GenRank.com 질문 원본 ↗</a></p>')
    canonical = f"{SITE}/g/{slug}/"
    return page(title, desc, canonical, "".join(body), og_desc=desc)


# ---------------------------------------------------------------------------
# v7 신규: m/ AI별 페이지
# ---------------------------------------------------------------------------
def model_stats(surface: dict, duels: list[dict]) -> dict:
    mid = surface["model_id"]
    rows = []
    rank1, top3c, dom = Counter(), Counter(), Counter()
    answered = match_n = match_total = 0
    ent_sum = cit_sum = 0
    for d in duels:
        r = next((x for x in d.get("responses", []) if x.get("model_id") == mid and x.get("status") == "ok" and x.get("excerpt")), None)
        if not r:
            continue
        answered += 1
        ents = sorted(r.get("entities") or [], key=lambda e: e.get("rank") if e.get("rank") is not None else 99)
        names = []
        seen = set()
        for e in ents:
            nm = e.get("name")
            if not nm or nm.strip().lower() in seen:
                continue
            seen.add(nm.strip().lower())
            names.append(nm)
        ent_sum += len(names)
        if names:
            rank1[names[0]] += 1
            for nm in names[:3]:
                top3c[nm] += 1
            off = (d.get("official_top") or {}).get("name")
            if off:
                match_total += 1
                if brand_match(names[0], off):
                    match_n += 1
        cds = r.get("citation_domains") or []
        cit_sum += r.get("citations_total", len(cds)) if r.get("citations_total") is not None else len(cds)
        for dm in cds:
            dom[dm] += 1
        rows.append((d, r, names))
    return {
        "answered": answered, "rows": rows, "rank1": rank1, "top3": top3c, "dom": dom,
        "match_n": match_n, "match_total": match_total,
        "avg_ent": (ent_sum / answered) if answered else 0,
        "avg_cit": (cit_sum / answered) if answered else 0,
    }


def model_page(s: dict, duels: list[dict], week: str) -> str:
    name = display_name(s)
    prov = s.get("provider") or ""
    st = model_stats(s, duels)
    ranked = st["rank1"].most_common(10)
    doms = st["dom"].most_common(10)
    topb = ranked[0][0] if ranked else "없음"
    topd = doms[0][0] if doms else "없음"
    mrate = round(st["match_n"] / st["match_total"] * 100) if st["match_total"] else None
    title = f"{name} ({prov}) — 질문 {st['answered']}개 답변·1순위 브랜드·인용 도메인 | {BRAND}"
    desc = (f"{name}이 GenRank.com 주간 데이터(측정 주 {week})의 질문 {st['answered']}개에서 답한 실제 응답을 모았습니다. "
            f"가장 자주 1순위로 뽑은 브랜드 {topb}, 자주 인용한 도메인 {topd}, "
            f"공식 1위 일치율 {mrate}%." if mrate is not None else
            f"{name}이 GenRank.com 주간 데이터(측정 주 {week})의 질문 {st['answered']}개에서 답한 실제 응답을 모았습니다.")
    body = []
    body.append(f'<p class="kicker">AI 프로필 · {esc(name)} ({esc(prov)}) · 측정 주 {week} · 출처: GenRank.com</p>')
    body.append(f"<h1>{esc(name)} — {st['answered']}개 질문에 어떻게 답했나</h1>")
    body.append(f'<p class="lede">{esc(prov)}의 AI <b>{esc(name)}</b>이(가) GenRank.com 주간 인덱스(측정 주 {week}, 방법론 7.2)의 결투 질문 {st["answered"]}개에 남긴 실제 응답을 모았습니다. '
                f'어떤 브랜드를 1순위로 꼽았는지, 어떤 도메인을 인용했는지, GenRank 공식 1위와 얼마나 일치하는지 볼 수 있습니다. '
                f'아래 질문을 누르면 6개 AI 답변 비교 페이지로 갑니다.</p>')
    bits = [f'<span>답한 질문 <b>{st["answered"]}개</b></span>',
            f'<span>평균 제시 브랜드 <b>{st["avg_ent"]:.1f}개</b></span>',
            f'<span>평균 인용 출처 <b>{st["avg_cit"]:.1f}곳</b></span>']
    if mrate is not None:
        bits.append(f'<span>공식 1위 일치율 <b>{mrate}%</b> ({st["match_n"]}/{st["match_total"]}경기)</span>')
    body.append('<div class="metrics">' + "".join(bits) + '</div>')
    body.append(f'<p class="links"><a href="../../index.html">AI 취향 블라인드 월드컵 게임 →</a>'
                f'<a href="../../index.html">다른 AI와 블라인드 대결 해 보기 →</a>'
                f'<a href="{esc(GR)}">GenRank.com 원본 ↗</a></p>')

    body.append('<h2>자주 1순위로 뽑은 브랜드 Top 10</h2>')
    if ranked:
        body.append('<ul class="list">' + "".join(f'<li><b>{esc(nm)}</b> — {c}개 질문에서 1순위</li>' for nm, c in ranked) + '</ul>')
        body.append('<p class="muted">응답이 제시한 브랜드 순위(entities rank)의 첫 번째 브랜드 기준. 동점 순위는 같은 값으로 셉니다.</p>')
    else:
        body.append('<p class="muted">1순위로 뽑은 브랜드가 없습니다.</p>')

    body.append('<h2>자주 인용한 도메인 Top 10</h2>')
    if doms:
        body.append('<ul class="list">' + "".join(f'<li><b>{esc(dm)}</b> — 인용 {c}건</li>' for dm, c in doms) + '</ul>')
    else:
        body.append('<p class="muted">인용 출처가 없습니다.</p>')

    body.append('<h2>제시한 브랜드 상위 10 (Top 3 포함 횟수)</h2>')
    if st["top3"]:
        body.append('<ul class="list">' + "".join(f'<li>{esc(nm)} — {c}회</li>' for nm, c in st["top3"].most_common(10)) + '</ul>')

    body.append(f'<h2>질문별 응답 {st["answered"]}곳</h2>')
    for d, r, names in st["rows"]:
        ents = sorted(r.get("entities") or [], key=lambda e: e.get("rank") if e.get("rank") is not None else 99)
        seen = set()
        top3 = []
        for e in ents:
            nm = e.get("name")
            if not nm or nm.strip().lower() in seen:
                continue
            seen.add(nm.strip().lower())
            top3.append(nm)
            if len(top3) == 3:
                break
        cit_n = r.get("citations_total", len(r.get("citation_domains") or r.get("citations") or []))
        brands_html = "".join(f'<li class="{"one" if i == 0 else ""}"><i>{i + 1}</i>{esc(nm)}</li>' for i, nm in enumerate(top3)) or '<li>뽑은 브랜드 없음</li>'
        body.append(
            f'<div class="resp"><h4><a href="../../g/{esc(d["slug"])}/">{esc(d["text"])}</a> '
            f'<span>{esc(d.get("category_short") or "")} · 인용 출처 {cit_n}곳</span></h4>'
            f'<blockquote>“{esc(r["excerpt"])}”</blockquote>'
            f'<ul class="brands" aria-label="추천 브랜드 Top 3">{brands_html}</ul></div>'
        )
    body.append(f'<p class="muted">원문 응답·브랜드·인용 도메인은 GenRank.com 공개 값이며 측정 주 {week} 기준입니다. '
                f'이 AI가 마음에 들면 <a href="../../index.html">월드컵 게임</a>에서 6경기 블라인드 대결을 해 보세요.</p>')
    canonical = f"{SITE}/m/{model_slug(s)}/"
    return page(title, desc, canonical, "".join(body), og_desc=desc)


# ---------------------------------------------------------------------------
# 정적 색인 · sitemap
# ---------------------------------------------------------------------------
def static_index_html(data: dict, echoes: dict, doms: list[dict], duels: list[dict], surfaces: list[dict], has_q: set) -> str:
    cats = data["categories"]
    audited = [c for c in cats if c["key"] in echoes]
    audited_sorted = sorted(audited, key=lambda c: -echoes[c["key"]]["ind"])
    qlinks = []
    for c in audited_sorted:
        q = (c.get("witness") or {}).get("question") or {}
        qlinks.append(f'<li><a href="q/{esc(q.get("slug"))}/">{esc(q.get("text"))}</a></li>')
    top = [f'<li><a href="c/{esc(c["key"])}/">{esc(c["short"])}</a><span class="si-score">{echoes[c["key"]]["ind"]}</span></li>' for c in audited_sorted]
    rest = [c for c in cats if c["key"] not in echoes]
    rest_l = [f'<li><a href="c/{esc(c["key"])}/">{esc(c["short"])}</a></li>' for c in rest]
    duel_l = [f'<li><a href="g/{esc(d["slug"])}/">{esc(d["text"])}</a></li>' for d in duels]
    model_l = [f'<li><a href="m/{esc(model_slug(s))}/">{esc(display_name(s))} <span class="si-score" style="font-family:var(--sans);font-weight:700;color:var(--ink3)">{esc(s.get("provider") or "")}</span></a></li>' for s in surfaces]
    parts = [
        '<nav class="static-index" id="staticIndex" aria-label="질문·AI별 정적 페이지">',
        '<h2>질문별 블라인드 대결 페이지 · AI별 프로필 · 주제별 순위</h2>',
        f'<p>스크립트 없이 열리는 정적 페이지입니다. 질문별 대결 {len(duels)}곳 · AI {len(surfaces)}곳 · 카테고리 {len(cats)}곳'
        + (f' · 도메인 {len(doms)}곳' if doms else '') + f' · 인용 감사 질문 {len(qlinks)}곳 — 모든 페이지에 측정 주 2026-12-20과 출처 GenRank.com을 표기합니다. (scripts/build_static_pages.py 생성)</p>',
        '<div class="si-group"><h3>질문별 블라인드 대결 ' + str(len(duels)) + '곳 — 6개 AI 답변 발췌·추천 브랜드 Top 3 비교</h3><ul class="si-list">' + "".join(duel_l) + '</ul></div>',
        '<div class="si-group"><h3>AI ' + str(len(surfaces)) + '곳 — 자주 뽑은 1순위 브랜드·인용 도메인·공식 1위 일치율</h3><ul class="si-list">' + "".join(model_l) + '</ul></div>',
        '<div class="si-group"><h3>인기 주제 10곳 — 출처 독립성 지수순 (원문 인용 출처 감사)</h3><ul class="si-list">' + "".join(top) + '</ul></div>',
        '<div class="si-group"><h3>인용 출처 감사 질문 10곳 — AI 6곳 원문 응답·인용 출처</h3><ul class="si-list si-q">' + "".join(qlinks) + '</ul></div>',
        '<div class="si-group"><h3>도메인 X-Ray ' + (str(len(doms)) if doms else '') + '곳 — 도메인 레버리지순 (인용 2건 이상)</h3><ul class="si-list">' + "".join(f'<li><a href="d/{esc(d["domain"])}/">{esc(d["domain"])}</a><span class="si-score">{d["leverage"]}</span></li>' for d in (doms or [])) + '</ul></div>',
        '<div class="si-group"><h3>전체 카테고리 60곳 — 공식 순위·주간 급변</h3><ul class="si-list">' + "".join(rest_l) + '</ul></div>',
        '</nav>',
    ]
    return "\n".join(parts)


def main() -> None:
    data = load()
    surfaces = surface_list(data)
    week = data["week_start"]
    duels = data.get("duels") or []
    by_slug = {d["slug"]: d for d in duels}
    echoes = {}
    for c in data["categories"]:
        if is_audited(c):
            e = build_echo(c, surfaces)
            if not e.get("empty"):
                echoes[c["key"]] = e

    # 카테고리 60곳
    for c in data["categories"]:
        echo = echoes.get(c["key"])
        anomalies = anomalies_for(c, surfaces)
        out = ROOT / "c" / c["key"] / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(category_page(c, surfaces, echo, anomalies), encoding="utf-8")

    # 도메인 X-Ray — 인용 2건 이상 도메인만 정적 페이지로
    dstats = domain_stats(data, surfaces, echoes)
    doms = [d for d in dstats["list"] if d["count"] >= 2]
    dom_pages = {d["domain"] for d in doms}
    for d in doms:
        out = ROOT / "d" / d["domain"] / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(domain_page(d, surfaces, dstats, week), encoding="utf-8")

    # 질문 10곳 (v6 인용 감사)
    has_q = set()
    for c in data["categories"]:
        if c["key"] not in echoes:
            continue
        q = (c.get("witness") or {}).get("question") or {}
        slug = q.get("slug")
        if not slug:
            continue
        has_q.add(slug)
        out = ROOT / "q" / slug / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(question_page(c, surfaces, echoes[c["key"]], dom_pages), encoding="utf-8")

    # v7: 질문별 블라인드 대결 60곳 (g/)
    cats_by_key = {c["key"]: c for c in data["categories"]}
    for d in duels:
        cat = cats_by_key.get(d.get("category_key")) or {}
        out = ROOT / "g" / d["slug"] / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(duel_page(cat, d, surfaces, week, d["slug"] in has_q), encoding="utf-8")

    # v7: AI별 프로필 6곳 (m/)
    for s in surfaces:
        out = ROOT / "m" / model_slug(s) / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(model_page(s, duels, week), encoding="utf-8")

    # sitemap · robots · .nojekyll
    urls = [f"{SITE}/"]
    urls += [f"{SITE}/g/{d['slug']}/" for d in duels]
    urls += [f"{SITE}/m/{model_slug(s)}/" for s in surfaces]
    urls += [f"{SITE}/c/{c['key']}/" for c in data["categories"]]
    urls += [f"{SITE}/q/{slug}/" for slug in sorted(has_q)]
    urls += [f"{SITE}/d/{d['domain']}/" for d in doms]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"  <url><loc>{esc(u)}</loc><lastmod>{week}</lastmod></url>")
    sm.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(sm) + "\n", encoding="utf-8")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")

    # index.html 색인 블록 갱신
    idx = ROOT / "index.html"
    t = idx.read_text(encoding="utf-8")
    a = t.find("<!-- STATIC_INDEX_START -->")
    b = t.find("<!-- STATIC_INDEX_END -->")
    if a == -1 or b == -1:
        raise SystemExit("index.html에 STATIC_INDEX_START/END 주석이 없습니다.")
    block = "<!-- STATIC_INDEX_START -->\n" + static_index_html(data, echoes, doms, duels, surfaces, has_q) + "\n  <!-- STATIC_INDEX_END -->"
    t = t[:a] + block + t[b + len("<!-- STATIC_INDEX_END -->"):]
    idx.write_text(t, encoding="utf-8")

    print(f"built: duels(g/)={len(duels)}, models(m/)={len(surfaces)}, categories(c/)={len(data['categories'])}, "
          f"questions(q/)={len(has_q)}, domains(d/)={len(doms)}, sitemap={len(urls)} urls")


if __name__ == "__main__":
    main()
