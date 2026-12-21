#!/usr/bin/env python3
"""AI 추천 교차검증·출처 감사 법정 — 로컬 서버 + 헤드리스 Chromium(Playwright) UI 검증·스크린샷 스크립트

검증 범위
  · 기본 평결(전체 평결 / A vs B / 슬라이더 / 명예의 전당 / PNG / 링크 복사 / 딥링크 / 모바일)
  · v2 신규: 인용 출처 에코 감지기(발언록 요약 + 출처 감사 탭), 주간 급변 감지기(WoW Anomaly Radar), 블라인드 근거 판결
  · 완성도: 느린 응답(>1.2초) 로딩 배너, AbortController 타임아웃, 요청 실패/HTTP/JSON 오류 배너 + 다시 불러오기,
            검색·브랜드 필터·감사 주제 0건 빈 상태 + 필터 초기화

실행:
    python3 scripts/test_ui.py
결과:
    shots/*.png  +  shots/test_report.json
"""
import base64
import functools
import http.server
import json
import socketserver
import threading
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots"
PORT = 8767          # 기본 정적 서버
SLOW_PORT = 8768     # jury_data.json 을 2.6초 늦게 응답 (느린 응답 → 로딩 배너)
HANG_PORT = 8769     # jury_data.json 을 12초 늦게 응답 (8초 AbortController 타임아웃)
BASE = f"http://127.0.0.1:{PORT}"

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

        # 1. 초기 화면(기본 탭 = 출처 감사) + 새 정체성
        check("초기 렌더(기본 탭): 출처 감사 화면", page.locator("#auditVerdict").count() == 1 and page.locator("#view-audit").is_visible() and "79" in page.inner_text("#echoIndependence"), page.inner_text("#echoLevel"))
        check("페이지 제목 = 교차검증·출처 감사 법정", "출처 감사 법정" in page.title(), page.title())
        hero_text = page.inner_text(".hero")
        check("히어로: 쓰는 사람·여는 순간·기존 대비·개선점 문구",
              all(k in hero_text for k in ["에디터", "구매자", "발행", "결제 직전", "지금까지는", "이 앱은"]) and "출처부터 감사" in hero_text, hero_text[:140].replace("\n", " "))
        check("히어로 '누가·언제' 카드 3개", page.locator(".hero-band .hb").count() == 3)
        check("상단 출처 링크", page.locator(".topbar .src-link").count() == 1, page.inner_text(".topbar .src-link"))
        check("하단 출처 문구", "출처: GenRank.com" in page.inner_text(".footer"))
        check("히어로 통계", "60" in page.inner_text("#heroStats") and "2026-12-20" in page.inner_text("#heroStats"), page.inner_text("#heroStats").replace("\n", " "))
        check("초기 URL 동기화(기본 탭 audit, cat 쿼리)", "cat=services-restaurant-brands" in page.url and "tab=" not in page.url, page.url)
        check("상단 탭 5개 (출처 감사·주간 급변·블라인드·평결·명예의 전당)", page.locator(".tabs .tab").count() == 5 and "출처 감사" in page.inner_text(".tabs .tab.is-active"), page.inner_text(".tabs").replace("\n", " | "))
        page.screenshot(path=str(SHOTS / "01_desktop_home_audit.png"), full_page=True)

        # 1-1. 주간 급변 탭 (전역 WoW 레이더) — 목록·필터·0건 빈 상태·카테고리로 이동
        page.click("#tab-wow")
        page.wait_for_selector("#wowList .wow-row")
        n_wow = page.locator("#wowList .wow-row").count()
        check("주간 급변 탭: 전역 목록(±5위 이상 76건)", n_wow == 76 and "76" in page.inner_text("#wowCount"), f"{n_wow}건 / {page.inner_text('#wowCount')}")
        check("주간 급변 탭: 급등·급락 패널 + 최대 급등/급락 요약", page.locator(".wow-panel").count() == 2 and "최대 급등" in page.inner_text("#wowBody") and "최대 급락" in page.inner_text("#wowBody"))
        check("주간 급변 탭 URL tab=wow", "tab=wow" in page.url, page.url)
        page.screenshot(path=str(SHOTS / "25_desktop_wow_tab.png"), full_page=True)
        page.fill("#wowQuery", "청소기")
        page.wait_for_timeout(200)
        n_cleaner = page.locator("#wowList .wow-row").count()
        check("주간 급변 필터 '청소기' → 좁힘", 1 <= n_cleaner < n_wow and page.input_value("#wowQuery") == "청소기", f"{n_cleaner}건")
        page.fill("#wowQuery", "zzzz없는브랜드")
        page.wait_for_timeout(200)
        check("주간 급변 필터 0건 → 빈 상태 + 필터 초기화 버튼", page.locator("#wowEmpty").count() == 1 and "0건" in page.inner_text("#wowEmpty") and page.locator("#btnWowReset").count() == 1, page.inner_text("#wowEmpty").replace("\n", " ")[:90])
        page.click("#btnWowReset")
        page.wait_for_selector("#wowList .wow-row")
        check("주간 급변 필터 초기화 → 76건 복원", page.locator("#wowList .wow-row").count() == 76)
        page.locator("[data-wow-cat]").first.click()
        page.wait_for_selector(".brand-row")
        check("급변 항목 '평결에서 보기' → 해당 카테고리 평결 + 급변만 보기", page.locator("#view-verdict").is_visible() and page.locator("#brandEmpty").count() == 0 and page.locator("#wowOnly").is_checked() and page.locator(".brand-row").count() >= 1, f"rows={page.locator('.brand-row').count()}")

        # 1-2. 평결·대결 탭 — 초기 렌더
        page.goto(BASE + "/index.html?tab=verdict&cat=services-restaurant-brands&mode=all", wait_until="networkidle")
        page.wait_for_selector(".verdict-card", timeout=8000)
        check("평결·대결 탭: 전체 평결 카드", page.locator(".verdict-card").count() == 1 and page.locator("#view-verdict").is_visible(), page.inner_text(".vc-title"))
        check("프리셋 칩 10개", page.locator("#presetChips .pchip").count() == 10)
        check("카테고리 셀렉트 60개", page.locator("#catSelect option").count() == 60, page.locator("#catSelect option").count())
        check("브랜드 행 15개", page.locator(".brand-row").count() == 15)
        check("판결 카드 내 GenRank 카테고리 링크", "genrank.com/ko-kr/c/" in page.get_attribute(".case-head a", "href"), page.get_attribute(".case-head a", "href"))
        page.screenshot(path=str(SHOTS / "01_desktop_all.png"), full_page=True)

        # 2. 배심원 발언록 + 에코 감사 요약
        check("발언록 카드 6개", page.locator("#witness .w-card").count() == 6)
        check("발언록 인용 도메인 분포 Top 5", page.locator("#witness .w-dom").count() == 5, page.inner_text("#witness .w-domains")[:120].replace("\n", " "))
        check("발언록 질문 표시", page.locator("#witness .w-question").count() == 1, page.inner_text("#witness .w-question"))
        check("발언록 에코 감사 요약(출처 독립성 지수)", page.locator("#echoMini").count() == 1 and "79" in page.inner_text("#echoMini .em-score"), page.inner_text("#echoMini .em-score").replace("\n", " "))
        page.locator("#witness").screenshot(path=str(SHOTS / "07_desktop_witness.png"))

        # 2-1. 주간 급변 감지기 — 기본(외식): ±5위 이상 없음 안내
        check("주간 급변 감지기 존재", page.locator("#wowRadar").count() == 1, page.inner_text("#wowRadar .wow-head").replace("\n", " "))
        check("외식 프랜차이즈: ±5위 이상 급변 없음 안내", page.locator("#wowRadar .wow-none").count() == 2 and page.locator(".wow-chip").count() == 0)
        # 급변만 보기 → 0건 빈 상태 + 필터 초기화
        page.locator("#wowOnly").check()
        page.wait_for_timeout(200)
        check("빈 결과(급변 필터 0건): 빈 상태 안내 + 필터 초기화 버튼", page.locator("#brandEmpty").count() == 1 and page.locator("#btnResetFilter").count() == 1 and "0건" in page.inner_text("#brandEmpty"), page.inner_text("#brandEmpty").replace("\n", " ")[:120])
        check("빈 상태에서 브랜드 행 0개", page.locator(".brand-row").count() == 0)
        page.screenshot(path=str(SHOTS / "16_desktop_wow_empty.png"), full_page=True)
        page.click("#btnResetFilter")
        page.wait_for_timeout(200)
        check("필터 초기화 → 15개 복원", page.locator(".brand-row").count() == 15 and page.locator("#brandEmpty").count() == 0, page.inner_text("#brandCount"))

        # 2-2. 주간 급변 감지기 — 신용카드(급등 3개)
        page.goto(BASE + "/index.html?cat=services-financial-creditcards&mode=all", wait_until="networkidle")
        page.wait_for_selector(".brand-row")
        check("신용카드: 급등 칩 3개·급락 없음", page.locator(".wow-chip.up").count() == 3 and page.locator(".wow-chip.down").count() == 0, page.inner_text("#wowRadar .wow-cols").replace("\n", " ")[:160])
        check("급변 브랜드 행 배지(급등 ▲)", page.locator(".badge-spike").count() >= 1 and page.locator(".brand-row .badge-spike").first.inner_text(), page.locator(".brand-row .badge-spike").first.inner_text())
        check("행 메타에 전주→이번 주 순위", "전주" in page.locator(".brand-row .br-meta").first.inner_text() and "이번 주" in page.locator(".brand-row .br-meta").first.inner_text(), page.locator(".brand-row .br-meta").first.inner_text().replace("\n", " ")[:100])
        page.screenshot(path=str(SHOTS / "15_desktop_wow_radar.png"), full_page=True)
        page.locator("#wowOnly").check()
        page.wait_for_timeout(200)
        check("급변만 보기 → 3개만 표시", page.locator(".brand-row").count() == 3 and "3 / 15" in page.inner_text("#brandCount"), page.inner_text("#brandCount"))
        page.locator("#wowOnly").uncheck()
        page.wait_for_timeout(200)
        check("급변만 보기 해제 → 15개", page.locator(".brand-row").count() == 15)
        # 브랜드 필터 입력 (포커스 유지 + 0건 빈 상태)
        page.fill("#brandFilter", "신한")
        page.wait_for_timeout(200)
        n_sinhan = page.locator(".brand-row").count()
        check("브랜드 필터 '신한' → 1~14개로 좁힘", 1 <= n_sinhan < 15 and page.input_value("#brandFilter") == "신한", f"{n_sinhan}개")
        page.locator("#brandFilter").press("End")
        page.keyboard.type("없는브랜드zzz")
        page.wait_for_timeout(250)
        check("브랜드 필터 0건 → 빈 상태 + 필터 초기화", page.locator("#brandEmpty").count() == 1 and page.locator("#brandEmpty").inner_text().find("0건") >= 0 and page.input_value("#brandFilter") == "신한없는브랜드zzz", page.input_value("#brandFilter"))
        page.click("#btnResetFilter")
        page.wait_for_timeout(200)
        check("브랜드 필터 초기화 → 15개·입력 비움", page.locator(".brand-row").count() == 15 and page.input_value("#brandFilter") == "", page.input_value("#brandFilter"))

        # 3. A vs B — 만장일치 예시 (외식: 맘스터치 vs 샐러디)
        page.goto(BASE + "/index.html?tab=verdict", wait_until="networkidle")
        page.wait_for_selector(".brand-row")
        page.click("#modeVs")
        page.wait_for_selector(".juror")
        check("A vs B 모드: 배심원 6석", page.locator(".juror").count() == 6)
        check("A vs B 모드: 배지", page.locator(".vc-badge").count() == 1, page.inner_text(".vc-badge"))
        check("A vs B 모드: URL mode=vs&a&b", "mode=vs" in page.url and "&a=" in page.url and "&b=" in page.url, page.url)
        page.screenshot(path=str(SHOTS / "02_desktop_vs_unanimous.png"), full_page=True)

        # 4. 정면 충돌 예시 (호텔·숙박: 파라다이스시티 vs 포레스트-리솜)
        q = urllib.parse.urlencode({"cat": "places-accommodations", "mode": "vs", "a": "파라다이스시티", "b": "포레스트-리솜", "w": 50})
        page.goto(f"{BASE}/index.html?{q}", wait_until="networkidle")
        page.wait_for_selector(".juror")
        clash_badge = page.inner_text(".vc-badge")
        check("정면 충돌 배지 (호텔)", "정면 충돌" in clash_badge, clash_badge)
        check("딥링크: 브랜드 A/B 적용", page.input_value("#brandA") == "파라다이스시티" and page.input_value("#brandB") == "포레스트-리솜", page.input_value("#brandA") + " / " + page.input_value("#brandB"))
        clash_head = page.inner_text(".vc-title")
        page.screenshot(path=str(SHOTS / "03_desktop_vs_clash.png"), full_page=True)

        # 4-0. 정면 충돌 판결서 PNG 저장 (쇼케이스용)
        with page.expect_download(timeout=8000) as dlc:
            page.click("#btnPng")
        dc = dlc.value
        page.wait_for_selector("#cardModal img")
        page.wait_for_timeout(400)
        infoc = page.evaluate("""() => { const img = document.querySelector('#cardModal img'); const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0); return {w: img.naturalWidth, h: img.naturalHeight, data: c.toDataURL('image/png')}; }""")
        (SHOTS / "08_card_vs_clash.png").write_bytes(base64.b64decode(infoc["data"].split(",", 1)[1]))
        check("정면 충돌 PNG 다운로드", dc.suggested_filename.endswith(".png") and infoc["w"] == 1080 and infoc["h"] == 1350, dc.suggested_filename)
        page.click("#modalClose")

        # 4-1. 가중치 슬라이더로 평결 뒤집기 (호텔 clash 2:4 → 네이버 90%면?)
        page.locator("#weightSlider").evaluate("(el) => { el.value = 90; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.wait_for_timeout(300)
        w90_readout = page.inner_text("#weightReadout")
        check("슬라이더 90% 반영", "네이버 AI 2명 90%" in w90_readout, w90_readout)
        flip_note = page.locator(".ws-note.flip").count()
        page.screenshot(path=str(SHOTS / "04_desktop_vs_weight90.png"), full_page=True)
        page.click('.weight-presets .chip[data-w="10"]')
        page.wait_for_timeout(200)
        check("프리셋 글로벌 기준파 → 10%", page.input_value("#weightSlider") == "10", page.input_value("#weightSlider"))
        flip_note_10 = page.locator(".ws-note.flip").count()
        check("가중치에 따라 평결 재계산(뒤집힘 안내 존재)", (flip_note + flip_note_10) >= 1, f"w90 flip={flip_note}, w10 flip={flip_note_10}")

        # 5. 박빙 접전 (영상 스트리밍: 넷플릭스 vs tving, 3:3) & 다수결 (쇼핑: 쿠팡 vs 알리익스프레스 4:2)
        q = urllib.parse.urlencode({"cat": "software-entertainment-videostreaming", "mode": "vs", "a": "넷플릭스", "b": "tving"})
        page.goto(f"{BASE}/index.html?{q}", wait_until="networkidle")
        page.wait_for_selector(".juror")
        t_badge = page.inner_text(".vc-badge")
        t_title = page.inner_text(".vc-title")
        check("박빙 접전 배지 (넷플릭스 vs TVING)", "박빙 접전" in t_badge, t_badge + " / " + t_title)
        page.screenshot(path=str(SHOTS / "05_desktop_vs_close.png"), full_page=True)

        # 6. 랜덤 대결 · A↔B 교환
        page.click("#btnRandom")
        page.wait_for_timeout(200)
        a_after_random = page.input_value("#brandA")
        page.click("#btnSwap")
        page.wait_for_timeout(200)
        check("A ↔ B 바꾸기", page.input_value("#brandB") == a_after_random, f"random A={a_after_random}, after swap B={page.input_value('#brandB')}")

        # 7. 링크 복사
        page.click("#btnCopy")
        page.wait_for_timeout(300)
        toast_txt = page.inner_text("#toast")
        clip = page.evaluate("() => navigator.clipboard.readText()")
        check("링크 복사 버튼 → 토스트/클립보드", "링크가 복사" in toast_txt and clip == page.url, f"{toast_txt[:40]} | {clip[:120]}")

        # 8. PNG 판결서 저장 (A vs B)
        with page.expect_download(timeout=8000) as dl:
            page.click("#btnPng")
        d = dl.value
        check("PNG 다운로드 파일명 (vs)", d.suggested_filename.endswith(".png") and "vs" in d.suggested_filename, d.suggested_filename)
        page.wait_for_selector("#cardModal img")
        page.wait_for_timeout(400)
        info = page.evaluate("""() => { const img = document.querySelector('#cardModal img'); const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0); return {w: img.naturalWidth, h: img.naturalHeight, data: c.toDataURL('image/png')}; }""")
        (SHOTS / "08_card_vs.png").write_bytes(base64.b64decode(info["data"].split(",", 1)[1]))
        check("PNG 판결서 크기 1080x1350", info["w"] == 1080 and info["h"] == 1350, f'{info["w"]}x{info["h"]}')
        page.screenshot(path=str(SHOTS / "09_desktop_png_modal.png"), full_page=False)
        page.click("#modalClose")
        check("PNG 미리보기 모달 닫기", page.locator("#cardModal").count() == 0)

        # 9. 전체 평결로 돌아가 "1위와 대결" 버튼
        page.goto(f"{BASE}/index.html?cat=services-financial-creditcards&mode=all", wait_until="networkidle")
        page.wait_for_selector(".brand-row")
        check("카테고리 전환: 신용카드", page.input_value("#catSelect") == "services-financial-creditcards", page.inner_text(".case-head").replace("\n", " "))
        first_row_name = page.locator(".brand-row .br-name").nth(2).inner_text()
        page.locator(".br-vs-btn").nth(2).click()
        page.wait_for_timeout(300)
        check("'1위와 대결' → vs 모드 전환", page.locator(".juror").count() == 6 and page.input_value("#brandA") == page.locator("#brandA option").nth(2).get_attribute("value"), f"row={first_row_name}, A={page.input_value('#brandA')}")

        # 10. 전체 평결 PNG (신용카드) — 3스탯 박스(출처 독립성 포함)
        page.goto(f"{BASE}/index.html?cat=services-financial-creditcards&mode=all", wait_until="networkidle")
        page.wait_for_selector(".brand-row")
        check("전체 평결 카드에 '출처 감사 보기' 버튼", page.locator("#btnGotoAudit").count() == 1)
        with page.expect_download(timeout=8000) as dl:
            page.click("#btnPng")
        d2 = dl.value
        page.wait_for_selector("#cardModal img")
        page.wait_for_timeout(400)
        info2 = page.evaluate("""() => { const img = document.querySelector('#cardModal img'); const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0); return {w: img.naturalWidth, h: img.naturalHeight, data: c.toDataURL('image/png')}; }""")
        (SHOTS / "08_card_all.png").write_bytes(base64.b64decode(info2["data"].split(",", 1)[1]))
        check("PNG 다운로드 파일명 (전체평결)", d2.suggested_filename.endswith(".png") and "전체평결" in d2.suggested_filename, d2.suggested_filename)
        page.click("#modalClose")

        # 11. 검색 필터 + 0건 빈 상태 + 검색어 지우기
        page.fill("#catSearch", "장난감")
        page.wait_for_selector("#suggest button[data-cat]")
        n_sug = page.locator("#suggest button[data-cat]").count()
        page.locator("#suggest button[data-cat]").first.click()
        page.wait_for_timeout(300)
        check("카테고리 검색 → 장난감 선택", n_sug >= 1 and page.input_value("#catSelect") == "products-baby-toys", f"suggest={n_sug}, cat={page.input_value('#catSelect')}")
        check("발언록 없는 카테고리 안내", page.locator("#witness .witness-empty").count() == 1, page.inner_text("#witness .witness-empty")[:60])
        check("발언록 없는 카테고리: 주간 급변 감지기는 그대로 동작", page.locator("#wowRadar").count() == 1)
        page.fill("#catSearch", "zzzz없는카테고리")
        page.wait_for_selector("#suggest .sg-empty")
        check("카테고리 검색 0건 → 빈 안내 + 검색어 지우기 버튼", "0건" in page.inner_text("#suggest .sg-empty") and page.locator("#btnSearchReset").count() == 1, page.inner_text("#suggest .sg-empty")[:80])
        page.click("#btnSearchReset")
        page.wait_for_timeout(200)
        check("검색어 지우기 → 입력 비움·자동완성 닫힘", page.input_value("#catSearch") == "" and page.locator("#suggest").is_hidden())

        # 12. 가중치 슬라이더 재계산: 전체 평결 순위 변화 확인
        page.goto(f"{BASE}/index.html?cat=services-telecom-mvno&mode=all&w=50", wait_until="networkidle")
        page.wait_for_selector(".brand-row")
        top_w50 = page.locator(".brand-row .br-name").first.inner_text()
        page.locator("#weightSlider").evaluate("(el) => { el.value = 90; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.wait_for_timeout(300)
        top_w90 = page.locator(".brand-row .br-name").first.inner_text()
        stat90 = page.inner_text(".cat-stats")
        page.locator("#weightSlider").evaluate("(el) => { el.value = 10; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.wait_for_timeout(300)
        top_w10 = page.locator(".brand-row .br-name").first.inner_text()
        check("전체 평결 가중 순위 실시간 재계산 (알뜰폰)", (top_w50 != top_w90 or top_w90 != top_w10) and top_w90 != top_w10, f"w50={top_w50} / w90={top_w90} / w10={top_w10}")
        check("스탯 박스 '내 구성 가중 1위' 표시", "내 구성 가중 1위" in stat90)

        # 12-1. 출처 감사 탭 (기본 = 외식: 79점 우수)
        page.goto(f"{BASE}/index.html?tab=audit&cat=services-restaurant-brands", wait_until="networkidle")
        page.wait_for_selector("#auditVerdict")
        check("출처 감사 탭: 출처 독립성 지수·등급 표시", page.locator("#echoIndependence").count() == 1 and "79" in page.inner_text("#echoIndependence") and "우수" in page.inner_text("#echoLevel"), page.inner_text("#echoLevel"))
        check("출처 감사: 도메인 분포·AI별 감사 카드", page.locator(".dd-row").count() >= 5 and page.locator(".ai-card").count() == 6, f"domains={page.locator('.dd-row').count()}, ai={page.locator('.ai-card').count()}")
        check("출처 감사: 주제 칩 10개", page.locator("#auditPicker .pchip").count() == 10)
        check("출처 감사: 기본 탭이라 URL에 cat만 동기화", "cat=services-restaurant-brands" in page.url and "tab=" not in page.url and page.locator("#view-audit").is_visible(), page.url)
        page.screenshot(path=str(SHOTS / "13_desktop_audit_good.png"), full_page=True)

        # 12-2. 신용카드(에코 주의 67점) — 영수증·단일 도메인 집중 플래그
        page.goto(f"{BASE}/index.html?tab=audit&cat=services-financial-creditcards", wait_until="networkidle")
        page.wait_for_selector("#auditVerdict")
        check("출처 감사: 신용카드 67점 '에코 주의'", "67" in page.inner_text("#echoIndependence") and "에코 주의" in page.inner_text("#echoLevel"), page.inner_text("#echoLevel"))
        audit_text = page.inner_text("#auditBody")
        check("출처 감사: '단일 도메인 집중' 플래그·Top 도메인", "단일 도메인 집중" in audit_text and "blog.naver.com" in audit_text, audit_text.count("blog.naver.com"))
        page.screenshot(path=str(SHOTS / "14_desktop_audit_echo_warn.png"), full_page=True)

        # 12-3. 출처 감사 0건(발언록 없는 주제) → 빈 상태 + 필터 초기화
        page.goto(f"{BASE}/index.html?tab=audit&cat=products-baby-toys", wait_until="networkidle")
        page.wait_for_selector("#auditEmpty")
        check("출처 감사 0건: 빈 상태 안내 + 필터 초기화 버튼", "0건" in page.inner_text("#auditEmpty") and page.locator("#btnAuditReset").count() == 1, page.inner_text("#auditEmpty").replace("\n", " ")[:110])
        page.screenshot(path=str(SHOTS / "17_desktop_audit_empty.png"), full_page=True)
        page.click("#btnAuditReset")
        page.wait_for_selector("#auditVerdict")
        check("출처 감사 필터 초기화 → 감사 가능한 첫 주제(외식)로 이동", page.input_value("#catSelect") == "services-restaurant-brands" or "services-restaurant-brands" in page.url, page.url)

        # 12-4. 블라인드 근거 판결: 가림 → 선택 → 공개 → 다시 하기
        page.goto(f"{BASE}/index.html?tab=blind&cat=services-financial-creditcards", wait_until="networkidle")
        page.wait_for_selector("#blindGrid .blind-card")
        pre_text = page.inner_text("#blindGrid")
        check("블라인드: 답변 6개·선택 전 브랜드 가림", page.locator("#blindGrid button.blind-card").count() == 6 and "신한카드" not in pre_text and "삼성 iD" not in pre_text and "브랜드A" in pre_text, pre_text[:120].replace("\n", " "))
        check("블라인드: 선택 전 AI 이름·진영 숨김", "Claude" not in pre_text and "GPT" not in pre_text and "네이버 AI" not in pre_text and "글로벌 AI" not in pre_text)
        check("블라인드: 마스킹 하이라이트 표시", page.locator("#blindGrid .bc-excerpt mark").count() >= 1)
        page.screenshot(path=str(SHOTS / "18_desktop_blind_question.png"), full_page=True)
        first_pick = page.locator("#blindGrid button.blind-card").first.get_attribute("data-pick")
        page.locator("#blindGrid button.blind-card").first.click()
        page.wait_for_selector("#blindResult")
        rev_text = page.inner_text("#blindGrid")
        check("블라인드: 선택 후 정체·진영·브랜드 공개", page.locator("#blindGrid .blind-card.is-revealed").count() == 6 and "Claude" in rev_text and "네이버 AI" in rev_text and "추천 브랜드" in rev_text and page.locator("#blindGrid .blind-card.is-picked").count() == 1, rev_text[:100].replace("\n", " "))
        check("블라인드: 내 선택 결과 요약", "당신이 고른 답변" in page.inner_text("#blindResult") and "진영" in page.inner_text("#blindResult"), page.inner_text("#blindResult").replace("\n", " ")[:100])
        page.screenshot(path=str(SHOTS / "19_desktop_blind_revealed.png"), full_page=True)
        page.click("#btnBlindAgain")
        page.wait_for_selector("#blindGrid button.blind-card")
        check("블라인드: 다시 하기 → 다시 가림 상태", page.locator("#blindGrid button.blind-card").count() == 6 and page.locator("#blindResult").count() == 0)

        # 12-5. 블라인드 0건(발언록 없는 주제)
        page.goto(f"{BASE}/index.html?tab=blind&cat=products-baby-toys", wait_until="networkidle")
        page.wait_for_selector("#blindEmpty")
        check("블라인드 0건: 빈 상태 + 필터 초기화 버튼", "0건" in page.inner_text("#blindEmpty") and page.locator("#btnBlindReset").count() == 1)
        page.click("#btnBlindReset")
        page.wait_for_selector("#blindGrid .blind-card")
        check("블라인드 필터 초기화 → 감사 가능한 주제로 이동", page.locator("#blindGrid .blind-card").count() == 6)

        # 13. 명예의 전당
        page.goto(f"{BASE}/index.html?tab=verdict", wait_until="networkidle")
        page.wait_for_selector(".brand-row")
        page.click("#tab-hall")
        page.wait_for_selector("#hallUnanimous .hall-card")
        n_cons = page.locator("#hallUnanimous .hall-card").count()
        n_split = page.locator("#hallSplit .hall-card").count()
        n_tab = page.locator("#hallTable .ht-row:not(.ht-head)").count()
        check("명예의 전당: 만장일치 Top 5 / 분열 Top 5 / 전체 60행", n_cons == 5 and n_split == 5 and n_tab == 60, f"{n_cons}/{n_split}/{n_tab}")
        check("명예의 전당 URL tab=hall", "tab=hall" in page.url, page.url)
        hall_text = page.inner_text("#hallUnanimous") + "|" + page.inner_text("#hallSplit")
        check("명예의 전당 카드 내용", "만장일치 지수" in hall_text and "분열 지수" in hall_text)
        page.screenshot(path=str(SHOTS / "06_desktop_hall.png"), full_page=True)
        first_hall_card_cat = page.locator("#hallUnanimous .hall-card").first.get_attribute("data-cat")
        page.locator("#hallUnanimous .hall-card").first.click()
        page.wait_for_selector(".brand-row")
        check("명예의 전당 카드 클릭 → 해당 판결로 이동", page.input_value("#catSelect") == first_hall_card_cat and page.locator("#view-verdict").is_visible(), f"{first_hall_card_cat} → {page.input_value('#catSelect')}")

        # 14. 딥링크 URL 복원 (w=90)
        q = urllib.parse.urlencode({"cat": "services-financial-banks", "mode": "vs", "a": "카카오뱅크", "b": "토스뱅크", "w": 90})
        page.goto(f"{BASE}/index.html?{q}", wait_until="networkidle")
        page.wait_for_selector(".juror")
        check("URL 쿼리 복원 (cat/a/b/w)", page.input_value("#catSelect") == "services-financial-banks" and page.input_value("#weightSlider") == "90" and page.locator(".juror").count() == 6, page.url)
        check("은행 카카오뱅크 vs 토스뱅크 박빙 접전", "박빙" in page.inner_text(".vc-badge") or "접전" in page.inner_text(".vc-badge"), page.inner_text(".vc-badge") + " | " + page.inner_text(".vc-title"))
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
        lp.screenshot(path=str(SHOTS / "20_loading_banner.png"), full_page=False)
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
        ep.screenshot(path=str(SHOTS / "21_error_network.png"), full_page=False)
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
        tp.screenshot(path=str(SHOTS / "22_error_timeout.png"), full_page=False)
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
        ov_home = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 첫 화면(출처 감사, 탭 5개)", ov_home["sw"] <= ov_home["iw"] + 1, ov_home)
        mp.screenshot(path=str(SHOTS / "23_mobile_audit.png"), full_page=True)

        mp.click("#tab-wow")
        mp.wait_for_selector("#wowList .wow-row")
        mp.wait_for_timeout(300)
        ov_wow = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 주간 급변 탭", ov_wow["sw"] <= ov_wow["iw"] + 1, ov_wow)
        mp.screenshot(path=str(SHOTS / "26_mobile_wow.png"), full_page=True)

        mp.click("#tab-blind")
        mp.wait_for_selector("#blindGrid .blind-card")
        mp.wait_for_timeout(300)
        ov_blind = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 블라인드 판결", ov_blind["sw"] <= ov_blind["iw"] + 1, ov_blind)
        mp.screenshot(path=str(SHOTS / "24_mobile_blind.png"), full_page=True)

        mp.click("#tab-verdict")
        mp.wait_for_selector(".verdict-card")
        mp.wait_for_timeout(300)
        ov_all = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 평결·대결(급변 감지기 포함)", ov_all["sw"] <= ov_all["iw"] + 1, ov_all)
        mp.screenshot(path=str(SHOTS / "10_mobile_all.png"), full_page=True)

        mp.click("#modeVs")
        mp.wait_for_selector(".juror")
        mp.wait_for_timeout(300)
        ov_vs = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — A vs B", ov_vs["sw"] <= ov_vs["iw"] + 1, ov_vs)
        mp.screenshot(path=str(SHOTS / "11_mobile_vs.png"), full_page=True)

        mp.click("#tab-hall")
        mp.wait_for_selector("#hallUnanimous .hall-card")
        mp.wait_for_timeout(300)
        ov_hall = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 명예의 전당", ov_hall["sw"] <= ov_hall["iw"] + 1, ov_hall)
        mp.screenshot(path=str(SHOTS / "12_mobile_hall.png"), full_page=True)
        mctx.close()
        browser.close()

    httpd.shutdown()
    slow.shutdown()
    hang.shutdown()

    # ---------------- 정적 검사: API 키 비노출·출처 표기 ----------------
    idx = (ROOT / "index.html").read_text(encoding="utf-8")
    appj = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
    data_text = (ROOT / "data" / "jury_data.json").read_text(encoding="utf-8")[:200000]
    fetchs = (ROOT / "scripts" / "fetch_genrank.py").read_text(encoding="utf-8")
    api_ok = ("GENRANK_API_KEY" not in idx and "GENRANK_API_KEY" not in appj and "api_key" not in data_text.lower()
              and "os.environ" in fetchs and "GENRANK_API_KEY" in fetchs)
    check("API 키 비노출 (HTML/JS/JSON에 키 없음, 수집 스크립트는 환경변수만)", api_ok)
    check("출처 표기 유지 (상단·하단·푸터)", "출처: GenRank.com" in idx)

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
