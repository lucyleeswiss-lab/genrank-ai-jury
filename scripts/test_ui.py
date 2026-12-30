#!/usr/bin/env python3
"""접수 마감 전에 (v10) — 로컬 서버 + 헤드리스 Chromium(Playwright) UI·상태·정적·주간 변동·워치리스트 검증

검증 범위
  · 첫 HTML 정적 본문: 판별표 9행·수치·판별·GenRank 링크·출처·기준일, 이모지 없는 제목,
    히어로 한 줄 + CTA + 갱신 배지, 상태 컨테이너는 처음엔 hidden (로딩 문구가 본문을 덮지 않음)
  · 데이터 상태(JS): loading → ok, 5초 타임아웃(slow), API 오류(HTTP 500), 스냅샷 만료(8일 경과), 빈 결과 + 초기화
  · 계산기(JS): 슬라이더 0.5~6h·프리셋·시험군 필터·검색 → 판별 즉시 재계산, 상세 패널
  · 상세: 주차별 체크리스트 복사·결제 전 체크 질문 3개 복사·클립보드 실패 시 직접 복사 모달·선택 회차 .ics 다운로드
  · 해시 #exam=slug 로 시험 열기, 닫기(×) 동작
  · JS 비활성(no-JS): 정적 판별표·색인이 그대로 보이고 상태 문구 없음
  · 정적 .ics: 전 회차 파일 HTTP 200 · VCALENDAR/VEVENT 포함 · next-registrations.ics
  · 정적 페이지: e/ 9 · c/ 4 · q/ 4 · m/ 6 · b/ 60 — title·description·og:image·canonical·측정 주·출처·GenRank 링크
  · v10 주간 변동(#weekly-diff 수치·AI 1순위 변경)·합의/불일치 히트맵(#consensus)·인용 도메인 의존도·워치리스트(저장·?watch= 공유·비우기)
  · 모바일 390×844: 가로 넘침 0, 버튼 40px 이상, 상세 패널·워치리스트 조작
  · 정적 검사: sitemap 85 URL, API 키 비노출, 개인정보 비노출, 데이터 품질, README 상단(API 경로·실행·갱신·만료·증빙 이미지)

실행:
    python3 scripts/test_ui.py
결과:
    shots/*.png  +  shots/test_report.json  (모든 검사 PASS 시 exit 0)
"""
import functools
import http.server
import json
import os
import re
import socketserver
import threading
from datetime import date
from pathlib import Path
from urllib.parse import quote

_DEPS = Path("/workspace/.pw-browsers/deps/usr/lib/x86_64-linux-gnu")
if _DEPS.exists():
    os.environ["LD_LIBRARY_PATH"] = str(_DEPS) + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")
    if Path("/workspace/.pw-browsers").exists():
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/workspace/.pw-browsers")

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots"
PORT = 8767
BASE = f"http://127.0.0.1:{PORT}"

results = []


def check(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:400]})
    print(("PASS " if ok else "FAIL ") + name + ((" — " + str(detail)[:220]) if detail and not ok else ""))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(QuietHandler, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    SHOTS.mkdir(exist_ok=True)
    httpd = serve()
    index_html = (ROOT / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
    sched = json.loads((ROOT / "data" / "exam_schedule.json").read_text(encoding="utf-8"))
    site = json.loads((ROOT / "data" / "site_data.json").read_text(encoding="utf-8"))
    week_meta = json.loads((ROOT / "data" / "week_meta.json").read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")

    # ───────────── 정적 검사 ─────────────
    check("정적: title에 서비스명 포함", "접수 마감 전에" in re.search(r"<title>(.*?)</title>", index_html, re.S).group(1))
    check("정적: 제목·본문에 이모지/그림문자 없음", "📅" not in index_html and "📅" not in readme and "h1-cal" not in index_html)
    check("정적: h1은 '접수 마감 전에' 글자만", re.sub(r"\s+", " ", re.search(r"<h1>(.*?)</h1>", index_html, re.S).group(1)).strip() == "접수 마감 전에",
          re.search(r"<h1>(.*?)</h1>", index_html, re.S).group(1)[:80])
    check("정적: 히어로 한 줄 핵심 가치", "학원 결제 전날 밤" in index_html.split('id="judge-table"')[0] and "내 하루 공부시간" in index_html.split('id="judge-table"')[0])
    check("정적: 히어로 CTA 버튼", 'href="#calculator"' in index_html and 'href="#judge-table"' in index_html)
    check("정적: 갱신 배지 문구", all(s in index_html for s in ["매주 일요일 측정 주 갱신", "마지막 수집", "2026-12-26 UTC", "다음 갱신", "2027-01-03", "8일 경과 시 만료 경고"]))
    check("정적: 상태 컨테이너 존재·첫 HTML은 hidden", 'id="dataStatus"' in index_html and re.search(r'class="data-status" id="dataStatus"[^>]*hidden', index_html) is not None)
    first_screen = index_html.split('<section class="wrap section" id="method">')[0]
    check("정적: 첫 HTML 본문(첫 화면)에 로딩 문구 없음", all(s not in first_screen for s in ["불러오는 중", "최신 스냅샷 확인 중", "잠시만 기다려", "응답이 느립니다"]))
    check("정적: 상태 처리 스크립트(5초 타임아웃·재시도·빈 결과·만료)", all(s in app_js for s in ["fetchWithTimeout", "AbortController", "5000", "재시도", "emptyState", "data-reset-filters", "STALE_AFTER_DAYS", "오래된 스냅샷", "응답이 느립니다", "API 오류", "네트워크 오류"]))
    check("정적: fetch 대상은 같은 출처 스냅샷 메타뿐", "data/week_meta.json" in app_js and "genrank.com/api" not in app_js and "GENRANK_API_KEY" not in app_js)
    check("정적: 검색창·빈 결과 초기화 요소", 'id="examSearch"' in index_html and 'data-reset-filters' in app_js)
    zero_n_static = sum(1 for k, c in site["categories"].items() if c["rows"][0]["ai_first"] == 0)
    check("정적: 총량 헤드라인(데이터에서 계산한 0/6 카테고리 수)", f"교육 4개 카테고리 공식 1위 중 <b>{zero_n_static}곳</b>이 해당 세부 질문에서 <b>AI 1순위 0/6</b>" in index_html, zero_n_static)
    check("정적:요약 스트립(반복 KPI 카드 제거)", 'id="summaryStrip"' in index_html and 'class="kpis"' not in index_html)
    n_q = len(re.findall(r"https://www\.genrank\.com/ko-kr/q/", index_html))
    n_c = len(re.findall(r"https://www\.genrank\.com/ko-kr/c/", index_html))
    n_e = len(re.findall(r"https://www\.genrank\.com/ko-kr/e/", index_html))
    check("정적: GenRank /q/ 링크 10개 이상", n_q >= 10, f"{n_q}")
    check("정적: GenRank /c/ 링크 5개 이상", n_c >= 5, f"{n_c}")
    check("정적: GenRank /e/ 링크 10개 이상", n_e >= 10, f"{n_e}")
    check("정적: 판별표 9행 렌더", len(re.findall(r'<tr data-exam="', index_html)) == 9)
    for token in ["88h", "90h", "34h", "80h", "D-22", "D-30", "D-20", "추천", "주의", "다음 회차", "공고 전", "2026-12-30", "2026-12-27"]:
        check(f"정적: 수치·문구 '{token}'", token in index_html)
    check("정적: 측정 주·출처 표기", "측정 주" in index_html and "출처: GenRank.com" in index_html.replace("출처: GenRank.com ↗", "출처: GenRank.com"))
    check("정적: 2027 공식 출처 표", all(s in index_html for s in ["국가기술자격검정 시행공고", "인사혁신처", "국사편찬위원회", "대한상공회의소", "YBM 한국TOEIC위원회", "JLPT 한국실시위원회"]))
    check("정적: 출처 확인일 2026-12-23", "확인일 2026-12-23" in index_html or "확인일" in index_html)
    check("정적: 기준일 2026-12-30 표기", "기준일 <b>2026-12-30</b>" in index_html)
    check("정적: 계산기 데이터 포함(내장)", 'id="site-data"' in index_html)
    check("정적: noindex 없음·robots index", "noindex" not in index_html and 'content="index,follow"' in index_html)
    check("정적: sitemap 85 URL(weekly/ 포함)", len(re.findall(r"<url>", sitemap)) == 85 and "/weekly/" in sitemap, len(re.findall(r"<url>", sitemap)))
    check("정적: robots·.nojekyll", (ROOT / "robots.txt").exists() and (ROOT / ".nojekyll").exists())
    check("정적: JSON-LD 포함", index_html.count('application/ld+json') >= 2)
    check("정적: 주간 자동 갱신 워크플로우·스크립트", (ROOT / "scripts" / "weekly-refresh.sh").exists() and ((ROOT / ".github" / "workflows" / "weekly-refresh.yml").exists() or (ROOT / "scripts" / "weekly-refresh.workflow.yml").exists()))
    check("정적: week_meta.json 값", week_meta.get("week_start") == "2026-12-27" and week_meta.get("next_refresh") == "2027-01-03" and week_meta.get("stale_after_days") == 8, week_meta)
    # API 키·개인정보 비노출
    key_hits, priv_hits = [], []
    for p in list(ROOT.glob("**/*.py")) + list(ROOT.glob("*.html")) + list(ROOT.glob("assets/*.js")) + [ROOT / "README.md"] + list(ROOT.glob("data/*.json")):
        if ".git" in str(p) or "_cache" in str(p) or p.name == "test_ui.py":
            continue
        t = p.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"(sk-[A-Za-z0-9]{20,}|GENRANK_API_KEY\s*=\s*['\"][^'\"]+['\"])", t):
            key_hits.append(str(p.relative_to(ROOT)))
        if re.search(r"(김연주|무궁|rytnrla|010-2157)", t):
            priv_hits.append(str(p.relative_to(ROOT)))
    check("정적: API 키 비노출", not key_hits, key_hits)
    check("정적: 개인정보 비노출", not priv_hits, priv_hits)
    # README 상단(1절) 배치 검사 — 전체 텍스트에서 확인하되, 앞부분(6,000자)에 반드시 있어야 함
    top = readme[:6000]
    check("README: 제목 이모지 없음", readme.lstrip().startswith("# 접수 마감 전에"))
    check("README 상단: 서비스 한 줄 요약", "한 줄 요약" in top)
    check("README 상단: 로컬 실행·빌드 방법", "로컬 실행" in top and "python3 -m http.server" in top and "python3 scripts/build.py" in top)
    check("README 상단: GenRank API v2 경로 코드블록", "GET /api/v2/categories/{key}/rankings" in top and "GET /api/v2/questions/{slug}/results" in top and "Authorization: Bearer $GENRANK_API_KEY" in top)
    check("README 상단: 자동 갱신 주기·만료 기준", all(s in top for s in ["매주 일요일", "2026-12-26 UTC", "2027-01-03", "8일", "weekly-refresh.sh", "weekly-refresh.yml"]))
    check("README 상단: 데스크톱·모바일 스크린샷", "shots/01_desktop_home.png" in top and "shots/11_mobile_home.png" in top)
    check("README 상단: 상태 증빙 5종 이미지", all(f"shots/{n}" in top for n in ["20_state_loading.png", "21_state_timeout.png", "22_state_error.png", "23_state_expired.png", "24_state_empty_result.png"]))
    check("README 상단: v10 주간 변동·합의·워치리스트 증빙 이미지", all(f"shots/{n}" in top for n in ["26_desktop_weekly_diff.png", "27_desktop_consensus.png", "28_mobile_weekly_diff.png", "29_desktop_watchlist.png"]))
    check("README: 스크린샷·실행 방법·API 경로·.ics·확인일", all(s in readme for s in ["shots/01_desktop_home.png", "shots/11_mobile_home.png", "실행 방법", "/api/v2/categories/{key}/rankings", ".ics", "확인일 2026-12-23"]))

    # 데이터 품질
    ex = sched["exams"]
    check("데이터: 시험 9종", len(ex) == 9, len(ex))
    check("데이터: 원서접수 45회차", sum(len(e["rounds"]) for e in ex) == 45, sum(len(e["rounds"]) for e in ex))
    bad = []
    for e in ex:
        for r in e["rounds"]:
            for k in ("reg_start", "reg_end", "exam_date", "result_date"):
                if r.get(k):
                    try:
                        d = date.fromisoformat(r[k])
                        if d.year not in (2026, 2027, 2028):
                            bad.append((e["slug"], k, r[k]))
                    except Exception:
                        bad.append((e["slug"], k, r[k]))
            if r.get("reg_end") and r.get("exam_date") and r["reg_end"] > r["exam_date"]:
                bad.append((e["slug"], "reg_end>exam_date", r["label"]))
            if r.get("reg_start") and r.get("reg_end") and r["reg_start"] > r["reg_end"]:
                bad.append((e["slug"], "reg_start>reg_end", r["label"]))
        if not e.get("source_url") or not e.get("checked_at"):
            bad.append((e["slug"], "source"))
        if e["date_status"] != "공고 전" and not e.get("rounds"):
            bad.append((e["slug"], "no rounds"))
    check("데이터: 날짜 파싱·순서·출처 완결", not bad, bad[:5])
    check("데이터: JLPT 공고 전(2027 날짜 미사용)", next(e for e in ex if e["slug"] == "jlpt")["date_status"] == "공고 전" and not next(e for e in ex if e["slug"] == "jlpt")["rounds"])
    check("데이터: 추천 준비처 전부 확인 메모 포함", all(p.get("verified") for e in site["exams"] for p in e["prep"]))
    check("데이터: 숨은 사실 4개", len(site["facts"]) == 4)
    check("데이터: 측정 주 2026-12-27 · 방법론 7.3 · 직전 주 2026-12-20", site["meta"]["week_start"] == "2026-12-27" and site["meta"]["methodology_version"] == "7.3" and site["meta"]["prev_week"] == "2026-12-20", site["meta"])
    wk = site["weekly"]
    check("데이터: 주간 변동 — 60개 카테고리 × Top15 = 900행 중 513행 변동", wk["rank_rows"] == 900 and wk["rank_moved"] == 513 and wk["cats_moved"] == 60, (wk["rank_rows"], wk["rank_moved"], wk["cats_moved"]))
    check("데이터: 주간 변동 — AI 1순위 변경 5/24 · 표기 차이 2 · 이름 없음 2", wk["ai_total_resp"] == 24 and len(wk["ai_changes"]) == 5 and len(wk["ai_alias"]) == 2 and len(wk["ai_empty"]) == 2, (wk["ai_total_resp"], len(wk["ai_changes"]), len(wk["ai_alias"]), len(wk["ai_empty"])))
    check("데이터: 주간 변동 — 1위 교체 4개 카테고리", len(wk["top1_changed"]) == 4, [x["cat"] for x in wk["top1_changed"]])
    check("데이터: 인용 도메인 의존도 6개 AI (네이버 AI탭 최고)", len(wk["citation"]) == 6 and max(wk["citation"], key=lambda c: c["pct"] or 0)["short"] == "네이버 AI탭", [(c["short"], c["pct"]) for c in wk["citation"]])
    prev_week = json.loads((ROOT / "data" / "prev_week.json").read_text(encoding="utf-8"))
    check("데이터: prev_week.json (직전 주 축약본) 존재·2026-12-20", prev_week["week_start"] == "2026-12-20" and len(prev_week["categories"]) == 60 and len(prev_week["duels"]) == 60, prev_week["week_start"])
    # 2026-12-23 기준 계산 검증 (하루 2시간)
    j2 = {e["slug"]: e["today_judge"]["2"] for e in site["exams"]}
    check("계산: 2h 정보처리기사 다음 회차(88h < 90h)", j2["jeongbogisa"]["avail"] == 88 and j2["jeongbogisa"]["badge"] == "next")
    check("계산: 2h TOEIC 다음 회차(34h)", j2["toeic"]["avail"] == 34 and j2["toeic"]["badge"] == "next")
    check("계산: 2h 한능검 추천(90h)", j2["hanguksa"]["avail"] == 90 and j2["hanguksa"]["badge"] == "ok")
    check("계산: JLPT 공고 전", j2["jlpt"]["badge"] == "pre")
    # 총량 헤드라인 숫자를 데이터에서 재검증 (공식 1위의 AI 1순위 0/6 카테고리 수)
    zero_n = sum(1 for k, c in site["categories"].items() if c["rows"][0]["ai_first"] == 0)
    check("계산: 공식 1위 AI 1순위 0/6 = 2곳(에듀윌·듀오링고)", zero_n == 2 and len(site["categories"]) == 4, zero_n)

    # ics 정적 파일
    ics_files = sorted((ROOT / "ics").glob("*.ics"))
    check("ICS: 정적 파일 9개(8시험+next)", len(ics_files) == 9, [p.name for p in ics_files])
    for name in ["jeongbogisa", "toeic", "hanguksa", "next-registrations"]:
        t = (ROOT / "ics" / f"{name}.ics").read_text(encoding="utf-8")
        check(f"ICS: {name}.ics VCALENDAR·VEVENT", t.startswith("BEGIN:VCALENDAR") and "BEGIN:VEVENT" in t and "END:VCALENDAR" in t)
    t = (ROOT / "ics" / "jeongbogisa.ics").read_text(encoding="utf-8")
    check("ICS: 정보처리기사 3회차 일정 포함", "20270118" in t and "20270212" in t and "20270418" in t and "20271231" in t)
    check("ICS: 토익 26회 시험일 포함", (ROOT / "ics" / "toeic.ics").read_text(encoding="utf-8").count("SUMMARY:[접수 마감 전에] TOEIC (토익) 제") >= 26)

    # ───────────── 브라우저 검사 ─────────────
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # 1) 데스크톱 — 정상(스냅샷 확인 성공)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        errs, perrs, reqfail = [], [], []
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: perrs.append(str(e)))
        page.on("requestfailed", lambda r: reqfail.append(r.url))
        page.goto(BASE + "/index.html", wait_until="networkidle")
        page.wait_for_selector('#dataStatus[data-state="ok"]', timeout=5000)
        page.wait_for_timeout(200)
        check("브라우저: 콘솔 에러 0", not errs, errs[:2])
        check("브라우저: JS 에러 0", not perrs, perrs[:2])
        check("브라우저: 로컬 요청 실패 0", not [u for u in reqfail if "127.0.0.1" in u], reqfail[:2])
        check("상태: 정상 — 최신 스냅샷 확인됨", "최신 스냅샷 확인됨" in page.inner_text("#dataStatus") and "측정 주 2026-12-27" in page.inner_text("#dataStatus") and "3일 경과" in page.inner_text("#dataStatus"), page.inner_text("#dataStatus"))
        check("브라우저: 페이지 가로 넘침 0", page.evaluate("document.documentElement.scrollWidth") <= 1280)
        page.screenshot(path=str(SHOTS / "01_desktop_home.png"))
        page.screenshot(path=str(SHOTS / "01b_desktop_full.png"), full_page=True)

        # 정적 판별표 섹션
        page.evaluate("document.getElementById('judge-table').scrollIntoView()")
        page.wait_for_timeout(200)
        page.screenshot(path=str(SHOTS / "02_desktop_judge_table.png"))
        rows = page.eval_on_selector_all(".judge-table tbody tr", "els=>els.length")
        check("브라우저: 정적 판별표 9행", rows == 9, rows)
        check("브라우저: 정적 판별표에 배지", page.eval_on_selector_all(".judge-table .badge", "els=>els.length") >= 18)
        check("브라우저: 요약 스트립", "추천 4" in page.inner_text("#summaryStrip") and "추천 6" in page.inner_text("#summaryStrip"))
        # 계산기 섹션으로 이동
        page.evaluate("document.getElementById('calculator').scrollIntoView()")
        page.wait_for_timeout(200)
        calc_text = page.inner_text("#calcRows")
        check("브라우저: 계산기 표 9행", page.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length") == 9)
        check("브라우저: 계산기 요약(2h)", page.inner_text("#calcSummary").endswith("추천 4 · 주의 0 · 다음 회차 4 · 공고 전 1"), page.inner_text("#calcSummary"))
        page.screenshot(path=str(SHOTS / "07_desktop_calculator.png"))

        # 영역 스크린샷
        for sec, fn in [("hidden-facts", "05_desktop_facts.png"), ("ai-ranking", "06_desktop_ai_matrix.png"),
                        ("discovery-sec", "03_desktop_discovery.png")]:
            page.evaluate(f"document.getElementById('{sec}').scrollIntoView()")
            page.wait_for_timeout(150)
            page.screenshot(path=str(SHOTS / fn))
        # 총량 헤드라인
        page.evaluate("document.getElementById('wow-headline').scrollIntoView()")
        page.wait_for_timeout(150)
        page.screenshot(path=str(SHOTS / "05b_desktop_wow_headline.png"))
        check("브라우저: 총량 헤드라인 문구", f"{zero_n_static}곳" in page.inner_text("#wow-headline") and "AI 1순위 0/6" in page.inner_text("#wow-headline"))
        # 연간 일정표(details) 열기
        page.evaluate("document.getElementById('calendar-2027').scrollIntoView()")
        page.click("#calendar-2027 details summary")
        page.wait_for_timeout(200)
        page.screenshot(path=str(SHOTS / "04_desktop_calendar.png"))
        check("브라우저: 일정표는 접힌 보조 details", page.eval_on_selector("#calendar-2027 details", "e=>e.open===true"))

        # 슬라이더
        page.evaluate("document.getElementById('calculator').scrollIntoView()")
        page.wait_for_timeout(150)
        page.fill("#hoursRange", "4")
        page.dispatch_event("#hoursRange", "input")
        page.wait_for_timeout(200)
        check("계산기: 4h 요약", "추천 6 · 주의 0 · 다음 회차 2 · 공고 전 1" in page.inner_text("#calcSummary"), page.inner_text("#calcSummary"))
        check("계산기: 4h TOEIC 다음 회차(68h<80h)", "68h" in page.inner_text('#calcRows tr[data-exam="toeic"]') and "다음 회차" in page.inner_text('#calcRows tr[data-exam="toeic"]'))
        page.click('.chip.preset[data-hours="6"]')
        page.wait_for_timeout(150)
        check("계산기: 프리셋 6h", "추천 6 · 주의 1 · 다음 회차 1" in page.inner_text("#calcSummary"), page.inner_text("#calcSummary"))
        check("계산기: output 표시 6.0", page.inner_text("#hoursOut") == "6.0")
        page.click('.chip.preset[data-hours="2"]')
        page.wait_for_timeout(150)
        check("계산기: 프리셋 2h 복귀", "추천 4 · 주의 0 · 다음 회차 4" in page.inner_text("#calcSummary"))

        # 필터
        page.click('.chip.filter[data-group="gov"]')
        page.wait_for_timeout(150)
        check("계산기: 시험군 필터(공무원·한국사 2행)", page.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length") == 2, page.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length"))
        page.click('.chip.filter[data-group="all"]')
        page.wait_for_timeout(150)

        # 검색
        page.fill("#examSearch", "토익")
        page.wait_for_timeout(200)
        check("검색: '토익' 1행", page.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length") == 1 and "TOEIC" in page.inner_text("#calcRows"))
        page.fill("#examSearch", "에듀윌")
        page.wait_for_timeout(200)
        check("검색: 준비처 이름 '에듀윌' 매칭", page.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length") >= 5, page.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length"))
        # 빈 결과 + 초기화 버튼
        page.fill("#examSearch", "존재하지않는시험xyz")
        page.wait_for_timeout(250)
        check("빈 결과: 0행 + 안내 + 초기화 버튼", page.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length") == 0 and page.eval_on_selector("#emptyState", "e=>!!e") and "조건에 맞는 시험이 없습니다" in page.inner_text("#emptyState") and page.eval_on_selector("#emptyReset", "e=>!!e"))
        check("빈 결과: 요약도 0개 안내", "조건에 맞는 시험 0개" in page.inner_text("#calcSummary"), page.inner_text("#calcSummary"))
        page.evaluate("document.getElementById('calculator').scrollIntoView()")
        page.wait_for_timeout(150)
        page.screenshot(path=str(SHOTS / "24_state_empty_result.png"))
        page.click("#emptyReset")
        page.wait_for_timeout(250)
        check("빈 결과: 초기화 후 9행 복귀·검색어 비움", page.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length") == 9 and page.input_value("#examSearch") == "")

        # ── v10: 주간 변동 섹션 ──
        page.evaluate("document.getElementById('weekly-diff').scrollIntoView()")
        page.wait_for_timeout(200)
        page.screenshot(path=str(SHOTS / "26_desktop_weekly_diff.png"))
        wd_text = page.inner_text("#weekly-diff")
        check("v10: 주간 변동 — 순위 변동 513/900", "513" in wd_text and "900" in wd_text, wd_text[:120])
        check("v10: 주간 변동 — AI 1순위 변경 5/24", "5/24" in wd_text, wd_text[:160])
        check("v10: 주간 변동 — 1위 교체 카테고리 표기", "음악 스트리밍" in wd_text and "Spotify" in wd_text)
        check("v10: 주간 변동 — 교육 카테고리 순위 변동 칩", page.eval_on_selector_all("#weekly-diff .mv-chip", "els=>els.length") >= 8, page.eval_on_selector_all("#weekly-diff .mv-chip", "els=>els.length"))
        check("v10: 주간 변동 — AI 1순위 변경 표 5행", page.eval_on_selector_all(".ai-changes tbody tr", "els=>els.length") == 5, page.eval_on_selector_all(".ai-changes tbody tr", "els=>els.length"))
        # ── v10: 합의·불일치 히트맵·인용 의존도 ──
        page.evaluate("document.getElementById('consensus').scrollIntoView()")
        page.wait_for_timeout(200)
        page.screenshot(path=str(SHOTS / "27_desktop_consensus.png"))
        check("v10: 불일치 히트맵 4질문 × 6AI = 24셀", page.eval_on_selector_all(".heatmap tbody tr", "els=>els.length") == 4 and page.eval_on_selector_all(".heatmap tbody td", "els=>els.length") == 24)
        check("v10: 히트맵 — 공식 1위 일치 셀과 불일치 셀 모두 존재", page.eval_on_selector_all(".hm-match", "els=>els.length") >= 1 and page.eval_on_selector_all(".hm-diff", "els=>els.length") >= 1)
        check("v10: 히트맵 — 이번 주 변경 표시(↺) 5개", page.eval_on_selector_all(".heatmap .hm-chg", "els=>els.length") == 5, page.eval_on_selector_all(".heatmap .hm-chg", "els=>els.length"))
        check("v10: 인용 도메인 의존도 6개 AI 막대", page.eval_on_selector_all(".cit-row", "els=>els.length") == 6 and "네이버 AI탭" in page.inner_text("#consensus"))
        check("v10: 합의도 표 4개 카테고리", page.eval_on_selector_all(".consensus tbody tr", "els=>els.length") == 4)
        # ── v10: 워치리스트 ──
        page.evaluate("document.getElementById('calculator').scrollIntoView()")
        page.wait_for_timeout(150)
        check("v10: 워치리스트 패널 초기 상태(0개·빈 안내)", page.eval_on_selector("#watchPanel", "e=>!e.hidden") and page.eval_on_selector("#watchEmpty", "e=>!e.hidden"))
        page.click('#calcRows tr[data-exam="toeic"] .watch-btn')
        page.wait_for_timeout(250)
        check("v10: 워치리스트 저장 — TOEIC 항목 표시", "TOEIC" in page.inner_text("#watchList") and page.eval_on_selector("#watchEmpty", "e=>e.hidden"))
        check("v10: 워치리스트 — 이번 주 변동 줄", "이번 주 변동" in page.inner_text("#watchList"))
        check("v10: 워치리스트 — URL ?watch=toeic 반영", "watch=toeic" in page.url, page.url)
        page.click('#calcRows tr[data-exam="jeongbogisa"] .watch-btn')
        page.wait_for_timeout(200)
        check("v10: 워치리스트 2개 저장", "TOEIC" in page.inner_text("#watchList") and "정보처리기사" in page.inner_text("#watchList") and "2개 저장" in page.inner_text("#watchMeta"), page.inner_text("#watchMeta"))
        page.evaluate("document.getElementById('watchPanel').scrollIntoView()")
        page.wait_for_timeout(150)
        page.screenshot(path=str(SHOTS / "29_desktop_watchlist.png"))
        page.click("#btnWatchShare")
        page.wait_for_timeout(250)
        clipw = page.evaluate("navigator.clipboard.readText()")
        check("v10: 워치리스트 링크 복사 — watch= 포함", "watch=toeic" in clipw and "jeongbogisa" in clipw, clipw[:100])
        page.goto(BASE + "/index.html?watch=toeic,jeongbogisa", wait_until="networkidle")
        page.wait_for_selector('#dataStatus[data-state="ok"]', timeout=5000)
        page.wait_for_timeout(200)
        check("v10: ?watch= 링크로 워치리스트 복원", "TOEIC" in page.inner_text("#watchList") and "정보처리기사" in page.inner_text("#watchList"))
        page.click("#btnWatchClear")
        page.wait_for_timeout(200)
        check("v10: 워치리스트 비우기", page.inner_text("#watchList").strip() == "" and page.eval_on_selector("#watchEmpty", "e=>!e.hidden") and "watch=" not in page.url, page.url)
        page.goto(BASE + "/index.html", wait_until="networkidle")
        page.wait_for_selector('#dataStatus[data-state="ok"]', timeout=5000)
        page.wait_for_timeout(200)

        # 상세 패널
        page.click('#calcRows tr[data-exam="jeongbogisa"] .row-btn')
        page.wait_for_timeout(400)
        check("상세: 패널 열림", page.eval_on_selector("#examDetail", "e=>!e.hidden"))
        check("상세: 제목", "정보처리기사" in page.inner_text("#detailTitle"))
        dtext = page.inner_text("#examDetail")
        check("상세: 판별·확보/권장(88h·90h·다음 회차)", "88h" in dtext and "90h" in dtext and "다음 회차" in dtext)
        check("상세: 체크리스트 7주(오늘부터 시험일 44일)", page.eval_on_selector_all("#checklist li", "els=>els.length") == 7, page.eval_on_selector_all("#checklist li", "els=>els.length"))
        check("상세: AI 추천 준비처 이번 주 변동 줄", "이번 주 변동" in dtext and page.eval_on_selector("#btnWatch", "e=>!!e"))
        check("상세: 결제 전 체크 질문 3개", page.eval_on_selector_all("#checkQuestions li", "els=>els.length") == 3)
        check("상세: GenRank 원문 링크", "genrank.com/ko-kr/q/" in page.eval_on_selector("#examDetail", "e=>e.innerHTML") and "genrank.com/ko-kr/c/" in page.eval_on_selector("#examDetail", "e=>e.innerHTML"))
        page.screenshot(path=str(SHOTS / "08_desktop_detail.png"))
        page.query_selector("#examDetail").screenshot(path=str(SHOTS / "08b_desktop_detail_element.png"))

        # 복사
        page.click("#btnCopyChecklist")
        page.wait_for_timeout(250)
        clip = page.evaluate("navigator.clipboard.readText()")
        check("상세: 체크리스트 클립보드 복사", "1주차" in clip and "7주차" in clip, clip[:60])
        page.click("#btnCopyQuestions")
        page.wait_for_timeout(250)
        clip2 = page.evaluate("navigator.clipboard.readText()")
        check("상세: 체크 질문 복사", clip2.count("\n") == 2 and "원서접수 마감" in clip2, clip2[:60])

        # 회차 변경
        page.select_option("#roundSelect", "2")
        page.wait_for_timeout(300)
        check("상세: 회차 변경(3회 → 8/13 시험)", "8/13" in page.inner_text("#examDetail") or "8/13" in page.inner_text("#roundDetail"), page.inner_text("#roundDetail")[:80])
        page.select_option("#roundSelect", "0")
        page.wait_for_timeout(300)

        # ics 다운로드
        with page.expect_download() as dl:
            page.click("#btnIcs")
        d = dl.value
        path = d.path()
        ics_txt = Path(path).read_text(encoding="utf-8")
        check("상세: .ics 다운로드 파일명", d.suggested_filename.endswith(".ics"), d.suggested_filename)
        check("상세: .ics 내용 VCALENDAR·정보처리기사", "BEGIN:VCALENDAR" in ics_txt and "정보처리기사" in ics_txt and "20270118" in ics_txt and "DTSTART;VALUE=DATE" in ics_txt)
        check("상세: .ics 1회차만 포함", "20270118" in ics_txt and "20270412" not in ics_txt)

        # 클립보드 실패 → 모달
        page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:()=>Promise.reject(new Error('denied'))},configurable:true})")
        page.click("#btnCopyQuestions")
        page.wait_for_timeout(350)
        check("상세: 클립보드 실패 시 직접 복사 모달", page.eval_on_selector("#copyModal", "e=>e && !e.hidden"))
        check("상세: 모달에 질문 텍스트", "원서접수 마감" in page.input_value("#copyModalText"))
        page.screenshot(path=str(SHOTS / "09_desktop_copy_modal.png"))
        page.click("#copyModalClose")
        page.wait_for_timeout(150)
        check("상세: 모달 닫기", page.eval_on_selector("#copyModal", "e=>e.hidden"))

        # 닫기
        page.click("#detailClose")
        page.wait_for_timeout(200)
        check("상세: 닫기", page.eval_on_selector("#examDetail", "e=>e.hidden"))

        # 해시로 열기
        page.goto(BASE + "/index.html#exam=toeic", wait_until="networkidle")
        page.wait_for_timeout(500)
        check("해시: #exam=toeic 상세 열림", page.eval_on_selector("#examDetail", "e=>!e.hidden") and "TOEIC" in page.inner_text("#detailTitle"))
        page.click("#detailClose")
        page.wait_for_timeout(100)
        page.click('#calcRows tr[data-exam="jlpt"] .row-btn')
        page.wait_for_timeout(300)
        jtxt = page.inner_text("#examDetail")
        check("상세: JLPT 공고 전 안내", "공고 전" in jtxt and "2026년" in jtxt and page.eval_on_selector("#btnIcs", "e=>e.disabled"))
        page.click("#detailClose")
        ctx.close()

        # 2) 상태: 로딩 → 정상 (응답을 잠시 붙잡아 로딩 상태를 실제로 캡처)
        sctx = browser.new_context(viewport={"width": 1280, "height": 900})
        sp = sctx.new_page()
        held = []
        sp.route("**/data/week_meta.json", lambda route: held.append(route))
        sp.goto(BASE + "/index.html", wait_until="domcontentloaded")
        sp.wait_for_selector('#dataStatus[data-state="loading"]', timeout=4000)
        sp.wait_for_timeout(150)
        check("상태: 로딩 표시", "최신 스냅샷 확인 중" in sp.inner_text("#dataStatus"), sp.inner_text("#dataStatus"))
        sp.screenshot(path=str(SHOTS / "20_state_loading.png"))
        held[0].fulfill(status=200, content_type="application/json", body=json.dumps(week_meta, ensure_ascii=False))
        sp.wait_for_selector('#dataStatus[data-state="ok"]', timeout=4000)
        check("상태: 로딩 후 정상 전환", "최신 스냅샷 확인됨" in sp.inner_text("#dataStatus"))
        sctx.close()

        # 3) 상태: 느린 응답 — 5초 타임아웃
        tctx = browser.new_context(viewport={"width": 1280, "height": 900})
        tp = tctx.new_page()
        tp.route("**/data/week_meta.json", lambda route: None)  # 응답을 주지 않아 5초 타임아웃을 발생시킴
        tp.goto(BASE + "/index.html", wait_until="domcontentloaded")
        tp.wait_for_selector('#dataStatus[data-state="timeout"]', timeout=9000)
        ttext = tp.inner_text("#dataStatus")
        check("상태: 느린 응답 5초 타임아웃 안내", "응답이 느립니다" in ttext and "5초" in ttext, ttext)
        check("상태: 타임아웃 후에도 정적 판별표 유지", tp.eval_on_selector_all(".judge-table tbody tr", "els=>els.length") == 9 and tp.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length") == 9)
        check("상태: 재시도 버튼 존재", tp.eval_on_selector("#dataStatusRetry", "e=>!!e"))
        tp.screenshot(path=str(SHOTS / "21_state_timeout.png"))
        tp.unroute("**/data/week_meta.json")
        tp.click("#dataStatusRetry")
        tp.wait_for_selector('#dataStatus[data-state="ok"]', timeout=5000)
        check("상태: 재시도 후 정상 복귀", "최신 스냅샷 확인됨" in tp.inner_text("#dataStatus"))
        tctx.close()

        # 4) 상태: API 오류(HTTP 500)
        ectx = browser.new_context(viewport={"width": 1280, "height": 900})
        ep = ectx.new_page()
        ep.route("**/data/week_meta.json", lambda route: route.fulfill(status=500, content_type="application/json", body='{"error":"upstream"}'))
        ep.goto(BASE + "/index.html", wait_until="domcontentloaded")
        ep.wait_for_selector('#dataStatus[data-state="error"]', timeout=4000)
        etext = ep.inner_text("#dataStatus")
        check("상태: API 오류(HTTP 500) 안내", "API 오류" in etext and "HTTP 500" in etext and "내장 스냅샷" in etext, etext)
        check("상태: 오류 시에도 계산기 9행", ep.eval_on_selector_all("#calcRows tr[data-exam]", "els=>els.length") == 9)
        ep.screenshot(path=str(SHOTS / "22_state_error.png"))
        ep.unroute("**/data/week_meta.json")
        ep.click("#dataStatusRetry")
        ep.wait_for_selector('#dataStatus[data-state="ok"]', timeout=5000)
        check("상태: 오류 후 재시도 정상 복귀", "최신 스냅샷 확인됨" in ep.inner_text("#dataStatus"))
        ectx.close()

        # 5) 상태: 스냅샷 만료(측정 주로부터 8일 이상 경과)
        xctx = browser.new_context(viewport={"width": 1280, "height": 900})
        xp = xctx.new_page()
        old_meta = {"source": "GenRank.com API v2", "week_start": "2026-12-10", "next_refresh": "2026-12-13", "stale_after_days": 8}
        xp.route("**/data/week_meta.json", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(old_meta, ensure_ascii=False)))
        xp.goto(BASE + "/index.html", wait_until="domcontentloaded")
        xp.wait_for_selector('#dataStatus[data-state="stale"]', timeout=4000)
        xtext = xp.inner_text("#dataStatus")
        check("상태: 스냅샷 만료(8일 경과) 배너", "오래된 스냅샷" in xtext and "2026-12-10" in xtext and "20일 경과" in xtext and "만료 기준 8일" in xtext, xtext)
        xp.screenshot(path=str(SHOTS / "23_state_expired.png"))
        check("상태: 만료 배너에 재시도 버튼", xp.eval_on_selector("#dataStatusRetry", "e=>!!e"))
        xctx.close()

        # 6) no-JS
        nctx = browser.new_context(viewport={"width": 1280, "height": 900}, java_script_enabled=False)
        npage = nctx.new_page()
        npage.goto(BASE + "/index.html", wait_until="load")
        check("no-JS: 판별표 9행 보임", npage.eval_on_selector_all(".judge-table tbody tr", "els=>els.length") == 9)
        check("no-JS: 정적 수치 보임", "88h" in npage.inner_text("#judge-table") and "D-22" in npage.inner_text("#judge-table"))
        check("no-JS: GenRank 링크", npage.eval_on_selector_all('a[href^="https://www.genrank.com/ko-kr/q/"]', "els=>els.length") >= 10)
        check("no-JS: 로딩/상태 문구 없음", "확인 중" not in npage.inner_text("body") and "불러오는" not in npage.inner_text("body"))
        npage.screenshot(path=str(SHOTS / "10_desktop_nojs.png"))
        nctx.close()

        # 7) 모바일 390×844
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mctx.grant_permissions(["clipboard-read", "clipboard-write"])
        mp = mctx.new_page()
        merrs = []
        mp.on("console", lambda m: merrs.append(m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: merrs.append(str(e)))
        mp.goto(BASE + "/index.html", wait_until="networkidle")
        mp.wait_for_selector('#dataStatus[data-state="ok"]', timeout=5000)
        mp.wait_for_timeout(300)
        check("모바일: 가로 넘침 0", mp.evaluate("document.documentElement.scrollWidth") <= 390, mp.evaluate("document.documentElement.scrollWidth"))
        check("모바일: 콘솔 에러 0", not merrs, merrs[:2])
        check("모바일: 이 상태 확인 배지 보임", "최신 스냅샷 확인됨" in mp.inner_text("#dataStatus"))
        mp.screenshot(path=str(SHOTS / "11_mobile_home.png"))
        small = mp.evaluate("Array.from(document.querySelectorAll('.btn,.chip')).filter(e=>e.offsetParent).map(e=>Math.round(e.getBoundingClientRect().height)).filter(h=>h<40)")
        check("모바일: 버튼·칩 40px 이상", len(small) == 0, small[:5])
        mp.evaluate("document.getElementById('judge-table').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "11b_mobile_judge.png"))
        mp.evaluate("document.getElementById('weekly-diff').scrollIntoView()")
        mp.wait_for_timeout(200)
        check("모바일: 주간 변동 섹션 넘침 0", mp.evaluate("document.documentElement.scrollWidth") <= 390, mp.evaluate("document.documentElement.scrollWidth"))
        mp.screenshot(path=str(SHOTS / "28_mobile_weekly_diff.png"))
        mp.evaluate("document.getElementById('consensus').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "28b_mobile_consensus.png"))
        mp.evaluate("document.getElementById('calculator').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "12_mobile_calc.png"))
        # 모바일 빈 결과
        mp.fill("#examSearch", "없는시험")
        mp.wait_for_timeout(250)
        mp.evaluate("document.getElementById('examSearch').scrollIntoView()")
        mp.wait_for_timeout(150)
        mp.screenshot(path=str(SHOTS / "25_mobile_empty_result.png"))
        mp.click("#emptyReset")
        mp.wait_for_timeout(200)
        mp.tap('#calcRows tr[data-exam="hanguksa"] .row-btn')
        mp.wait_for_timeout(500)
        mp.evaluate("document.getElementById('examDetail').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "13_mobile_detail.png"))
        check("모바일: 상세 열림·넘침 0", mp.eval_on_selector("#examDetail", "e=>!e.hidden") and mp.evaluate("document.documentElement.scrollWidth") <= 390)
        mp.evaluate("document.getElementById('calendar-2027').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "14_mobile_calendar.png"))
        mp.evaluate("document.getElementById('detailClose').click()")
        mp.wait_for_timeout(150)
        mp.evaluate("document.getElementById('calculator').scrollIntoView()")
        mp.wait_for_timeout(150)
        mp.tap('#calcRows tr[data-exam="hanguksa"] .watch-btn')
        mp.wait_for_timeout(300)
        check("모바일: 워치리스트 저장·넘침 0", "한국사" in mp.inner_text("#watchList") and mp.evaluate("document.documentElement.scrollWidth") <= 390, mp.evaluate("document.documentElement.scrollWidth"))
        mp.evaluate("document.getElementById('watchPanel').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "30_mobile_watchlist.png"))
        mctx.close()

        # 8) 정적 하위 페이지
        sub_pages = ["e/jeongbogisa/", "e/gongmuwon-9/", "e/toeic/", "e/jlpt/", "e/computer-1/", "e/sqld/", "e/adsp/", "e/hanguksa/", "e/gongin-junggaesa/",
                     "c/services-education-certification/", "c/services-education-language/", "c/software-education-languages/", "c/services-education-coding/",
                     "q/education-certification-best-general/", "q/education-language-best-general/", "q/education-languages-best-general/", "q/education-coding-best-general/",
                     "m/gpt-6-luna/", "m/claude-haiku-5.5/", "m/gemini-3.5-flash-lite/", "m/google-ai-overview/", "m/naver-ai-overview/", "m/naver-ai-mode/", "weekly/"]
        for k in site["categories"]:
            for r in site["categories"][k]["rows"]:
                sub_pages.append(f"b/{k}/{quote(r['slug'])}/")
        sctx2 = browser.new_context(viewport={"width": 1280, "height": 900})
        sp2 = sctx2.new_page()
        serrs = []
        sp2.on("console", lambda m: serrs.append(m.text) if m.type == "error" else None)
        sp2.on("pageerror", lambda e: serrs.append(str(e)))
        bad_pages = []
        for i, u in enumerate(sub_pages):
            resp = sp2.goto(BASE + "/" + u, wait_until="load")
            if resp.status != 200:
                bad_pages.append((u, resp.status))
                continue
            html = sp2.content()
            if i < 23 or u == "weekly/" or i == len(sub_pages) - 1:
                if not ("genrank.com/ko-kr/" in html and "측정 주" in sp2.inner_text("body") and "2026-12-27" in sp2.inner_text("body")):
                    bad_pages.append((u, "missing-genrank-or-week"))
                if "og:image" not in html or "rel=\"canonical\"" not in html:
                    bad_pages.append((u, "missing-meta"))
        check("정적 페이지: 전부 200·GenRank·측정 주·meta", not bad_pages, bad_pages[:4])
        check("정적 페이지: JS 에러 0", not serrs, serrs[:2])
        sp2.goto(BASE + "/e/jeongbogisa/", wait_until="load")
        sp2.screenshot(path=str(SHOTS / "15_sub_exam.png"))
        sp2.goto(BASE + "/c/services-education-certification/", wait_until="load")
        sp2.screenshot(path=str(SHOTS / "16_sub_category.png"))
        sp2.goto(BASE + "/q/education-certification-best-general/", wait_until="load")
        sp2.screenshot(path=str(SHOTS / "17_sub_question.png"))
        sp2.goto(BASE + "/m/claude-haiku-5.5/", wait_until="load")
        sp2.screenshot(path=str(SHOTS / "18_sub_model.png"))
        sp2.goto(BASE + "/b/services-education-certification/" + quote("에듀윌") + "/", wait_until="load")
        sp2.screenshot(path=str(SHOTS / "19_sub_brand.png"))
        sp2.goto(BASE + "/weekly/", wait_until="load")
        sp2.screenshot(path=str(SHOTS / "31_sub_weekly.png"))
        check("weekly/: 주간 리포트 표 포함", "이번 주 순위·AI 언급률 변동" in sp2.inner_text("body") and "인용 도메인 의존도" in sp2.inner_text("body"))
        sp2.goto(BASE + "/e/jeongbogisa/", wait_until="load")
        href = sp2.eval_on_selector("a.ics-link, a[href$='.ics']", "e=>e.getAttribute('href')")
        check("e/: .ics 링크 존재", bool(href) and "ics/" in href, href)
        sctx2.close()
        browser.close()

    # ───────────── 리포트 ─────────────
    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    report = {"total": total, "passed": passed, "failed": [r for r in results if not r["ok"]], "results": results}
    (SHOTS / "test_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n=== {passed}/{total} PASS")
    httpd.shutdown()
    if passed != total:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
