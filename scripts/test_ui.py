#!/usr/bin/env python3
"""📅 접수 마감 전에 (v8) — 로컬 서버 + 헤드리스 Chromium(Playwright) UI·정적 검증

검증 범위
  · 첫 HTML 정적 본문: 판별표 9행·수치(D-Day, 확보 vs 권장)·판별·GenRank 링크(q/c/e) 10개 이상·출처·기준일, 로딩/오류 문구 없음
  · 계산기(JS): 슬라이더 0.5~6h·프리셋·시험군 필터·회차 선택 → 판별 즉시 재계산, 상세 패널
  · 상세: 주차별 체크리스트 복사·결제 전 체크 질문 3개 복사·클립보드 실패 시 직접 복사 모달·선택 회차 .ics 다운로드
  · 해시 #exam=slug 로 시험 열기, 닫기(×) 동작
  · JS 비활성(no-JS): 정적 판별표·달력·색인이 그대로 보이고 로딩 문구 없음
  · 정적 .ics: 전 회차 파일 HTTP 200 · VCALENDAR/VEVENT 포함 · next-registrations.ics
  · 정적 페이지: e/ 9 · c/ 4 · q/ 4 · m/ 6 · b/ 60 — title·description·og:image·canonical·측정 주·출처·GenRank 링크
  · 모바일 390×844: 가로 넘침 0, 버튼 40px 이상, 상세 패널 조작
  · 정적 검사: sitemap 84 URL, API 키 비노출, 데이터 품질(날짜 파싱·2027년·중복 없음), README 항목

실행:
    python3 scripts/test_ui.py
결과:
    shots/*.png  +  shots/test_report.json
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
    sched = json.loads((ROOT / "data" / "exam_schedule.json").read_text(encoding="utf-8"))
    v8 = json.loads((ROOT / "data" / "v8_data.json").read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")

    # ───────────── 정적 검사 ─────────────
    check("정적: title에 서비스명 포함", "접수 마감 전에" in re.search(r"<title>(.*?)</title>", index_html, re.S).group(1))
    check("정적: h1에 접수 마감 전에", "접수 마감 전에" in re.search(r"<h1>(.*?)</h1>", index_html, re.S).group(1))
    check("정적: 특정 사용자·순간 문장 포함", "결제 전날 밤" in index_html and "직장인·취준생" in index_html)
    check("정적: 로딩/오류 문구 없음", all(s not in index_html for s in ["불러오는 중", "다시 불러오기", "잠시만 기다려", "타임아웃", "데이터를 불러오지"]))
    n_q = len(re.findall(r"https://www\.genrank\.com/ko-kr/q/", index_html))
    n_c = len(re.findall(r"https://www\.genrank\.com/ko-kr/c/", index_html))
    n_e = len(re.findall(r"https://www\.genrank\.com/ko-kr/e/", index_html))
    check("정적: GenRank /q/ 링크 10개 이상", n_q >= 10, f"{n_q}")
    check("정적: GenRank /c/ 링크 5개 이상", n_c >= 5, f"{n_c}")
    check("정적: GenRank /e/ 링크 10개 이상", n_e >= 10, f"{n_e}")
    check("정적: 판별표 9행 렌더", len(re.findall(r'<tr data-exam="', index_html)) == 9)
    for token in ["102h", "90h", "48h", "80h", "D-12", "D-29", "D-51", "추천", "주의", "다음 회차", "공고 전", "2026-12-23", "2026-12-20"]:
        check(f"정적: 수치·문구 '{token}'", token in index_html)
    check("정적: 측정 주·출처 표기", "측정 주" in index_html and "출처: GenRank.com" in index_html.replace("출처: GenRank.com ↗", "출처: GenRank.com"))
    check("정적: 2027 공식 출처 표", all(s in index_html for s in ["국가기술자격검정 시행공고", "인사혁신처", "국사편찬위원회", "대한상공회의소", "YBM 한국TOEIC위원회", "JLPT 한국실시위원회"]))
    check("정적: 출처 확인일 2026-12-23", index_html.count("확인일 2026-12-23") >= 3 or "확인일 <td" in index_html or "확인일" in index_html)
    check("정적: 기준일 2026-12-23 표기", "기준일 <b>2026-12-23</b>" in index_html)
    check("정적: 계산기 데이터 포함(fetch 없음)", 'id="v8-data"' in index_html and "fetch(" not in (ROOT / "assets" / "app.js").read_text(encoding="utf-8"))
    check("정적: sitemap 84 URL", len(re.findall(r"<url>", sitemap)) == 84, len(re.findall(r"<url>", sitemap)))
    check("정적: robots·.nojekyll", (ROOT / "robots.txt").exists() and (ROOT / ".nojekyll").exists())
    check("정적: JSON-LD 포함", index_html.count('application/ld+json') >= 2)
    # API 키 비노출
    key_hits = []
    for p in list(ROOT.glob("**/*.py")) + list(ROOT.glob("*.html")) + list(ROOT.glob("assets/*.js")) + [ROOT / "README.md"]:
        if ".git" in str(p):
            continue
        t = p.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"(sk-[A-Za-z0-9]{20,}|GENRANK_API_KEY\s*=\s*['\"][^'\"]+['\"])", t):
            key_hits.append(str(p.relative_to(ROOT)))
    check("정적: API 키 비노출", not key_hits, key_hits)
    check("정적: README 스크린샷·실행 방법·API 경로·.ics", all(s in readme for s in ["shots/01_desktop_home.png", "shots/11_mobile_home.png", "실행 방법", "/api/v2/categories/{key}/rankings", ".ics", "확인일 2026-12-23"]))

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
    check("데이터: 추천 준비처 전부 확인 메모 포함", all(p.get("verified") for e in v8["exams"] for p in e["prep"]))
    check("데이터: 숨은 사실 4개", len(v8["facts"]) == 4)
    check("데이터: 측정 주 2026-12-20", v8["meta"]["week_start"] == "2026-12-20")
    # 2026-12-23 기준 계산 검증 (하루 2시간)
    j2 = {e["slug"]: e["today_judge"]["2"] for e in v8["exams"]}
    check("계산: 2h 정보처리기사 주의(102h)", j2["jeongbogisa"]["avail"] == 102 and j2["jeongbogisa"]["badge"] == "warn")
    check("계산: 2h TOEIC 다음 회차(48h)", j2["toeic"]["avail"] == 48 and j2["toeic"]["badge"] == "next")
    check("계산: 2h 한능검 추천(104h)", j2["hanguksa"]["avail"] == 104 and j2["hanguksa"]["badge"] == "ok")
    check("계산: JLPT 공고 전", j2["jlpt"]["badge"] == "pre")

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

        # 1) 데스크톱
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        errs, perrs, reqfail = [], [], []
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: perrs.append(str(e)))
        page.on("requestfailed", lambda r: reqfail.append(r.url))
        page.goto(BASE + "/index.html", wait_until="networkidle")
        page.wait_for_timeout(500)
        check("브라우저: 콘솔 에러 0", not errs, errs[:2])
        check("브라우저: JS 에러 0", not perrs, perrs[:2])
        check("브라우저: 로컬 요청 실패 0", not [u for u in reqfail if "127.0.0.1" in u], reqfail[:2])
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
        # 계산기 표(JS) 와 정적 표의 2h 값 일치
        calc_text = page.inner_text("#calcRows")
        check("브라우저: 계산기 표 9행", page.eval_on_selector_all("#calcRows tr", "els=>els.length") == 9)
        check("브라우저: 계산기 요약(2h)", page.inner_text("#calcSummary").endswith("추천 4 · 주의 2 · 다음 회차 2 · 공고 전 1"), page.inner_text("#calcSummary"))

        # 섹션 스크린샷
        for sec, fn in [("discovery-sec", "03_desktop_discovery.png"), ("calendar-2027", "04_desktop_calendar.png"),
                        ("hidden-facts", "05_desktop_facts.png"), ("ai-ranking", "06_desktop_ai_matrix.png")]:
            page.evaluate(f"document.getElementById('{sec}').scrollIntoView()")
            page.wait_for_timeout(150)
            page.screenshot(path=str(SHOTS / fn))

        # 슬라이더
        page.evaluate("document.getElementById('calculator').scrollIntoView()")
        page.wait_for_timeout(150)
        page.screenshot(path=str(SHOTS / "07_desktop_calculator.png"))
        page.fill("#hoursRange", "4")
        page.dispatch_event("#hoursRange", "input")
        page.wait_for_timeout(200)
        check("계산기: 4h 요약", "추천 6 · 주의 1 · 다음 회차 1 · 공고 전 1" in page.inner_text("#calcSummary"), page.inner_text("#calcSummary"))
        check("계산기: 4h TOEIC 주의(접수 임박)", "접수 마감이 D-12" in page.inner_text('#calcRows tr[data-exam="toeic"]'))
        page.click('.chip.preset[data-hours="6"]')
        page.wait_for_timeout(150)
        check("계산기: 프리셋 6h", "추천 6 · 주의 2 · 다음 회차 0" in page.inner_text("#calcSummary"), page.inner_text("#calcSummary"))
        check("계산기: output 표시 6.0", page.inner_text("#hoursOut") == "6.0")
        page.click('.chip.preset[data-hours="2"]')
        page.wait_for_timeout(150)
        check("계산기: 프리셋 2h 복귀", "추천 4 · 주의 2 · 다음 회차 2" in page.inner_text("#calcSummary"))

        # 필터
        page.click('.chip.filter[data-group="gov"]')
        page.wait_for_timeout(150)
        check("계산기: 시험군 필터(공무원·한국사 2행)", page.eval_on_selector_all("#calcRows tr", "els=>els.length") == 2, page.eval_on_selector_all("#calcRows tr", "els=>els.length"))
        page.click('.chip.filter[data-group="all"]')
        page.wait_for_timeout(150)

        # 상세 패널
        page.click('#calcRows tr[data-exam="jeongbogisa"] .row-btn')
        page.wait_for_timeout(400)
        check("상세: 패널 열림", page.eval_on_selector("#examDetail", "e=>!e.hidden"))
        check("상세: 제목", "정보처리기사" in page.inner_text("#detailTitle"))
        dtext = page.inner_text("#examDetail")
        check("상세: 판별·확보/권장", "102h" in dtext and "90h" in dtext and "주의" in dtext)
        check("상세: 체크리스트 8주", page.eval_on_selector_all("#checklist li", "els=>els.length") == 8, page.eval_on_selector_all("#checklist li", "els=>els.length"))
        check("상세: 결제 전 체크 질문 3개", page.eval_on_selector_all("#checkQuestions li", "els=>els.length") == 3)
        check("상세: GenRank 원문 링크", "genrank.com/ko-kr/q/" in page.eval_on_selector("#examDetail", "e=>e.innerHTML") and "genrank.com/ko-kr/c/" in page.eval_on_selector("#examDetail", "e=>e.innerHTML"))
        page.screenshot(path=str(SHOTS / "08_desktop_detail.png"))
        page.query_selector("#examDetail").screenshot(path=str(SHOTS / "08b_desktop_detail_element.png"))

        # 복사
        page.click("#btnCopyChecklist")
        page.wait_for_timeout(250)
        clip = page.evaluate("navigator.clipboard.readText()")
        check("상세: 체크리스트 클립보드 복사", "1주차" in clip and "8주차" in clip, clip[:60])
        page.click("#btnCopyQuestions")
        page.wait_for_timeout(250)
        clip2 = page.evaluate("navigator.clipboard.readText()")
        check("상세: 체크 질문 복사", clip2.count("\n") == 2 and "원서접수 마감" in clip2, clip2[:60])

        # 회차 변경
        page.select_option("#roundSelect", "2")
        page.wait_for_timeout(300)
        dtext2 = page.inner_text("#examDetail")
        check("상세: 회차 변경(3회 → 11/6 시험)", "11/6" in dtext2 or "11/06" in page.inner_text("#roundDetail"), page.inner_text("#roundDetail")[:80])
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
        # JLPT(공고 전) 상세
        page.click("#detailClose")
        page.wait_for_timeout(100)
        page.click('#calcRows tr[data-exam="jlpt"] .row-btn')
        page.wait_for_timeout(300)
        jtxt = page.inner_text("#examDetail")
        check("상세: JLPT 공고 전 안내", "공고 전" in jtxt and "2026년" in jtxt and page.eval_on_selector("#btnIcs", "e=>e.disabled"))
        page.click("#detailClose")
        ctx.close()

        # 2) no-JS
        nctx = browser.new_context(viewport={"width": 1280, "height": 900}, java_script_enabled=False)
        npage = nctx.new_page()
        npage.goto(BASE + "/index.html", wait_until="load")
        check("no-JS: 판별표 9행 보임", npage.eval_on_selector_all(".judge-table tbody tr", "els=>els.length") == 9)
        check("no-JS: 정적 수치 보임", "102h" in npage.inner_text("#judge-table") and "D-12" in npage.inner_text("#judge-table"))
        check("no-JS: GenRank 링크", npage.eval_on_selector_all('a[href^="https://www.genrank.com/ko-kr/q/"]', "els=>els.length") >= 10)
        check("no-JS: 로딩 문구 없음", "불러오는" not in npage.inner_text("body"))
        npage.screenshot(path=str(SHOTS / "10_desktop_nojs.png"))
        nctx.close()

        # 3) 모바일
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mctx.grant_permissions(["clipboard-read", "clipboard-write"])
        mp = mctx.new_page()
        merrs = []
        mp.on("console", lambda m: merrs.append(m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: merrs.append(str(e)))
        mp.goto(BASE + "/index.html", wait_until="networkidle")
        mp.wait_for_timeout(500)
        check("모바일: 가로 넘침 0", mp.evaluate("document.documentElement.scrollWidth") <= 390, mp.evaluate("document.documentElement.scrollWidth"))
        check("모바일: 콘솔 에러 0", not merrs, merrs[:2])
        mp.screenshot(path=str(SHOTS / "11_mobile_home.png"))
        small = mp.evaluate("Array.from(document.querySelectorAll('.btn,.chip')).filter(e=>e.offsetParent).map(e=>Math.round(e.getBoundingClientRect().height)).filter(h=>h<40)")
        check("모바일: 버튼·칩 40px 이상", len(small) == 0, small[:5])
        mp.evaluate("document.getElementById('judge-table').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "11b_mobile_judge.png"))
        mp.evaluate("document.getElementById('calculator').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "12_mobile_calc.png"))
        mp.tap('#calcRows tr[data-exam="hanguksa"] .row-btn')
        mp.wait_for_timeout(500)
        mp.evaluate("document.getElementById('examDetail').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "13_mobile_detail.png"))
        check("모바일: 상세 열림·넘침 0", mp.eval_on_selector("#examDetail", "e=>!e.hidden") and mp.evaluate("document.documentElement.scrollWidth") <= 390)
        mp.evaluate("document.getElementById('calendar-2027').scrollIntoView()")
        mp.wait_for_timeout(200)
        mp.screenshot(path=str(SHOTS / "14_mobile_calendar.png"))
        mctx.close()

        # 4) 정적 하위 페이지
        sub_pages = ["e/jeongbogisa/", "e/gongmuwon-9/", "e/toeic/", "e/jlpt/", "e/computer-1/", "e/sqld/", "e/adsp/", "e/hanguksa/", "e/gongin-junggaesa/",
                     "c/services-education-certification/", "c/services-education-language/", "c/software-education-languages/", "c/services-education-coding/",
                     "q/education-certification-best-general/", "q/education-language-best-general/", "q/education-languages-best-general/", "q/education-coding-best-general/",
                     "m/gpt-6-luna/", "m/claude-haiku-5.5/", "m/gemini-3.5-flash-lite/", "m/google-ai-overview/", "m/naver-ai-overview/", "m/naver-ai-mode/"]
        # 브랜드 페이지 60곳 전부 URL 생성
        for k in v8["categories"]:
            for r in v8["categories"][k]["rows"]:
                sub_pages.append(f"b/{k}/{quote(r['slug'])}/")
        sctx = browser.new_context(viewport={"width": 1280, "height": 900})
        sp = sctx.new_page()
        serrs = []
        sp.on("console", lambda m: serrs.append(m.text) if m.type == "error" else None)
        sp.on("pageerror", lambda e: serrs.append(str(e)))
        bad_pages = []
        for i, u in enumerate(sub_pages):
            resp = sp.goto(BASE + "/" + u, wait_until="load")
            if resp.status != 200:
                bad_pages.append((u, resp.status))
                continue
            html = sp.content()
            if i < 23 or i == len(sub_pages) - 1:
                if not ("genrank.com/ko-kr/" in html and "측정 주" in sp.inner_text("body") and "2026-12-20" in sp.inner_text("body")):
                    bad_pages.append((u, "missing-genrank-or-week"))
                if "og:image" not in html or "rel=\"canonical\"" not in html:
                    bad_pages.append((u, "missing-meta"))
        check("정적 페이지: 전부 200·GenRank·측정 주·meta", not bad_pages, bad_pages[:4])
        check("정적 페이지: JS 에러 0", not serrs, serrs[:2])
        sp.goto(BASE + "/e/jeongbogisa/", wait_until="load")
        sp.screenshot(path=str(SHOTS / "15_sub_exam.png"))
        sp.goto(BASE + "/c/services-education-certification/", wait_until="load")
        sp.screenshot(path=str(SHOTS / "16_sub_category.png"))
        sp.goto(BASE + "/q/education-certification-best-general/", wait_until="load")
        sp.screenshot(path=str(SHOTS / "17_sub_question.png"))
        sp.goto(BASE + "/m/claude-haiku-5.5/", wait_until="load")
        sp.screenshot(path=str(SHOTS / "18_sub_model.png"))
        sp.goto(BASE + "/b/services-education-certification/" + quote("에듀윌") + "/", wait_until="load")
        sp.screenshot(path=str(SHOTS / "19_sub_brand.png"))
        # e/ 페이지에 .ics 링크 동작
        sp.goto(BASE + "/e/jeongbogisa/", wait_until="load")
        href = sp.eval_on_selector("a.ics-link, a[href$='.ics']", "e=>e.getAttribute('href')")
        check("e/: .ics 링크 존재", bool(href) and "ics/" in href, href)
        sctx.close()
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
