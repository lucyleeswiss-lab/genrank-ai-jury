#!/usr/bin/env python3
"""AI 출처 에코 감사관 — 로컬 서버 + 헤드리스 Chromium(Playwright) UI 검증·스크린샷 스크립트

검증 범위
  · ① 출처 에코 감사(기본 탭): 출처 독립성 지수·등급·도메인 분포·AI별 인용 감사·원문 인용 스니펫·빈 상태·PNG 카드·링크 복사
  · ② 주간 급변 이상치 레이더: ±5위 이상 76건·신호(단일 AI 쏠림/대폭 변동/표본 밖 진입/감사 가능) 필터·카테고리 필터·급등/급락 필터·검색 0건 빈 상태
  · ③ 블라인드 근거 원문 검증: 브랜드·AI 이름 가림, 인용 도메인 다양성 비교 공개, 다시 하기, 빈 상태
  · ④ 출처 독립성 순위: 10개 주제 지수 순위 + 주간 급변 이상치 요약
  · 완성도: 느린 응답(>1.2초) 로딩 배너, AbortController 타임아웃, 요청 실패/HTTP/JSON 오류 배너 + 다시 불러오기,
            0건 빈 상태 + 필터 초기화
  · 정적 검사: API 키 비노출, 출처: GenRank.com·측정 주 표기, 구 버전 표현 제거, 모바일 390px 가로 넘침 없음

실행:
    python3 scripts/test_ui.py
결과:
    shots/*.png  +  shots/test_report.json
"""
import base64
import functools
import http.server
import json
import re
import socketserver
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots"
PORT = 8767          # 기본 정적 서버
SLOW_PORT = 8768     # jury_data.json 을 2.6초 늦게 응답 (느린 응답 → 로딩 배너)
HANG_PORT = 8769     # jury_data.json 을 12초 늦게 응답 (8초 AbortController 타임아웃)
BASE = f"http://127.0.0.1:{PORT}"

BANNED = ["배심원", "평결", "법정", "맞대결", "진영"]
EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u2700-\u27BF\u2605\u2B50]")

results = []


def check(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:400]})
    print(("PASS " if ok else "FAIL ") + name + ((" — " + str(detail)[:200]) if detail else ""))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class SlowHandler(QuietHandler):
    DELAY = 2.6

    def do_GET(self):
        if "jury_data.json" in self.path:
            time.sleep(self.DELAY)
        try:
            super().do_GET()
        except (BrokenPipeError, ConnectionResetError):
            pass


class HangHandler(QuietHandler):
    DELAY = 12.0

    def do_GET(self):
        if "jury_data.json" in self.path:
            time.sleep(self.DELAY)
        try:
            super().do_GET()
        except (BrokenPipeError, ConnectionResetError):
            pass


class ThreadingServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    SHOTS.mkdir(exist_ok=True)
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    slow = ThreadingServer(("127.0.0.1", SLOW_PORT), functools.partial(SlowHandler, directory=str(ROOT)))
    threading.Thread(target=slow.serve_forever, daemon=True).start()
    hang = ThreadingServer(("127.0.0.1", HANG_PORT), functools.partial(HangHandler, directory=str(ROOT)))
    threading.Thread(target=hang.serve_forever, daemon=True).start()

    console_errors = []
    page_errors = []
    failed_local = []

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------------- 데스크톱 ----------------
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True, permissions=["clipboard-read", "clipboard-write"])
        page = ctx.new_page()

        def on_console(m):
            if m.type == "error":
                console_errors.append(m.text)

        page.on("console", on_console)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("requestfailed", lambda r: failed_local.append(r.url) if "127.0.0.1" in r.url else None)

        page.goto(BASE + "/index.html", wait_until="networkidle")
        page.wait_for_selector("#auditVerdict", timeout=8000)
        check("JS 데이터 로드 후 정적 스냅샷(#staticSummary)은 숨김(중복 방지)", page.locator("#staticSummary").is_hidden())

        # 1. 초기 화면(기본 탭 = 출처 에코 감사) + 새 정체성
        check("초기 렌더(기본 탭): 출처 에코 감사 화면", page.locator("#auditVerdict").count() == 1 and page.locator("#view-audit").is_visible() and "79" in page.inner_text("#echoIndependence"), page.inner_text("#echoLevel"))
        check("페이지 제목 = AI 출처 에코 감사관 — 인용 편향·주간 급변·블라인드 근거 검증기",
              all(s in page.title() for s in ["AI 출처 에코 감사관", "인용 편향", "주간 급변", "블라인드 근거 검증기"]), page.title())
        hero_text = page.inner_text(".hero")
        check("히어로: 쓰는 사람·여는 순간·기존 대비·개선점 문구",
              all(k in hero_text for k in ["에디터", "구매자", "발행", "결제 직전", "지금까지는", "이 앱은"]) and "출처부터 감사" in hero_text, hero_text[:140].replace("\n", " "))
        check("히어로 '누가·언제' 카드 3개", page.locator(".hero-band .hb").count() == 3)
        cols = page.evaluate("() => getComputedStyle(document.querySelector('.hero-band')).gridTemplateColumns.split(' ').map(v => parseFloat(v))")
        check("v5 에디토리얼 비대칭 레이아웃 — 히어로 밴드 첫 항목이 넓은 2단 그리드", len(cols) == 2 and cols[0] > cols[1] * 1.15, cols)
        check("상단 출처 링크", page.locator(".topbar .src-link").count() == 1 and "출처: GenRank.com" in page.inner_text(".topbar .src-link"), page.inner_text(".topbar .src-link"))
        check("상단 측정 주 표시 (측정 주: 2026-12-20)", "측정 주: 2026-12-20" in page.inner_text("#weekTag").replace("\n", " "), page.inner_text("#weekTag").replace("\n", " "))
        footer = page.inner_text(".footer").replace("\n", " ")
        check("하단 출처·측정 주·공식 순위 아님 고지", "출처: GenRank.com" in footer and "측정 주: 2026-12-20" in footer and "공식 순위" in footer and "아닙니다" in footer, footer[:120])
        hist = page.inner_text("#heroStats").replace("\n", " ")
        check("히어로 통계 (60개 카테고리·10곳 인용 출처 감사·측정 주·GenRank.com)", all(k in hist for k in ["60", "10", "2026-12-20", "GenRank.com"]), hist[:160])
        check("초기 URL 동기화(기본 탭 audit, cat 쿼리)", "cat=services-restaurant-brands" in page.url and "tab=" not in page.url, page.url)
        tabs = page.locator(".tabs .tab").all_inner_texts()
        check("상단 탭 4개 (출처 감사·주간 급변·블라인드 검증·독립성 순위)",
              page.locator(".tabs .tab").count() == 4 and "출처 감사" in page.inner_text(".tabs .tab.is-active")
              and any("주간 급변" in x for x in tabs) and any("블라인드 검증" in x for x in tabs) and any("독립성 순위" in x for x in tabs), " | ".join(tabs))
        check("v5 이모지 아이콘 제거 — 탭 라벨 4개에 이모지 없음", not any(EMOJI_RE.search(x) for x in tabs), " | ".join(tabs))
        body_text = page.inner_text("body")
        check("v5 이모지 아이콘 제거 — 첫 화면 본문 전체에 이모지 없음", not EMOJI_RE.search(body_text), EMOJI_RE.findall(body_text)[:5])
        check("구 버전 표현 제거 (화면 본문에 금지 표현 없음)", not any(w in body_text for w in BANNED),
              [w for w in BANNED if w in body_text])
        check("본문에 '측정 주: 2026-12-20' 상시 표기", "측정 주: 2026-12-20" in body_text.replace("\n", " "))
        page.screenshot(path=str(SHOTS / "01_desktop_home_audit.png"), full_page=True)

        # 1-1. 출처 감사 상세
        check("출처 감사: 주제 칩 10개", page.locator("#auditPicker .pchip").count() == 10, page.inner_text("#auditPicker").replace("\n", " ")[:120])
        n_dd = page.locator(".dd-row").count()
        n_ai = page.locator(".ai-card").count()
        n_sn = page.locator(".snip-card").count()
        n_sc = page.locator(".snip-cits li a").count()
        check("출처 감사: 도메인 분포 12개·AI별 감사 카드 6개·원문 인용 스니펫 6개", n_dd == 12 and n_ai == 6 and n_sn == 6 and n_sc >= 10, f"domains={n_dd}, ai={n_ai}, snips={n_sn}, cit_links={n_sc}")
        snip_links = page.locator("#snippetPanel .snip-cits li a").count()
        snip_href = page.locator("#snippetPanel .snip-cits li a").first.get_attribute("href") or ""
        check("출처 감사: 원문 인용 스니펫 패널 제목·원문 링크(href)", "원문 인용 스니펫" in page.inner_text("#snippetPanel h3") and snip_links >= 10 and snip_href.startswith("http"), f"links={snip_links} first={snip_href[:60]}")
        c_links = page.eval_on_selector_all("#view-audit a[href]", "els => els.map(e => e.href).filter(h => h.startsWith('https://www.genrank.com/ko-kr/c/'))")
        q_links = page.eval_on_selector_all("#view-audit a[href]", "els => els.map(e => e.href).filter(h => h.startsWith('https://www.genrank.com/ko-kr/q/'))")
        check("v5 GenRank.com 연결 — 감사 화면 데이터 옆 카테고리 원본 링크(/ko-kr/c/{key}) 2개 이상", len(c_links) >= 2 and all("services-restaurant-brands" in u for u in c_links), c_links[:2])
        check("v5 GenRank.com 연결 — 질문 원본 링크(/ko-kr/q/{slug}) 직접 배치", len(q_links) >= 2 and any("restaurant-brands-best-general" in u for u in q_links), q_links[:2])
        ai_disp = page.evaluate("() => getComputedStyle(document.querySelector('.ai-audit-grid')).display")
        ai_cols = page.evaluate("() => getComputedStyle(document.querySelector('.ai-card')).gridTemplateColumns")
        snip_disp = page.evaluate("() => getComputedStyle(document.querySelector('.snip-grid')).display")
        check("v5 에디토리얼 레이아웃 — AI 감사·스니펫이 3열 카드 그리드가 아닌 원장형 행 목록", ai_disp in ("flex", "block") and len(ai_cols.split()) == 2 and snip_disp in ("flex", "block"), f"{ai_disp} | {ai_cols} | {snip_disp}")
        check("출처 감사: 외식 79점 '독립 출처 교차검증 우수'·최다 도메인 blog.naver.com 21.1%", "79" in page.inner_text("#echoIndependence") and "우수" in page.inner_text("#echoLevel") and "blog.naver.com" in page.inner_text("#auditVerdict") and "21.1%" in page.inner_text("#auditVerdict"), page.inner_text("#echoLevel"))

        # 1-2. 감사 리포트 PNG 저장
        with page.expect_download(timeout=8000) as dl:
            page.click("#btnPng")
        d = dl.value
        page.wait_for_selector("#cardModal img")
        page.wait_for_timeout(400)
        info = page.evaluate("""() => { const img = document.querySelector('#cardModal img'); const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0); return {w: img.naturalWidth, h: img.naturalHeight, data: c.toDataURL('image/png')}; }""")
        (SHOTS / "11_card_audit.png").write_bytes(base64.b64decode(info["data"].split(",", 1)[1]))
        check("감사 리포트 PNG 다운로드 (출처에코감사_…_79점.png · 1080×1350)", d.suggested_filename.endswith(".png") and "출처에코감사" in d.suggested_filename and info["w"] == 1080 and info["h"] == 1350, d.suggested_filename)
        page.screenshot(path=str(SHOTS / "12_desktop_png_modal.png"), full_page=False)
        page.click("#modalClose")
        check("PNG 미리보기 모달 닫기", page.locator("#cardModal").count() == 0)

        # 1-3. 링크 복사
        page.click("#btnCopy")
        page.wait_for_timeout(300)
        toast_txt = page.inner_text("#toast")
        clip = page.evaluate("() => navigator.clipboard.readText()")
        check("링크 복사 버튼 → 토스트/클립보드", "링크가 복사" in toast_txt and clip == page.url, f"{toast_txt[:40]} | {clip[:120]}")

        # 1-4. 주제 칩 전환 — 신용카드(67점 에코 주의)
        page.locator('#auditPicker .pchip[data-cat="services-financial-creditcards"]').click()
        page.wait_for_timeout(300)
        check("출처 감사: 신용카드 67점 '에코 주의'", "67" in page.inner_text("#echoIndependence") and "에코 주의" in page.inner_text("#echoLevel"), page.inner_text("#echoLevel"))
        audit_text = page.inner_text("#auditBody")
        check("출처 감사: '단일 도메인 집중' 플래그·Top 도메인 blog.naver.com", "단일 도메인 집중" in audit_text and "blog.naver.com" in audit_text, audit_text.count("blog.naver.com"))
        check("출처 감사: 주제 전환 시 URL cat 동기화", "cat=services-financial-creditcards" in page.url, page.url)
        c_links2 = page.eval_on_selector_all("#view-audit a[href]", "els => els.map(e => e.href).filter(h => h.startsWith('https://www.genrank.com/ko-kr/c/'))")
        check("v5 주제 전환 시 GenRank 카테고리 원본 링크도 해당 주제로 교체", len(c_links2) >= 2 and all("services-financial-creditcards" in u for u in c_links2), c_links2[:2])
        page.screenshot(path=str(SHOTS / "02_desktop_audit_echo_warn.png"), full_page=True)

        # 1-5. 출처 감사 0건(발언록 없는 주제) → 빈 상태 + 필터 초기화
        page.goto(f"{BASE}/index.html?tab=audit&cat=products-baby-toys", wait_until="networkidle")
        page.wait_for_selector("#auditEmpty")
        check("출처 감사 0건: 빈 상태 안내 + 필터 초기화 버튼", "0건" in page.inner_text("#auditEmpty") and page.locator("#btnAuditReset").count() == 1 and "필터 초기화" in page.inner_text("#btnAuditReset"), page.inner_text("#auditEmpty").replace("\n", " ")[:110])
        page.screenshot(path=str(SHOTS / "03_desktop_audit_empty.png"), full_page=True)
        page.click("#btnAuditReset")
        page.wait_for_selector("#auditVerdict")
        check("출처 감사 필터 초기화 → 감사 가능한 첫 주제(외식)로 이동", "cat=services-restaurant-brands" in page.url and page.locator("#auditVerdict").count() == 1, page.url)

        # ---------------- ② 주간 급변 이상치 레이더 ----------------
        page.goto(f"{BASE}/index.html?tab=wow", wait_until="networkidle")
        page.wait_for_selector("#wowList .wow-row")
        n_wow = page.locator("#wowList .wow-row").count()
        check("주간 급변 탭: 전역 목록(±5위 이상 76건)", n_wow == 76 and "76" in page.inner_text("#wowCount"), f"{n_wow}건 / {page.inner_text('#wowCount')}")
        check("주간 급변 탭: 급등·급락 패널 + 최대 급등/급락 요약", page.locator(".wow-panel").count() == 2 and "최대 급등" in page.inner_text("#wowBody") and "최대 급락" in page.inner_text("#wowBody"))
        check("주간 급변 탭: 신호 요약 칩 5개", page.locator(".sig-summary [data-wowsig]").count() == 5, page.inner_text(".sig-summary").replace("\n", " ")[:160])
        check("주간 급변 탭 URL tab=wow", "tab=wow" in page.url, page.url)
        wc_links = page.locator("#wowList a.wr-cat").count()
        wb_links = page.locator("#wowList a.wr-name").count()
        wc_href = page.locator("#wowList a.wr-cat").first.get_attribute("href") or ""
        wb_href = page.locator("#wowList a.wr-name").first.get_attribute("href") or ""
        check("v5 주간 급변 — 76건 각 행에 카테고리(/ko-kr/c/)·브랜드(/ko-kr/e/) GenRank 원본 링크", wc_links == 76 and wb_links == 76 and wc_href.startswith("https://www.genrank.com/ko-kr/c/") and wb_href.startswith("https://www.genrank.com/ko-kr/e/"), f"{wc_links}/{wb_links} {wc_href[:50]} {wb_href[:50]}")
        wbody = page.inner_text("#view-wow")
        check("v5 주간 급변 화면 이모지 없음", not EMOJI_RE.search(wbody), EMOJI_RE.findall(wbody)[:5])
        page.screenshot(path=str(SHOTS / "04_desktop_wow_tab.png"), full_page=True)

        # 신호 필터
        page.click('[data-wowsig="single"]')
        page.wait_for_timeout(300)
        check("신호 필터 '⚠️ 단일 AI 쏠림' → 16건", page.locator("#wowList .wow-row").count() == 16 and "16 / 76" in page.inner_text("#wowCount"), page.inner_text("#wowCount"))
        first_row = page.locator("#wowList .wow-row").first.inner_text().replace("\n", " ")
        check("단일 AI 쏠림 행: 신호 배지·최다 언급 AI 표시", page.locator("#wowList .sig-single").count() >= 1 and "단일 AI 쏠림" in first_row and "최다 언급 AI" in first_row, first_row[:140])
        page.screenshot(path=str(SHOTS / "05_desktop_wow_single.png"), full_page=True)
        page.click('[data-wowsig="big"]')
        page.wait_for_timeout(250)
        n_big = page.locator("#wowList .wow-row").count()
        page.click('[data-wowsig="new"]')
        page.wait_for_timeout(250)
        n_new = page.locator("#wowList .wow-row").count()
        page.click('[data-wowsig="audited"]')
        page.wait_for_timeout(250)
        n_aud = page.locator("#wowList .wow-row").count()
        check("신호 필터: 대폭 변동 23건 · 전주 15위 밖 진입 52건 · 인용 출처 감사 가능 12건", n_big == 23 and n_new == 52 and n_aud == 12, f"big={n_big}, new={n_new}, audited={n_aud}")
        check("인용 출처 감사 가능 행: '출처 감사 가능' 배지·'출처 감사 보기' 버튼", page.locator("#wowList .sig-audit").count() >= 1 and page.locator("#wowList [data-audit-cat]").count() == 12, f"{page.locator('#wowList [data-audit-cat]').count()} buttons")
        page.click('[data-wowsig="all"]')
        page.wait_for_timeout(250)

        # 유형(급등/급락) 필터
        page.click('[data-wowdir="up"]')
        page.wait_for_timeout(250)
        n_up = page.locator("#wowList .wow-row").count()
        page.click('[data-wowdir="down"]')
        page.wait_for_timeout(250)
        n_down = page.locator("#wowList .wow-row").count()
        check("유형 필터: ▲ 급등 65건 · ▼ 급락 11건", n_up == 65 and n_down == 11, f"up={n_up}, down={n_down}")
        page.click('[data-wowdir="all"]')
        page.wait_for_timeout(250)

        # 카테고리 필터
        page.select_option("#wowCat", "services-financial-creditcards")
        page.wait_for_timeout(300)
        check("카테고리 필터 '신용카드' → 3건", page.locator("#wowList .wow-row").count() == 3 and "3 / 76" in page.inner_text("#wowCount"), page.inner_text("#wowCount"))
        check("신용카드 급변 행에 출처 감사 가능 배지(독립성 67점)", page.locator("#wowList .sig-audit").count() == 3 and "67점" in page.inner_text("#wowList"), page.locator("#wowList .sig-audit").first.inner_text())
        page.select_option("#wowCat", "all")
        page.wait_for_timeout(250)

        # 검색 필터 + 0건 빈 상태 + 필터 초기화
        page.fill("#wowQuery", "청소기")
        page.wait_for_timeout(300)
        n_cleaner = page.locator("#wowList .wow-row").count()
        check("주간 급변 검색 '청소기' → 좁힘", 1 <= n_cleaner < n_wow and page.input_value("#wowQuery") == "청소기", f"{n_cleaner}건")
        page.fill("#wowQuery", "zzzz없는브랜드")
        page.wait_for_timeout(300)
        check("주간 급변 필터 0건 → 빈 상태 + 필터 초기화 버튼", page.locator("#wowEmpty").count() == 1 and "0건" in page.inner_text("#wowEmpty") and page.locator("#btnWowReset").count() == 1 and "필터 초기화" in page.inner_text("#btnWowReset"), page.inner_text("#wowEmpty").replace("\n", " ")[:90])
        page.screenshot(path=str(SHOTS / "06_desktop_wow_empty.png"), full_page=True)
        page.click("#btnWowReset")
        page.wait_for_selector("#wowList .wow-row")
        check("주간 급변 필터 초기화 → 76건 복원", page.locator("#wowList .wow-row").count() == 76 and page.input_value("#wowQuery") == "", page.inner_text("#wowCount"))

        # 급변 항목 '출처 감사 보기' → 감사 화면 이동
        page.select_option("#wowCat", "services-financial-creditcards")
        page.wait_for_timeout(300)
        page.locator("#wowList [data-audit-cat]").first.click()
        page.wait_for_selector("#auditVerdict")
        check("급변 항목 '출처 감사 보기' → 해당 카테고리 감사 화면 이동", page.locator("#view-audit").is_visible() and "cat=services-financial-creditcards" in page.url and "tab=wow" not in page.url, page.url)

        # ---------------- ③ 블라인드 근거 원문 검증 ----------------
        page.goto(f"{BASE}/index.html?tab=blind&cat=services-financial-creditcards", wait_until="networkidle")
        page.wait_for_selector("#blindGrid button.blind-card")
        pre_text = page.inner_text("#blindGrid")
        check("블라인드: 답변 6개·선택 전 브랜드 가림", page.locator("#blindGrid button.blind-card").count() == 6 and "신한카드" not in pre_text and "삼성 iD" not in pre_text and "브랜드A" in pre_text, pre_text[:120].replace("\n", " "))
        check("블라인드: 선택 전 AI 이름 숨김", all(x not in pre_text for x in ["Claude", "GPT", "네이버", "Google", "Gemini"]))
        check("블라인드: 마스킹 하이라이트·답변별 인용 도메인 개수 표시", page.locator("#blindGrid .bc-excerpt mark").count() >= 1 and "인용 도메인" in pre_text and "가장 타당한 근거" in page.inner_text(".blind-intro"))
        page.screenshot(path=str(SHOTS / "07_desktop_blind_question.png"), full_page=True)
        first_pick = page.locator("#blindGrid button.blind-card").first.get_attribute("data-pick")
        page.locator("#blindGrid button.blind-card").first.click()
        page.wait_for_selector("#blindResult")
        rev_text = page.inner_text("#blindGrid")
        res_text = page.inner_text("#blindResult")
        check("블라인드: 선택 후 정체·추천 브랜드 공개", page.locator("#blindGrid .blind-card.is-revealed").count() == 6 and "Claude" in rev_text and "추천 브랜드" in rev_text and page.locator("#blindGrid .blind-card.is-picked").count() == 1, rev_text[:100].replace("\n", " "))
        check("블라인드: 결과 요약(인용 도메인 다양성 비교·정체 공개)", "고른 답변" in res_text and "인용 도메인" in res_text and "정체 공개" in res_text, res_text.replace("\n", " ")[:120])
        pick_short = page.locator("#blindGrid .blind-card.is-picked .bc-ai").inner_text()
        check("블라인드: 내가 고른 답변 표시", bool(pick_short) and "내 선택" in page.inner_text("#blindGrid"), pick_short)
        bbody = page.inner_text("#view-blind")
        check("v5 블라인드 화면 이모지 없음·GenRank 원본 링크(카테고리·질문)", not EMOJI_RE.search(bbody) and page.locator("#view-blind a[href^='https://www.genrank.com/ko-kr/c/']").count() >= 1 and page.locator("#view-blind a[href^='https://www.genrank.com/ko-kr/q/']").count() >= 1)
        page.screenshot(path=str(SHOTS / "08_desktop_blind_revealed.png"), full_page=True)
        page.click("#btnBlindAgain")
        page.wait_for_selector("#blindGrid button.blind-card")
        check("블라인드: 다시 하기 → 다시 가림 상태", page.locator("#blindGrid button.blind-card").count() == 6 and page.locator("#blindResult").count() == 0)

        # 줄임형 브랜드명 마스킹 (외식: 교촌치킨 → 교촌, BBQ, bhc)
        page.goto(f"{BASE}/index.html?tab=blind&cat=services-restaurant-brands", wait_until="networkidle")
        page.wait_for_selector("#blindGrid button.blind-card")
        pre2 = page.inner_text("#blindGrid")
        check("블라인드: 줄임형 브랜드명도 가림 (교촌·BBQ·bhc·맘스터치)", all(x not in pre2 for x in ["교촌", "BBQ", "bhc", "맘스터치"]) and "브랜드A" in pre2, pre2[:100].replace("\n", " "))

        # 블라인드 0건(발언록 없는 주제)
        page.goto(f"{BASE}/index.html?tab=blind&cat=products-baby-toys", wait_until="networkidle")
        page.wait_for_selector("#blindEmpty")
        check("블라인드 0건: 빈 상태 + 필터 초기화 버튼", "0건" in page.inner_text("#blindEmpty") and page.locator("#btnBlindReset").count() == 1 and "필터 초기화" in page.inner_text("#btnBlindReset"), page.inner_text("#blindEmpty").replace("\n", " ")[:100])
        page.screenshot(path=str(SHOTS / "09_desktop_blind_empty.png"), full_page=True)
        page.click("#btnBlindReset")
        page.wait_for_selector("#blindGrid .blind-card")
        check("블라인드 필터 초기화 → 감사 가능한 주제로 이동", page.locator("#blindGrid .blind-card").count() == 6, page.url)

        # ---------------- ④ 출처 독립성 순위 + 주간 급변 이상치 요약 ----------------
        page.goto(f"{BASE}/index.html?tab=rank", wait_until="networkidle")
        page.wait_for_selector(".rank-row")
        first_rank = page.locator(".rank-row").first.inner_text().replace("\n", " ")
        last_rank = page.locator(".rank-row").last.inner_text().replace("\n", " ")
        check("독립성 순위: 10개 주제·지수 내림차순 (1위 쇼핑·오픈마켓 88 · 10위 커피 64)", page.locator(".rank-row").count() == 10 and "쇼핑·오픈마켓" in first_rank and "88" in first_rank and "커피" in last_rank and "64" in last_rank, first_rank[:60] + " / " + last_rank[:60])
        sum_text = page.inner_text("#anomalySummary").replace("\n", " ")
        check("독립성 순위: 주간 급변 이상치 요약 (76건 · 단일 AI 쏠림 16 · 대폭 23 · 표본 밖 52 · 감사 가능 12)", all(k in sum_text for k in ["76건", "단일 AI 쏠림", "대폭 변동", "16", "23", "52", "12"]) and "급변" in sum_text, sum_text[:140])
        check("독립성 순위 URL tab=rank", "tab=rank" in page.url, page.url)
        rc_links = page.locator(".rank-row a.rk-name[href^='https://www.genrank.com/ko-kr/c/']").count()
        check("v5 독립성 순위 — 10개 주제 각 행에 카테고리 GenRank 원본 링크·정적 감사 페이지 링크", rc_links == 10 and page.locator(".rank-row a.gr-local").count() == 10, f"{rc_links} / {page.locator('.rank-row a.gr-local').count()}")
        rbody = page.inner_text("#view-rank")
        check("v5 독립성 순위 화면 이모지 없음", not EMOJI_RE.search(rbody), EMOJI_RE.findall(rbody)[:5])
        page.screenshot(path=str(SHOTS / "10_desktop_rank.png"), full_page=True)
        page.click("#btnRankToWow")
        page.wait_for_selector("#wowList .wow-row")
        check("독립성 순위 '주간 급변 전체 보기' → 주간 급변 탭", page.locator("#view-wow").is_visible() and "tab=wow" in page.url, page.url)
        page.click("#tab-rank")
        page.wait_for_selector(".rank-row")
        page.locator(".rank-row [data-audit-cat]").first.click()
        page.wait_for_selector("#auditVerdict")
        check("독립성 순위 '감사 보기' → 해당 주제 감사 화면 (88점)", page.locator("#view-audit").is_visible() and "88" in page.inner_text("#echoIndependence") and "tab=rank" not in page.url, page.inner_text("#echoLevel"))

        # 딥링크 복원
        page.goto(f"{BASE}/index.html?tab=blind&cat=places-accommodations", wait_until="networkidle")
        page.wait_for_selector("#blindGrid button.blind-card")
        check("딥링크 복원 (tab=blind&cat=호텔·숙박)", page.locator("#view-blind").is_visible() and page.locator("#blindGrid button.blind-card").count() == 6 and "places-accommodations" in page.url, page.url)
        ctx.close()

        # ---------------- 완성도: 느린 응답 로딩 배너 (2.6초 지연 서버) ----------------
        lctx = browser.new_context(viewport={"width": 1280, "height": 900})
        lp = lctx.new_page()
        lp.on("console", lambda m: console_errors.append("slow: " + m.text) if m.type == "error" else None)
        lp.on("pageerror", lambda e: page_errors.append("slow: " + str(e)))
        lp.goto(f"http://127.0.0.1:{SLOW_PORT}/index.html", wait_until="domcontentloaded")
        lp.wait_for_timeout(1400)
        loading_visible = lp.locator("#loadBanner").is_visible()
        loading_text = lp.inner_text("#loadBanner") if loading_visible else ""
        check("느린 응답(>1.2초): 로딩 배너 '데이터를 불러오는 중입니다...'", loading_visible and "데이터를 불러오는 중입니다" in loading_text, loading_text.replace("\n", " ")[:80])
        lp.screenshot(path=str(SHOTS / "13_loading_banner.png"), full_page=False)
        lp.wait_for_selector("#auditVerdict", timeout=8000)
        lp.wait_for_timeout(200)
        check("로딩 완료 후 배너 숨김", lp.locator("#loadBanner").is_hidden() and lp.locator("#auditVerdict").count() == 1)
        lctx.close()

        # ---------------- 완성도: 요청 실패 → 오류 배너 + 다시 불러오기 ----------------
        ectx = browser.new_context(viewport={"width": 1280, "height": 900})
        ep = ectx.new_page()
        ep.on("pageerror", lambda e: page_errors.append("err: " + str(e)))
        ep.route("**/data/jury_data.json", lambda route: route.abort("failed"))
        ep.goto(BASE + "/index.html", wait_until="domcontentloaded")
        ep.wait_for_selector("#errorBanner:not([hidden])", timeout=6000)
        err_text = ep.inner_text("#errorBanner")
        check("요청 실패: 오류 배너 + 사유 + 다시 불러오기 버튼", "데이터 요청이 실패했습니다" in err_text and ep.locator("#btnRetry").count() == 1, err_text.replace("\n", " ")[:110])
        check("오류 시 본문(히어로·뷰) 숨김", ep.locator(".hero").is_hidden())
        ep.screenshot(path=str(SHOTS / "14_error_network.png"), full_page=False)
        ep.unroute("**/data/jury_data.json")
        ep.click("#btnRetry")
        ep.wait_for_selector("#auditVerdict", timeout=8000)
        check("다시 불러오기 → 정상 복구", ep.locator("#errorBanner").is_hidden() and ep.locator("#auditVerdict").count() == 1 and ep.locator("#hero").is_visible())

        # HTTP 오류
        ep.route("**/data/jury_data.json", lambda route: route.fulfill(status=500, content_type="text/plain", body="server error"))
        ep.reload(wait_until="domcontentloaded")
        ep.wait_for_selector("#errorBanner:not([hidden])", timeout=6000)
        check("HTTP 500: 오류 배너에 상태 코드 표시", "HTTP 500" in ep.inner_text("#errorBanner") and ep.locator("#btnRetry").count() == 1, ep.inner_text("#errorTitle"))
        ep.unroute("**/data/jury_data.json")

        # JSON 오류
        ep.route("**/data/jury_data.json", lambda route: route.fulfill(status=200, content_type="application/json", body="{broken json"))
        ep.reload(wait_until="domcontentloaded")
        ep.wait_for_selector("#errorBanner:not([hidden])", timeout=6000)
        check("JSON 파싱 오류: 오류 배너 표시", "데이터 형식이 올바르지 않습니다" in ep.inner_text("#errorBanner"), ep.inner_text("#errorTitle"))
        ep.unroute("**/data/jury_data.json")
        ep.click("#btnRetry")
        ep.wait_for_selector("#auditVerdict", timeout=8000)
        check("JSON 오류 후 다시 불러오기 → 복구", ep.locator("#auditVerdict").count() == 1 and ep.locator("#errorBanner").is_hidden())
        ectx.close()

        # ---------------- 완성도: AbortController 타임아웃 (8초) ----------------
        tctx = browser.new_context(viewport={"width": 1280, "height": 900})
        tp = tctx.new_page()
        tp.on("pageerror", lambda e: page_errors.append("timeout: " + str(e)))
        t0 = time.time()
        tp.goto(f"http://127.0.0.1:{HANG_PORT}/index.html", wait_until="domcontentloaded")
        tp.wait_for_timeout(1400)
        check("타임아웃 대기 중: 로딩 배너 유지", tp.locator("#loadBanner").is_visible())
        tp.wait_for_selector("#errorBanner:not([hidden])", timeout=12000)
        elapsed = time.time() - t0
        check("AbortController 타임아웃(8초): '응답이 너무 늦습니다' 오류 배너", "응답이 너무 늦습니다" in tp.inner_text("#errorBanner") and 7.0 <= elapsed <= 11.5, f"{elapsed:.1f}s · {tp.inner_text('#errorTitle')}")
        tp.screenshot(path=str(SHOTS / "15_error_timeout.png"), full_page=False)
        tp.route("**/data/jury_data.json", lambda route: route.fulfill(path=str(ROOT / "data" / "jury_data.json"), content_type="application/json"))
        tp.click("#btnRetry")
        tp.wait_for_selector("#auditVerdict", timeout=8000)
        check("타임아웃 후 다시 불러오기 → 복구", tp.locator("#errorBanner").is_hidden() and tp.locator("#auditVerdict").count() == 1)
        tctx.close()

        # ---------------- 모바일 390px ----------------
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, accept_downloads=True)
        mp = mctx.new_page()
        mp.on("console", lambda m: console_errors.append("mobile: " + m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: page_errors.append("mobile: " + str(e)))
        mp.goto(BASE + "/index.html", wait_until="networkidle")
        mp.wait_for_selector("#auditVerdict")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 첫 화면(출처 감사, 탭 4개)", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "16_mobile_audit.png"), full_page=True)

        mp.click("#tab-wow")
        mp.wait_for_selector("#wowList .wow-row")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 주간 급변 탭", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "17_mobile_wow.png"), full_page=True)

        mp.click("#tab-blind")
        mp.wait_for_selector("#blindGrid .blind-card")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 블라인드 검증", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "18_mobile_blind.png"), full_page=True)

        mp.click("#tab-rank")
        mp.wait_for_selector(".rank-row")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 독립성 순위", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "19_mobile_rank.png"), full_page=True)
        mctx.close()

        # ---------------- JS 비활성: 정적 index.html만으로 핵심 감사 결과가 보이는지 ----------------
        nctx = browser.new_context(viewport={"width": 1280, "height": 900}, java_script_enabled=False)
        np = nctx.new_page()
        np.goto(BASE + "/index.html", wait_until="load")
        st = np.inner_text("#staticSummary")
        check("v5 JS 실행 전 정적 HTML에 핵심 감사 결과 노출 (외식 79·신용카드 67·주간 급변 76건)",
              np.locator("#staticSummary").is_visible() and all(k in st for k in ["79", "67", "76건", "16건", "23건", "52건", "12건", "급등 65", "급락 11", "88", "64"]),
              st[:100].replace("\n", " "))
        np.locator("#staticSummary").scroll_into_view_if_needed()
        np.wait_for_timeout(200)
        np.screenshot(path=str(SHOTS / "20_static_nojs_summary.png"), full_page=False)
        np.goto(BASE + "/c/services-financial-creditcards/index.html", wait_until="load")
        cbody = np.inner_text("body")
        check("v5 정적 카테고리 페이지(JS 없이) — 신용카드 67점·에코 주의·GenRank 원본 링크",
              "67" in cbody and "에코 주의" in cbody and np.locator('a[href*="genrank.com/ko-kr/c/services-financial-creditcards"]').count() >= 1,
              cbody[:80].replace("\n", " "))
        np.screenshot(path=str(SHOTS / "21_static_category_creditcards.png"), full_page=False)
        np.goto(BASE + "/q/restaurant-brands-best-general/index.html", wait_until="load")
        qbody = np.inner_text("body")
        check("v5 정적 질문 페이지(JS 없이) — 6개 AI 원문 응답·인용 출처·독립성 지수 79",
              np.locator(".resp").count() == 6 and "출처 독립성 지수" in qbody and "79" in qbody and "출처: GenRank.com" in qbody,
              f"resp={np.locator('.resp').count()}")
        np.screenshot(path=str(SHOTS / "22_static_question.png"), full_page=False)
        nctx.close()
        browser.close()

    httpd.shutdown()
    slow.shutdown()
    hang.shutdown()

    # ---------------- 정적 검사: API 키 비노출·출처·측정 주 표기·구 표현 제거 ----------------
    idx = (ROOT / "index.html").read_text(encoding="utf-8")
    appj = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    data_text = (ROOT / "data" / "jury_data.json").read_text(encoding="utf-8")[:200000]
    fetchs = (ROOT / "scripts" / "fetch_genrank.py").read_text(encoding="utf-8")
    api_ok = ("GENRANK_API_KEY" not in idx and "GENRANK_API_KEY" not in appj and "api_key" not in data_text.lower()
              and "os.environ" in fetchs and "GENRANK_API_KEY" in fetchs)
    check("API 키 비노출 (HTML/JS/JSON에 키 없음, 수집 스크립트는 환경변수만)", api_ok)
    check("출처: GenRank.com·측정 주 표기 유지 (HTML)", "출처: GenRank.com" in idx and "측정 주" in idx and "측정 주: 2026-12-20" in idx)
    banned_hits = {f: [w for w in BANNED if w in txt] for f, txt in [("index.html", idx), ("app.js", appj), ("README.md", readme)]}
    check("구 버전 표현 제거 (HTML/JS/README에 금지 표현 없음)", all(not v for v in banned_hits.values()), banned_hits)
    check("구 버전 탭 제거 (tab-verdict·view-verdict·modeVs 없음)", all(k not in idx for k in ["tab-verdict", "view-verdict"]) and "modeVs" not in idx and "modeVs" not in appj)
    check("README 첫 문단에 쓰는 사람·여는 순간·기존 방식·개선점 명시", all(k in readme.split("\n---")[0] for k in ["에디터", "구매자", "발행", "결제 직전", "지금까지는", "이 앱은"]))

    # ---------------- v5 정적 검사: 이모지 제거·정적 스냅샷·GenRank 링크·API 경로 표·정적 페이지·OG 이미지 ----------------
    check("v5 index.html·app.js·README에 이모지 아이콘 없음(정적)", not EMOJI_RE.search(idx) and not EMOJI_RE.search(appj) and not EMOJI_RE.search(readme),
          {"idx": EMOJI_RE.findall(idx)[:3], "app": EMOJI_RE.findall(appj)[:3], "readme": EMOJI_RE.findall(readme)[:3]})
    check("v5 정적 index.html에 JS 없이 보이는 실제 수치 (외식 79·신용카드 67·76건·16·23·52·12·65·11·순위 88→64)",
          all(k in idx for k in ['id="staticSummary"', "출처 독립성 지수 · 외식 프랜차이즈", "<strong>79</strong>", "<strong>67</strong>", "76건", "급등 65", "급락 11", "16건", "23건", "52건", "12건", "쇼핑·오픈마켓", "88", "커피", "64"]),
          [k for k in ["<strong>79</strong>", "<strong>67</strong>", "76건", "급등 65", "급락 11", "16건", "23건", "52건", "12건"] if k not in idx])
    idx_c = idx.count("https://www.genrank.com/ko-kr/c/")
    check("v5 정적 index.html에 GenRank.com 원본 링크 직접 배치 (카테고리 /ko-kr/c/ 12개 이상·질문 /ko-kr/q/)",
          idx_c >= 12 and "https://www.genrank.com/ko-kr/q/restaurant-brands-best-general" in idx, f"c={idx_c}")
    check("v5 README에 사용한 GenRank API v2 경로 목록 표",
          all(k in readme for k in ["API v2 경로", "GET /api/v2/categories", "GET /api/v2/models", "GET /api/v2/runs",
                                    "/categories/{key}/matrix", "/categories/{key}/rankings", "/categories/{key}/questions", "/questions/{slug}/results"]),
          "경로 표 확인")
    check("v5 README에 정적 페이지·검색 노출(og:image·sitemap·robots) 안내", all(k in readme for k in ["build_static_pages.py", "og-image.png", "sitemap.xml", "robots.txt"]))
    check("v5 index.html 메타: og:image·canonical·description·og:title", all(k in idx for k in ["og:image", "assets/og-image.png", 'rel="canonical"', 'name="description"', 'property="og:title"']))
    cat_pages = list((ROOT / "c").glob("*/index.html"))
    q_pages = list((ROOT / "q").glob("*/index.html"))
    smap = (ROOT / "sitemap.xml").read_text(encoding="utf-8") if (ROOT / "sitemap.xml").exists() else ""
    check("v5 정적 카테고리 60곳·질문 10곳 페이지 + sitemap(71 URL)·robots.txt·.nojekyll",
          len(cat_pages) == 60 and len(q_pages) == 10 and smap.count("<loc>") == 71 and (ROOT / "robots.txt").exists() and (ROOT / ".nojekyll").exists(),
          f"c={len(cat_pages)} q={len(q_pages)} loc={smap.count('<loc>')}")
    cpage = (ROOT / "c" / "services-restaurant-brands" / "index.html").read_text(encoding="utf-8") if (ROOT / "c" / "services-restaurant-brands" / "index.html").exists() else ""
    qpage = (ROOT / "q" / "restaurant-brands-best-general" / "index.html").read_text(encoding="utf-8") if (ROOT / "q" / "restaurant-brands-best-general" / "index.html").exists() else ""
    check("v5 정적 카테고리 페이지: 출처 독립성 79·GenRank 원본 링크(/c/·/e/)·출처 표기",
          "79" in cpage and "출처 독립성 지수" in cpage and "https://www.genrank.com/ko-kr/c/services-restaurant-brands" in cpage
          and "https://www.genrank.com/ko-kr/e/" in cpage and "출처: GenRank.com" in cpage and "공식 순위" in cpage,
          cpage[:80])
    check("v5 정적 질문 페이지: 6개 AI 응답·인용 출처·질문 원본 링크",
          qpage.count('class="resp"') == 6 and "출처 독립성 지수" in qpage and "https://www.genrank.com/ko-kr/q/restaurant-brands-best-general" in qpage and "출처: GenRank.com" in qpage,
          f"resp={qpage.count('class="resp"')}")
    og = ROOT / "assets" / "og-image.png"
    check("v5 공유 그림 assets/og-image.png 존재(1200×630)", og.exists() and og.stat().st_size > 50000, og.stat().st_size if og.exists() else 0)
    check("v5 정적 페이지에 금지 표현 없음", not any(w in cpage or w in qpage for w in BANNED))

    check("콘솔 에러 0건", len(console_errors) == 0, console_errors[:5])
    check("페이지 자바스크립트 에러 0건", len(page_errors) == 0, page_errors[:5])
    check("로컬 요청 실패 0건", len(failed_local) == 0, failed_local[:5])

    passed = sum(1 for r in results if r["ok"])
    report = {"total": len(results), "passed": passed, "failed": len(results) - passed, "console_errors": console_errors, "page_errors": page_errors, "failed_requests": failed_local, "results": results}
    (SHOTS / "test_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{passed}/{len(results)} passed; console_errors={len(console_errors)} page_errors={len(page_errors)}")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
