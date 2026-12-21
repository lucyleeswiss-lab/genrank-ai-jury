#!/usr/bin/env python3
"""AI 배심원 판결기 — 로컬 서버 + 헤드리스 Chromium(Playwright) UI 검증·스크린샷 스크립트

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
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots"
PORT = 8767
BASE = f"http://127.0.0.1:{PORT}"

results = []


def check(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:400]})
    print(("PASS " if ok else "FAIL ") + name + ((" — " + str(detail)[:200]) if detail else ""))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    SHOTS.mkdir(exist_ok=True)
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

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
        page.wait_for_selector(".verdict-card", timeout=8000)

        # 1. 초기 화면
        check("초기 렌더: 전체 평결 카드", page.locator(".verdict-card").count() == 1, page.inner_text(".vc-title"))
        check("프리셋 칩 10개", page.locator("#presetChips .pchip").count() == 10)
        check("카테고리 셀렉트 60개", page.locator("#catSelect option").count() == 60, page.locator("#catSelect option").count())
        check("브랜드 행 15개", page.locator(".brand-row").count() == 15)
        check("상단 출처 링크", page.locator(".topbar .src-link").count() == 1, page.inner_text(".topbar .src-link"))
        check("하단 출처 문구", "출처: GenRank.com" in page.inner_text(".footer"))
        check("판결 카드 내 GenRank 카테고리 링크", "genrank.com/ko-kr/c/" in page.get_attribute(".case-head a", "href"), page.get_attribute(".case-head a", "href"))
        check("히어로 통계", "60" in page.inner_text("#heroStats") and "2026-12-20" in page.inner_text("#heroStats"), page.inner_text("#heroStats").replace("\n", " "))
        check("초기 URL 쿼리 동기화", "cat=services-restaurant-brands" in page.url, page.url)
        page.screenshot(path=str(SHOTS / "01_desktop_all.png"), full_page=True)

        # 2. 배심원 발언록
        check("발언록 카드 6개", page.locator("#witness .w-card").count() == 6)
        check("발언록 인용 도메인 Top3", page.locator("#witness .w-dom").count() == 3, page.inner_text("#witness .w-domains")[:120].replace("\n", " "))
        check("발언록 질문 표시", page.locator("#witness .w-question").count() == 1, page.inner_text("#witness .w-question"))
        page.locator("#witness").screenshot(path=str(SHOTS / "07_desktop_witness.png"))

        # 3. A vs B — 만장일치 예시 (외식: 맘스터치 vs 샐러디)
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

        # 10. 전체 평결 PNG (신용카드)
        page.goto(f"{BASE}/index.html?cat=services-financial-creditcards&mode=all", wait_until="networkidle")
        page.wait_for_selector(".brand-row")
        with page.expect_download(timeout=8000) as dl:
            page.click("#btnPng")
        d2 = dl.value
        page.wait_for_selector("#cardModal img")
        page.wait_for_timeout(400)
        info2 = page.evaluate("""() => { const img = document.querySelector('#cardModal img'); const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0); return {w: img.naturalWidth, h: img.naturalHeight, data: c.toDataURL('image/png')}; }""")
        (SHOTS / "08_card_all.png").write_bytes(base64.b64decode(info2["data"].split(",", 1)[1]))
        check("PNG 다운로드 파일명 (전체평결)", d2.suggested_filename.endswith(".png") and "전체평결" in d2.suggested_filename, d2.suggested_filename)
        page.click("#modalClose")

        # 11. 검색 필터
        page.fill("#catSearch", "장난감")
        page.wait_for_selector("#suggest button[data-cat]")
        n_sug = page.locator("#suggest button[data-cat]").count()
        page.locator("#suggest button[data-cat]").first.click()
        page.wait_for_timeout(300)
        check("카테고리 검색 → 장난감 선택", n_sug >= 1 and page.input_value("#catSelect") == "products-baby-toys", f"suggest={n_sug}, cat={page.input_value('#catSelect')}")
        check("발언록 없는 카테고리 안내", page.locator("#witness .witness-empty").count() == 1, page.inner_text("#witness .witness-empty")[:60])

        # 12. 가중치 슬라이더 재계산: 전체 평결 순위 변화 확인 (알뜰폰: 글로벌 1위 KT M모바일 ↔ 네이버 1위 유모바일)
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

        # 13. 명예의 전당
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

        desk_url = page.url
        ctx.close()

        # ---------------- 모바일 390px ----------------
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, accept_downloads=True)
        mp = mctx.new_page()
        mp.on("console", lambda m: console_errors.append("mobile: " + m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: page_errors.append("mobile: " + str(e)))
        mp.goto(BASE + "/index.html", wait_until="networkidle")
        mp.wait_for_selector(".verdict-card")
        mp.wait_for_timeout(300)
        ov_all = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 전체 평결", ov_all["sw"] <= ov_all["iw"] + 1, ov_all)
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
