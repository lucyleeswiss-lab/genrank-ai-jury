#!/usr/bin/env python3
"""AI 출처 에코 감사관 — 로컬 서버 + 헤드리스 Chromium(Playwright) UI 검증·스크린샷 스크립트 (v6)

검증 범위
  · 첫 화면: 한 줄 히어로 + 질문·브랜드·도메인 빠른 검색 + 바로 감사 주제 10곳 + 워치리스트 + 신선도/자동 갱신
  · ① 에코 진단: 에코 고리 SVG · 출처 독립성 지수 · AI 인용 일치도(Jaccard) · 도메인 제외 시뮬레이터 ·
                다음 행동 3단계(요약문/한 줄 복사·X 공유·체크리스트 localStorage·원문 묶음) · 도메인 분포 ·
                AI별 인용 감사 · 원문 스니펫 · PNG(1080×1350) · 고정 링크 · 빈 상태
  · ② 도메인 X-Ray: 레버리지 순위(blog.naver.com 88) · 도메인 제외 시뮬레이터(은행 65→87·커피 64→86) ·
                질문별 에코 허브 · AI 쌍 10개 질문 평균 Jaccard(0.368)
  · ③ 주간 급변 + 교차 위험: 76건 · 교차 위험 TOP 8(스팀맨 95) · 신호 필터(16/23/52/12/17) · 유형/카테고리/검색
  · ④ 블라인드 근거 검증: 브랜드·AI 이름 가림, 인용 도메인 다양성 비교 공개, 다시 하기, 빈 상태
  · ⑤ 출처 독립성 순위: 10개 주제 지수 순위 + 주간 급변 이상치 요약
  · 워치리스트(localStorage) · 새 측정 주 도착 배지 · 확인 완료 · 체크리스트 저장
  · 완성도: 느린 응답(>1.2초) 로딩 배너, AbortController 타임아웃, 요청 실패/HTTP 500/JSON 오류 배너 + 다시 불러오기
  · 모바일 390×844: 5개 화면 가로 넘침 0 · 터치 영역 44px 이상
  · JS 비활성: 정적 스냅샷(#staticSummary) · 정적 카테고리/질문/도메인 페이지 · sitemap 92 URL
  · 정적 검사: API 키 비노출, 출처: GenRank.com·측정 주 표기, 이모지 없음, README 상단 API 경로 표, GitHub Actions 워크플로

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

        # 0. 첫 화면(히어로) — v6: 한 줄 소개 + 바로 쓰는 빠른 검색
        check("초기 렌더(기본 탭): 에코 진단 화면 — 외식 프랜차이즈 79점", page.locator("#auditVerdict").count() == 1 and page.locator("#view-audit").is_visible() and "79" in page.inner_text("#echoIndependence") and "우수" in page.inner_text("#echoLevel"), page.inner_text("#echoLevel"))
        check("페이지 제목 = AI 출처 에코 감사관 — AI 에코 X-Ray·도메인 레버리지·급변 위험",
              all(s in page.title() for s in ["AI 출처 에코 감사관", "에코 X-Ray", "도메인 레버리지", "급변 위험"]), page.title())
        hero_text = page.inner_text(".hero")
        check("v6 히어로: 한 줄 제목 + 한 줄 소개(에디터·구매자·발행·결제 직전·10초 X-Ray)",
              "6개 AI가 같은 사이트를" in hero_text and all(k in hero_text for k in ["에디터", "구매자", "발행 직전", "결제 직전", "10초"]) and "베껴 쓰는가" in hero_text,
              hero_text[:160].replace("\n", " "))
        more_txt = page.locator("details.hero-more").text_content() if page.locator("details.hero-more").count() else ""
        check("v6 히어로: 긴 소개는 접이식 details로 이동(지금까지는·이 앱은)", page.locator("details.hero-more").count() == 1 and all(k in more_txt for k in ["지금까지는", "이 앱은"]) and not page.locator("details.hero-more").evaluate("el => el.open"))
        check("v6 히어로: 첫 화면에 바로 쓰는 검색창(#quickSearch) 존재·표시", page.locator("#quickSearch").is_visible() and "질문·브랜드·도메인 검색" in page.get_attribute("#quickSearch", "placeholder"))
        check("v6 히어로: 바로 감사 주제 칩 10개(#auditPicker)가 히어로 안에 배치", page.locator("#hero #auditPicker .pchip").count() == 10, page.locator("#hero #auditPicker .pchip").count())
        check("v6 워치리스트 스트립: 빈 상태 안내(관심 주제 저장 → 새 측정 주 알림)", page.locator("#watchStrip").is_visible() and "워치리스트" in page.inner_text("#watchStrip"), page.inner_text("#watchStrip")[:80])
        fresh = page.inner_text("#freshness").replace("\n", " ")
        check("v6 신선도 표시: 측정 주 2026-12-20 · D+2 · 다음 측정 주 2026-12-27(D-5) · GitHub Actions 자동 갱신",
              all(k in fresh for k in ["측정 주", "2026-12-20", "D+2", "2026-12-27", "D-5", "GitHub Actions"]), fresh[:160])
        check("상단 출처 링크", page.locator(".topbar .src-link").count() == 1 and "출처: GenRank.com" in page.inner_text(".topbar .src-link"), page.inner_text(".topbar .src-link"))
        check("상단 측정 주 표시 (측정 주: 2026-12-20)", "측정 주: 2026-12-20" in page.inner_text("#weekTag").replace("\n", " "), page.inner_text("#weekTag").replace("\n", " "))
        footer = page.inner_text(".footer").replace("\n", " ")
        check("하단 출처·측정 주·공식 순위 아님 고지", "출처: GenRank.com" in footer and "측정 주: 2026-12-20" in footer and "공식 순위" in footer and "아닙니다" in footer, footer[:120])
        hist = page.inner_text("#heroStats").replace("\n", " ")
        check("히어로 통계 (60개 카테고리·10곳 인용 출처 감사·측정 주·GenRank.com)", all(k in hist for k in ["60", "10", "2026-12-20", "GenRank.com"]), hist[:160])
        check("초기 URL 동기화(기본 탭 audit, cat 쿼리·해시 고정 링크)", "cat=services-restaurant-brands" in page.url and "tab=" not in page.url and "#xray/audit/services-restaurant-brands" in page.url, page.url)
        tabs = page.locator(".tabs .tab").all_inner_texts()
        check("상단 탭 5개 (에코 진단·도메인 X-Ray·주간 급변·블라인드 검증·독립성 순위)",
              page.locator(".tabs .tab").count() == 5 and "에코 진단" in page.inner_text(".tabs .tab.is-active")
              and any("도메인 X-Ray" in x for x in tabs) and any("주간 급변" in x for x in tabs) and any("블라인드 검증" in x for x in tabs) and any("독립성 순위" in x for x in tabs), " | ".join(tabs))
        check("이모지 아이콘 없음 — 탭 라벨 5개·첫 화면 본문 전체", not any(EMOJI_RE.search(x) for x in tabs) and not EMOJI_RE.search(page.inner_text("body")), EMOJI_RE.findall(page.inner_text("body"))[:5])
        body_text = page.inner_text("body")
        check("구 버전 표현 제거 (화면 본문에 금지 표현 없음)", not any(w in body_text for w in BANNED), [w for w in BANNED if w in body_text])
        check("본문에 '측정 주: 2026-12-20' 상시 표기", "측정 주: 2026-12-20" in body_text.replace("\n", " "))
        page.screenshot(path=str(SHOTS / "01_desktop_home_audit.png"), full_page=True)

        # 1. 에코 진단 상세 — 에코 고리 · 지표 · Jaccard · 제외 시뮬레이터 · 다음 행동 3단계
        check("에코 진단 제목: ECHO X-RAY DIAGNOSIS · 에코 진단서", "ECHO X-RAY DIAGNOSIS" in page.inner_text("#view-audit .audit-head") and "에코 진단서" in page.inner_text("#view-audit .audit-head"))
        ring = page.locator("#echoRingPanel")
        check("에코 고리: SVG 1개·AI 노드 6개·허브 3곳·연결선 7개", ring.locator("svg.ring-svg").count() == 1 and ring.locator(".rn-ai").count() == 6 and ring.locator(".rn-hub").count() == 3 and ring.locator("svg path").count() == 7,
              f"ai={ring.locator('.rn-ai').count()} hub={ring.locator('.rn-hub').count()} paths={ring.locator('svg path').count()}")
        check("에코 고리: 상위 3허브 미인용 AI는 점선(격리) 표시 — GPT-6 Luna", ring.locator(".rn-ai.is-isolated").count() >= 1 and "GPT-6 Luna" in ring.inner_text(), ring.locator(".rn-ai.is-isolated").count())
        ring_txt = ring.inner_text().replace("\n", " ")
        check("에코 고리: 에코 허브 상위 3곳 문장(blog.naver.com 4건·AI 2곳 → 네이버 브리핑 2·네이버 AI탭 2 / fchamall.com 3건·AI 3곳)",
              all(k in ring_txt for k in ["blog.naver.com", "4건", "AI 2곳", "네이버 브리핑 2건", "네이버 AI탭 2건", "fchamall.com", "3건", "AI 3곳", "energy-news.co.kr"]), ring_txt[:180])
        check("에코 고리: aria-label에 요약 문장", "최다 인용 도메인 blog.naver.com" in (ring.locator("svg").get_attribute("aria-label") or ""), (ring.locator("svg").get_attribute("aria-label") or "")[:80])
        page.locator("#echoRingPanel").screenshot(path=str(SHOTS / "02_desktop_echo_ring.png"))

        check("출처 감사: 외식 79점 '독립 출처 교차검증 우수'·최다 도메인 blog.naver.com 21.1%", "79" in page.inner_text("#echoIndependence") and "우수" in page.inner_text("#echoLevel") and "blog.naver.com" in page.inner_text("#auditVerdict") and "21.1%" in page.inner_text("#auditVerdict"), page.inner_text("#echoLevel"))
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
        check("GenRank.com 연결 — 감사 화면 데이터 옆 카테고리 원본 링크(/ko-kr/c/{key}) 2개 이상", len(c_links) >= 2 and all("services-restaurant-brands" in u for u in c_links), c_links[:2])
        check("GenRank.com 연결 — 질문 원본 링크(/ko-kr/q/{slug}) 직접 배치", len(q_links) >= 2 and any("restaurant-brands-best-general" in u for u in q_links), q_links[:2])
        ai_disp = page.evaluate("() => getComputedStyle(document.querySelector('.ai-audit-grid')).display")
        ai_cols = page.evaluate("() => getComputedStyle(document.querySelector('.ai-card')).gridTemplateColumns")
        snip_disp = page.evaluate("() => getComputedStyle(document.querySelector('.snip-grid')).display")
        check("에디토리얼 레이아웃 유지 — AI 감사·스니펫이 3열 카드 그리드가 아닌 원장형 행 목록", ai_disp in ("flex", "block") and len(ai_cols.split()) == 2 and snip_disp in ("flex", "block"), f"{ai_disp} | {ai_cols} | {snip_disp}")

        # 1-1. AI 인용 일치도(Jaccard)
        jac = page.locator("#jaccardPanel")
        jac_txt = jac.inner_text().replace("\n", " ")
        jac_rows = jac.locator("table tbody tr").count()
        jac_cells = jac.locator("td.jc-val").count()
        jac_033 = jac.locator("td.jc-val", has_text="0.33").count()
        check("Jaccard 히트맵: 6×6 행렬(대각 6칸 제외 30칸 = 15쌍 대칭)·평균 0.086·0.33 셀 존재", jac.locator("table.jac-table").count() == 1 and jac_rows == 6 and jac_cells == 30 and jac.locator("td.jc-diag").count() == 6 and "0.086" in jac_txt and jac_033 >= 1,
              f"rows={jac_rows} cells={jac_cells} 0.33셀={jac_033}")
        check("Jaccard: 가장 겹치는 쌍 문장·비교한 AI 쌍 15/15", "가장 겹치는 쌍" in jac_txt and "15/15" in jac_txt and "Jaccard" in jac_txt, jac_txt[:160])
        page.locator("#jaccardPanel").screenshot(path=str(SHOTS / "03_desktop_jaccard.png"))

        # 1-2. 도메인 제외 시뮬레이터
        sim0 = page.inner_text("#simResult").replace("\n", " ")
        check("도메인 제외 시뮬레이터: blog.naver.com 제외 시 외식 79 → 80 (+1점)·새 최다 fchamall.com 3건(20.0%)",
              all(k in sim0 for k in ["79 → 80", "+1점", "blog.naver.com 제외", "fchamall.com", "3건(20.0%)", "남은 인용 15건"]), sim0[:160])
        page.click('[data-sim-domain="fchamall.com"]')
        page.wait_for_timeout(200)
        sim1 = page.inner_text("#simResult").replace("\n", " ")
        check("도메인 제외 시뮬레이터: 칩 전환(fchamall.com 제외) → 재계산", "fchamall.com 제외" in sim1 and "79 →" in sim1 and page.locator(".sim-chip.is-active").inner_text().startswith("fchamall.com"), sim1[:120])
        page.click('[data-sim-domain="blog.naver.com"]')
        page.wait_for_timeout(200)
        page.locator("#simPanel").screenshot(path=str(SHOTS / "04_desktop_sim.png"))

        # 1-3. 다음 행동 3단계
        act = page.locator("#actionPanel")
        check("다음 행동 3단계 패널: 3개 단계·요약문 복사·한 줄 평 복사·X 공유 링크·체크리스트 4항목·원문 묶음",
              act.locator(".act-step").count() == 3 and act.locator("#btnCopySummary").count() == 1 and act.locator("#btnCopyOneLine").count() == 1
              and (act.locator("#btnShareX").get_attribute("href") or "").startswith("https://twitter.com/intent/tweet?text=")
              and act.locator("#chkList input[data-chk]").count() == 4 and act.locator(".src-bundle li a").count() == 3, act.locator(".src-bundle li a").count())
        check("체크리스트 초기 진행률 0/4 완료", "0/4 완료" in page.inner_text("#chkProgress"), page.inner_text("#chkProgress"))
        page.locator("#chkList input[data-chk]").first.check()
        page.wait_for_timeout(200)
        chk_ls = page.evaluate("() => localStorage.getItem('sea_check_v1')")
        check("체크리스트 체크 → 1/4 완료·localStorage 저장·is-done 표시", "1/4 완료" in page.inner_text("#chkProgress") and chk_ls and '"0":true' in chk_ls and page.locator("#chkList .chk-item.is-done").count() == 1, f"{chk_ls}")
        page.locator("#actionPanel").screenshot(path=str(SHOTS / "05_desktop_action.png"))

        page.click("#btnCopySummary")
        page.wait_for_timeout(300)
        clip_sum = page.evaluate("() => navigator.clipboard.readText()")
        check("인용 근거 요약문 원클릭 복사 → 클립보드에 감사 요약문", "[AI 출처 에코 감사] 외식 프랜차이즈" in clip_sum and "출처 독립성 지수 79/100" in clip_sum and "출처: GenRank.com" in clip_sum, clip_sum[:100].replace("\n", " / "))
        page.click("#btnCopyOneLine")
        page.wait_for_timeout(300)
        clip_one = page.evaluate("() => navigator.clipboard.readText()")
        check("한 줄 평 복사 → 클립보드에 공유용 한 줄 평", "AI 6곳이 인용한 19건 중 blog.naver.com 4건(21.1%)" in clip_one and "출처 독립성 79/100" in clip_one, clip_one[:120])

        # 1-4. 워치리스트 저장
        check("워치리스트 버튼 초기 라벨 '워치리스트에 추가'", "워치리스트에 추가" in page.inner_text("#btnWatch"))
        page.click("#btnWatch")
        page.wait_for_timeout(300)
        watch_ls = page.evaluate("() => localStorage.getItem('sea_watch_v1')")
        check("워치리스트 추가 → localStorage 저장·첫 화면 워치리스트 칩 표시", watch_ls and "services-restaurant-brands" in watch_ls and page.locator("#watchStrip .watch-chip").count() == 1 and "외식 프랜차이즈" in page.inner_text("#watchStrip") and "79" in page.inner_text("#watchStrip") and "저장됨" in page.inner_text("#btnWatch"), watch_ls)

        # 1-5. 감사 리포트 PNG 저장
        with page.expect_download(timeout=8000) as dl:
            page.click("#btnPng")
        d = dl.value
        page.wait_for_selector("#cardModal img")
        page.wait_for_timeout(400)
        info = page.evaluate("""() => { const img = document.querySelector('#cardModal img'); const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0); return {w: img.naturalWidth, h: img.naturalHeight, data: c.toDataURL('image/png')}; }""")
        (SHOTS / "20_card_audit.png").write_bytes(base64.b64decode(info["data"].split(",", 1)[1]))
        check("감사 리포트 PNG 다운로드 (출처에코감사_…_79점.png · 1080×1350)", d.suggested_filename.endswith(".png") and "출처에코감사" in d.suggested_filename and info["w"] == 1080 and info["h"] == 1350, d.suggested_filename)
        page.screenshot(path=str(SHOTS / "21_desktop_png_modal.png"), full_page=False)
        page.click("#modalClose")
        check("PNG 미리보기 모달 닫기", page.locator("#cardModal").count() == 0)

        # 1-6. 고정 링크 복사
        page.click("#btnCopy")
        page.wait_for_timeout(300)
        toast_txt = page.inner_text("#toast")
        clip = page.evaluate("() => navigator.clipboard.readText()")
        check("고정 링크 복사 버튼 → 토스트/클립보드 == 현재 URL(해시 포함)", "링크가 복사" in toast_txt and clip == page.url and "#xray/audit/services-restaurant-brands" in clip, f"{toast_txt[:40]} | {clip[-70:]}")

        # 1-7. 빠른 검색 — 주제·브랜드·도메인
        page.fill("#quickSearch", "신용카드")
        page.wait_for_timeout(300)
        qres = page.locator("#quickResults")
        check("빠른 검색 '신용카드' → 주제 결과 표시(#quickResults)", qres.is_visible() and qres.locator('[data-qcat="services-financial-creditcards"]').count() == 1, qres.inner_text().replace("\n", " | ")[:120])
        page.press("#quickSearch", "Enter")
        page.wait_for_timeout(400)
        check("빠른 검색 Enter → 신용카드 에코 진단(67점·에코 주의) 이동", page.locator("#view-audit").is_visible() and "cat=services-financial-creditcards" in page.url and "67" in page.inner_text("#echoIndependence") and "에코 주의" in page.inner_text("#echoLevel"), page.url)
        page.wait_for_selector("#simResult")
        sim_cc = page.inner_text("#simResult").replace("\n", " ")
        check("신용카드 도메인 제외 시뮬레이터: blog.naver.com 제외 67 → 71 (+4점)", "67 → 71" in sim_cc and "+4점" in sim_cc, sim_cc[:120])
        audit_text = page.inner_text("#auditBody")
        check("신용카드 감사: '단일 도메인 집중' 플래그·Top 도메인 blog.naver.com", "단일 도메인 집중" in audit_text and "blog.naver.com" in audit_text, audit_text.count("blog.naver.com"))
        c_links2 = page.eval_on_selector_all("#view-audit a[href]", "els => els.map(e => e.href).filter(h => h.startsWith('https://www.genrank.com/ko-kr/c/'))")
        check("주제 전환 시 GenRank 카테고리 원본 링크도 해당 주제로 교체", len(c_links2) >= 2 and all("services-financial-creditcards" in u for u in c_links2), c_links2[:2])
        page.screenshot(path=str(SHOTS / "06_desktop_audit_echo_warn.png"), full_page=False)
        # 워치리스트 두 번째 주제 추가
        page.click("#btnWatch")
        page.wait_for_timeout(200)

        page.fill("#quickSearch", "삼성 iD SIMPLE")
        page.wait_for_timeout(300)
        bres = page.locator("#quickResults .qr-item[data-qbrand]")
        check("빠른 검색 '삼성 iD SIMPLE' → 브랜드 결과 표시", bres.count() >= 1 and "삼성 iD SIMPLE" in bres.first.inner_text(), bres.first.inner_text().replace("\n", " | ")[:100])
        bres.first.click()
        page.wait_for_timeout(400)
        card = page.locator("#brandCard")
        card_txt = card.inner_text().replace("\n", " ")
        check("브랜드 에코 카드: 삼성 iD SIMPLE — 공식 순위 14위(전주 20위 ▲6)·4주 언급률 7.3%·단일 AI 집중도 71%(Claude 10/14건)·교차 위험 59·6개 AI 막대",
              card.is_visible() and all(k in card_txt for k in ["BRAND X-RAY", "삼성 iD SIMPLE", "공식 순위", "14", "전주 20위", "▲6", "4주 언급률", "7.3%", "14/192", "단일 AI 집중도", "71%", "Claude 10/14건", "교차 위험 지수", "59"]) and card.locator(".bc-ai-row").count() == 6,
              card_txt[:180])
        check("브랜드 카드: GenRank 브랜드(/e/)·카테고리(/c/) 원본 링크", card.locator("a[href^='https://www.genrank.com/ko-kr/e/']").count() == 1 and card.locator("a[href^='https://www.genrank.com/ko-kr/c/']").count() >= 1)
        page.screenshot(path=str(SHOTS / "08_desktop_quicksearch_brandcard.png"), full_page=False)
        card.locator("[data-wow-brand]").click()
        page.wait_for_timeout(400)
        check("브랜드 카드 '주간 급변에서 이 브랜드 보기' → 주간 급변 탭·검색어 삼성 iD SIMPLE·해당 행 표시", page.locator("#view-wow").is_visible() and page.input_value("#wowQuery") == "삼성 iD SIMPLE" and page.locator("#wowList .wow-row").count() == 1 and "삼성 iD SIMPLE" in page.inner_text("#wowList"), f"{page.input_value('#wowQuery')} / {page.locator('#wowList .wow-row').count()}건")
        page.fill("#wowQuery", "")
        page.wait_for_timeout(200)
        page.click("#tab-audit")
        page.wait_for_timeout(200)
        # 브랜드 카드의 '이 카테고리 에코 진단' 버튼
        page.fill("#quickSearch", "삼성 iD SIMPLE")
        page.wait_for_timeout(300)
        page.locator("#quickResults .qr-item[data-qbrand]").first.click()
        page.wait_for_timeout(300)
        page.locator("#brandCard [data-audit-cat]").click()
        page.wait_for_timeout(400)
        check("브랜드 카드 '이 카테고리 에코 진단' → 신용카드 67점 화면 이동", page.locator("#view-audit").is_visible() and "cat=services-financial-creditcards" in page.url and "67" in page.inner_text("#echoIndependence"), page.url)
        page.click("#tab-audit")
        page.wait_for_timeout(200)

        page.fill("#quickSearch", "blog.naver.com")
        page.wait_for_timeout(300)
        dres = page.locator("#quickResults .qr-item[data-qdomain]")
        check("빠른 검색 'blog.naver.com' → 도메인 결과 표시(레버리지 88)", dres.count() >= 1 and "레버리지 88" in dres.first.inner_text(), dres.first.inner_text().replace("\n", " | ")[:100])
        dres.first.click()
        page.wait_for_timeout(400)
        check("도메인 검색 결과 클릭 → 도메인 X-Ray 탭 이동·blog.naver.com 선택", page.locator("#view-domain").is_visible() and "tab=domain" in page.url and "d=blog.naver.com" in page.url and "blog.naver.com" in page.inner_text("#domainSimResult"), page.url)

        # 1-8. 빠른 검색 0건
        page.fill("#quickSearch", "zzzz없는검색어")
        page.wait_for_timeout(300)
        check("빠른 검색 0건 → 안내 문구 표시", page.locator("#quickResults .qr-empty").count() == 1 and "일치하는 주제·브랜드·도메인이 없습니다" in page.inner_text("#quickResults"), page.inner_text("#quickResults")[:80])
        page.fill("#quickSearch", "")
        page.keyboard.press("Escape")

        # 2. 도메인 X-Ray 탭
        page.wait_for_selector("#levList .lev-row")
        lev_rows = page.locator("#levList .lev-row")
        first_lev = lev_rows.first.inner_text().replace("\n", " ")
        check("도메인 X-Ray: 레버리지 순위 12행 — 1위 blog.naver.com 88 · 인용 42건 · 9/10 질문 · AI 3/6 · 영향 브랜드 91개",
              lev_rows.count() == 12 and "blog.naver.com" in first_lev and "88" in first_lev and "42건" in first_lev and "9/10" in first_lev and "3/6" in first_lev and "91개" in first_lev, first_lev[:140])
        lev_txt = page.inner_text("#levList")
        check("도메인 레버리지 순위: genrank.com 60 · fchamall.com 34 · youtube.com 20 등 후속 순위", all(k in lev_txt for k in ["genrank.com", "60", "fchamall.com", "34", "jumpo.shop", "mystudycafe.com", "youtube.com", "20"]))
        dom_sim_txt = page.inner_text("#domainSimResult").replace("\n", " ")
        check("도메인 X-Ray 시뮬레이터: blog.naver.com — 인용 42건·9/10 질문·AI 3/6(네이버 브리핑·네이버 AI탭·구글 AI 요약)·영향 브랜드 91개",
              all(k in dom_sim_txt for k in ["blog.naver.com", "42건", "9/10", "3/6", "네이버 브리핑", "네이버 AI탭", "구글 AI 요약", "91개"]), dom_sim_txt[:150])
        sim_body = page.inner_text("#domainSim")
        check("도메인 제외 표: 은행 65 → 87(+22)·커피 64 → 86(+22)·카페 77 → 82(+5)·쇼핑 88 → 87(−1)·고양이 76 → 72(−4) · 영향 9곳 평균 +5.4점",
              all(k in sim_body for k in ["은행", "65 → 87", "+22", "커피", "64 → 86", "카페·베이커리", "77 → 82", "+5", "쇼핑·오픈마켓", "88 → 87", "-1", "고양이 사료·간식", "76 → 72", "-4", "평균 독립성 변화 +5.4점", "에코 주의 → 독립 출처 교차검증 우수"]),
              "sim table ok")
        check("도메인 제외 표 행 9개(이 도메인을 인용한 질문)", page.locator("#domainSim .sim-table tbody tr").count() == 9, page.locator("#domainSim .sim-table tbody tr").count())
        hub_rows = page.locator("#view-domain .pair-table").first.locator("tbody tr").count()
        check("질문별 에코 허브 표 10행 (신용카드 blog.naver.com 7건·AI 2/6 등)", hub_rows == 10 and "mystudycafe.com" in page.inner_text("#view-domain") and "map.naver.com" in page.inner_text("#view-domain"), f"rows={hub_rows}")
        page.select_option("#domainSimSel", "genrank.com")
        page.wait_for_timeout(400)
        dom_sim2 = page.inner_text("#domainSimResult").replace("\n", " ")
        check("도메인 선택(genrank.com) → 시뮬레이터 갱신(17건·8/10 질문·영향 브랜드 70개)", all(k in dom_sim2 for k in ["genrank.com", "17건", "8/10", "70개"]), dom_sim2[:140])
        page.locator('#domainSim [data-dom-open="blog.naver.com"]').click()
        page.wait_for_timeout(300)
        check("'빠른 선택' 칩으로 blog.naver.com 복귀", "blog.naver.com" in page.inner_text("#domainSimResult") and page.input_value("#domainSimSel") == "blog.naver.com", page.input_value("#domainSimSel"))
        pair_txt = page.inner_text("#pairPanel").replace("\n", " ")
        check("AI 간 인용 일치도 10개 질문 평균: 네이버 브리핑 ↔ 네이버 AI탭 0.368(최대 0.75) · GPT-6 Luna 0.007 · 전체 평균 문구",
              all(k in pair_txt for k in ["네이버 브리핑 ↔ 네이버 AI탭", "0.368", "0.75", "0.171", "GPT-6 Luna", "0.007", "10개 질문 평균"]) and page.locator("#pairPanel table.jac-table").count() == 1, pair_txt[:160])
        check("도메인 X-Ray URL: tab=domain&d=blog.naver.com#xray/domain/blog.naver.com", "tab=domain" in page.url and "d=blog.naver.com" in page.url and "#xray/domain/blog.naver.com" in page.url, page.url)
        page.screenshot(path=str(SHOTS / "10_desktop_domain_xray.png"), full_page=True)
        page.locator("#pairPanel").screenshot(path=str(SHOTS / "11_desktop_domain_pairs.png"))
        view_dom_text = page.inner_text("#view-domain")
        check("도메인 X-Ray 화면 이모지 없음·출처 표기", not EMOJI_RE.search(view_dom_text) and "GenRank.com" in view_dom_text)
        # 표에서 질문(은행) 클릭 → 에코 진단 이동
        page.locator("#domainSim .sim-table [data-audit-cat]").first.click()
        page.wait_for_timeout(400)
        check("도메인 제외 표에서 질문 클릭 → 해당 주제 에코 진단(은행 65점) 이동", page.locator("#view-audit").is_visible() and "cat=services-financial-banks" in page.url and "65" in page.inner_text("#echoIndependence"), page.url)

        # 3. 주간 급변 + 교차 위험
        page.goto(f"{BASE}/index.html?tab=wow", wait_until="networkidle")
        page.wait_for_selector("#wowList .wow-row")
        n_wow = page.locator("#wowList .wow-row").count()
        check("주간 급변 탭: 전역 목록(±5위 이상 76건)", n_wow == 76 and "76" in page.inner_text("#wowCount"), f"{n_wow}건 / {page.inner_text('#wowCount')}")
        risk = page.locator("#riskList .risk-row")
        r0 = risk.first.inner_text().replace("\n", " ")
        r_all = page.inner_text("#riskList")
        check("교차 위험 지수 TOP 8: 1위 스팀맨 95(세차·디테일링 28→15 ▲13, Gemini 4/4건=100%)",
              risk.count() == 8 and "스팀맨" in r0 and "95" in r0 and "28→15위" in r0 and "Gemini 4/4건(100%)" in r0, r0[:120])
        check("교차 위험 TOP: 식품안전나라 76 · 스타일워시 디테일링샵 75 · PDFMathTranslate 73 · 엘라비아 C3 71 · 수면밀도 71",
              all(k in r_all for k in ["식품안전나라", "76", "스타일워시 디테일링샵", "75", "PDFMathTranslate", "73", "엘라비아 C3", "수면밀도", "71"]))
        risk_head = page.inner_text("#riskPanel").replace("\n", " ")
        check("교차 위험 지수 공식·기준 문구 (0.6 × 단일 AI 집중도 + 0.4 × min(|순위 변동|/15, 1)) · 급변 76건 중 60+ 17건",
              "0.6 × 단일 AI 집중도" in risk_head and "0.4 × min" in risk_head and "17건" in risk_head, risk_head[:160])
        check("주간 급변 탭: 급등·급락 패널 + 최대 급등/급락 요약", page.locator(".wow-panel").count() == 2 and "최대 급등" in page.inner_text("#wowBody") and "최대 급락" in page.inner_text("#wowBody"))
        check("주간 급변 탭: 신호 요약 칩 6개(전체·단일 AI·대폭·표본 밖·감사 가능·교차 위험)", page.locator(".sig-summary [data-wowsig]").count() == 6, page.inner_text(".sig-summary").replace("\n", " ")[:160])
        check("주간 급변 탭 URL tab=wow", "tab=wow" in page.url, page.url)
        wc_links = page.locator("#wowList a.wr-cat").count()
        wb_links = page.locator("#wowList a.wr-name").count()
        wc_href = page.locator("#wowList a.wr-cat").first.get_attribute("href") or ""
        wb_href = page.locator("#wowList a.wr-name").first.get_attribute("href") or ""
        check("주간 급변 76건 각 행에 카테고리(/ko-kr/c/)·브랜드(/ko-kr/e/) GenRank 원본 링크", wc_links == 76 and wb_links == 76 and wc_href.startswith("https://www.genrank.com/ko-kr/c/") and wb_href.startswith("https://www.genrank.com/ko-kr/e/"), f"{wc_links}/{wb_links} {wc_href[:50]} {wb_href[:50]}")
        wbody = page.inner_text("#view-wow")
        check("주간 급변 화면 이모지 없음", not EMOJI_RE.search(wbody), EMOJI_RE.findall(wbody)[:5])
        page.locator("#riskPanel").screenshot(path=str(SHOTS / "12_desktop_wow_risk.png"))
        page.screenshot(path=str(SHOTS / "13_desktop_wow_tab.png"), full_page=True)

        # 신호 필터
        page.click('[data-wowsig="risk"]')
        page.wait_for_timeout(300)
        n_risk = page.locator("#wowList .wow-row").count()
        check("신호 필터 '교차 위험 60+' → 17건", n_risk == 17 and "17 / 76" in page.inner_text("#wowCount"), f"{n_risk} / {page.inner_text('#wowCount')}")
        check("교차 위험 배지(.sig-risk) 표시", page.locator("#wowList .sig-risk").count() >= 1, page.locator("#wowList .sig-risk").count())
        page.click('[data-wowsig="single"]')
        page.wait_for_timeout(300)
        check("신호 필터 '단일 AI 쏠림' → 16건", page.locator("#wowList .wow-row").count() == 16 and "16 / 76" in page.inner_text("#wowCount"), page.inner_text("#wowCount"))
        first_row = page.locator("#wowList .wow-row").first.inner_text().replace("\n", " ")
        check("단일 AI 쏠림 행: 신호 배지·최다 언급 AI 표시", page.locator("#wowList .sig-single").count() >= 1 and "단일 AI 쏠림" in first_row and "최다 언급 AI" in first_row, first_row[:140])
        page.screenshot(path=str(SHOTS / "14_desktop_wow_single.png"), full_page=True)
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
        page.screenshot(path=str(SHOTS / "15_desktop_wow_empty.png"), full_page=True)
        page.click("#btnWowReset")
        page.wait_for_selector("#wowList .wow-row")
        check("주간 급변 필터 초기화 → 76건 복원", page.locator("#wowList .wow-row").count() == 76 and page.input_value("#wowQuery") == "", page.inner_text("#wowCount"))

        # 급변 항목 '출처 감사 보기' → 감사 화면 이동
        page.select_option("#wowCat", "services-financial-creditcards")
        page.wait_for_timeout(300)
        page.locator("#wowList [data-audit-cat]").first.click()
        page.wait_for_selector("#auditVerdict")
        check("급변 항목 '출처 감사 보기' → 해당 카테고리 감사 화면 이동", page.locator("#view-audit").is_visible() and "cat=services-financial-creditcards" in page.url and "tab=wow" not in page.url, page.url)

        # ---------------- 4. 블라인드 근거 원문 검증 ----------------
        page.goto(f"{BASE}/index.html?tab=blind&cat=services-financial-creditcards", wait_until="networkidle")
        page.wait_for_selector("#blindGrid button.blind-card")
        pre_text = page.inner_text("#blindGrid")
        check("블라인드: 답변 6개·선택 전 브랜드 가림", page.locator("#blindGrid button.blind-card").count() == 6 and "신한카드" not in pre_text and "삼성 iD" not in pre_text and "브랜드A" in pre_text, pre_text[:120].replace("\n", " "))
        check("블라인드: 선택 전 AI 이름 숨김", all(x not in pre_text for x in ["Claude", "GPT", "네이버", "Google", "Gemini"]))
        check("블라인드: 마스킹 하이라이트·답변별 인용 도메인 개수 표시", page.locator("#blindGrid .bc-excerpt mark").count() >= 1 and "인용 도메인" in pre_text and "가장 타당한 근거" in page.inner_text(".blind-intro"))
        page.screenshot(path=str(SHOTS / "16_desktop_blind_question.png"), full_page=True)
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
        check("블라인드 화면 이모지 없음·GenRank 원본 링크(카테고리·질문)", not EMOJI_RE.search(bbody) and page.locator("#view-blind a[href^='https://www.genrank.com/ko-kr/c/']").count() >= 1 and page.locator("#view-blind a[href^='https://www.genrank.com/ko-kr/q/']").count() >= 1)
        page.screenshot(path=str(SHOTS / "17_desktop_blind_revealed.png"), full_page=True)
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
        page.screenshot(path=str(SHOTS / "18_desktop_blind_empty.png"), full_page=True)
        page.click("#btnBlindReset")
        page.wait_for_selector("#blindGrid .blind-card")
        check("블라인드 필터 초기화 → 감사 가능한 주제로 이동", page.locator("#blindGrid .blind-card").count() == 6, page.url)

        # ---------------- 5. 출처 독립성 순위 + 주간 급변 이상치 요약 ----------------
        page.goto(f"{BASE}/index.html?tab=rank", wait_until="networkidle")
        page.wait_for_selector(".rank-row")
        first_rank = page.locator(".rank-row").first.inner_text().replace("\n", " ")
        last_rank = page.locator(".rank-row").last.inner_text().replace("\n", " ")
        check("독립성 순위: 10개 주제·지수 내림차순 (1위 쇼핑·오픈마켓 88 · 10위 커피 64)", page.locator(".rank-row").count() == 10 and "쇼핑·오픈마켓" in first_rank and "88" in first_rank and "커피" in last_rank and "64" in last_rank, first_rank[:60] + " / " + last_rank[:60])
        sum_text = page.inner_text("#anomalySummary").replace("\n", " ")
        check("독립성 순위: 주간 급변 이상치 요약 (76건 · 단일 AI 쏠림 16 · 대폭 23 · 표본 밖 52 · 감사 가능 12)",
              all(k in sum_text for k in ["76건", "단일 AI 쏠림", "대폭 변동", "16", "23", "52", "12"]) and "급변" in sum_text, sum_text[:140])
        check("독립성 순위 URL tab=rank", "tab=rank" in page.url, page.url)
        rc_links = page.locator(".rank-row a.rk-name[href^='https://www.genrank.com/ko-kr/c/']").count()
        check("독립성 순위 — 10개 주제 각 행에 카테고리 GenRank 원본 링크·정적 감사 페이지 링크", rc_links == 10 and page.locator(".rank-row a.gr-local").count() == 10, f"{rc_links} / {page.locator('.rank-row a.gr-local').count()}")
        rbody = page.inner_text("#view-rank")
        check("독립성 순위 화면 이모지 없음", not EMOJI_RE.search(rbody), EMOJI_RE.findall(rbody)[:5])
        page.screenshot(path=str(SHOTS / "19_desktop_rank.png"), full_page=True)
        page.click("#btnRankToDomain")
        page.wait_for_selector("#levList .lev-row")
        check("독립성 순위 '도메인 X-Ray 보기' → 도메인 X-Ray 탭", page.locator("#view-domain").is_visible() and "tab=domain" in page.url, page.url)
        page.click("#tab-rank")
        page.wait_for_selector(".rank-row")
        page.click("#btnRankToWow")
        page.wait_for_selector("#wowList .wow-row")
        check("독립성 순위 '주간 급변 전체 보기' → 주간 급변 탭", page.locator("#view-wow").is_visible() and "tab=wow" in page.url, page.url)
        page.click("#tab-rank")
        page.wait_for_selector(".rank-row")
        page.locator(".rank-row [data-audit-cat]").first.click()
        page.wait_for_selector("#auditVerdict")
        check("독립성 순위 '감사 보기' → 해당 주제 감사 화면 (88점)", page.locator("#view-audit").is_visible() and "88" in page.inner_text("#echoIndependence") and "tab=rank" not in page.url, page.inner_text("#echoLevel"))

        # 6. 워치리스트 + 새 측정 주 도착 배지 (localStorage 시뮬레이션)
        page.goto(BASE + "/index.html", wait_until="networkidle")
        page.wait_for_selector("#auditVerdict")
        page.wait_for_timeout(300)
        check("새로고침 후 워치리스트 유지(2곳: 외식 79·신용카드 67)·체크리스트 유지(1/4)",
              page.locator("#watchStrip .watch-chip").count() == 2 and "79" in page.inner_text("#watchStrip") and "67" in page.inner_text("#watchStrip") and "1/4 완료" in page.inner_text("#chkProgress"),
              page.inner_text("#watchStrip").replace("\n", " ")[:100])
        page.evaluate("() => localStorage.setItem('sea_seen_v1', JSON.stringify({week: '2026-12-13', generated: '2026-12-14T00:00:00+00:00'}))")
        page.reload(wait_until="networkidle")
        page.wait_for_selector("#auditVerdict")
        page.wait_for_timeout(300)
        badge = page.locator("#newWeekBadge")
        badge_txt = badge.inner_text().replace("\n", " ") if badge.count() else ""
        check("새 측정 주 도착 배지: 지난 확인 2026-12-13 → 현재 2026-12-20 · 워치리스트 2곳 재측정",
              badge.count() == 1 and "새 측정 주 데이터가 도착했습니다" in badge_txt and "2026-12-13" in badge_txt and "2026-12-20" in badge_txt and "2곳" in badge_txt, badge_txt[:140])
        page.screenshot(path=str(SHOTS / "09_desktop_watchlist_newweek.png"), full_page=False)
        page.click("#btnSeenConfirm")
        page.wait_for_timeout(300)
        seen_ls = page.evaluate("() => localStorage.getItem('sea_seen_v1')")
        check("확인 완료 → 배지 사라짐·sea_seen_v1 이 2026-12-20으로 저장", page.locator("#newWeekBadge").count() == 0 and seen_ls and "2026-12-20" in seen_ls, seen_ls)
        page.reload(wait_until="networkidle")
        page.wait_for_selector("#auditVerdict")
        check("다시 새로고침 → 같은 측정 주에서는 새 측정 주 배지 없음", page.locator("#newWeekBadge").count() == 0)
        page.locator('[data-watch-open="services-financial-creditcards"]').click()
        page.wait_for_timeout(300)
        check("워치리스트 칩 클릭 → 신용카드 에코 진단(67점) 열림", "cat=services-financial-creditcards" in page.url and "67" in page.inner_text("#echoIndependence"), page.url)

        # 7. 에코 진단 0건(발언록 없는 주제) → 빈 상태 + 필터 초기화
        page.goto(f"{BASE}/index.html?tab=audit&cat=products-baby-toys", wait_until="networkidle")
        page.wait_for_selector("#auditEmpty")
        check("에코 진단 0건: 빈 상태 안내 + 필터 초기화 버튼", "0건" in page.inner_text("#auditEmpty") and page.locator("#btnAuditReset").count() == 1 and "필터 초기화" in page.inner_text("#btnAuditReset"), page.inner_text("#auditEmpty").replace("\n", " ")[:110])
        page.screenshot(path=str(SHOTS / "07_desktop_audit_empty.png"), full_page=True)
        page.click("#btnAuditReset")
        page.wait_for_selector("#auditVerdict")
        check("에코 진단 필터 초기화 → 감사 가능한 첫 주제(외식)로 이동", "cat=services-restaurant-brands" in page.url and page.locator("#auditVerdict").count() == 1, page.url)

        # 딥링크 복원 (쿼리 + 해시)
        page.goto(f"{BASE}/index.html?tab=blind&cat=places-accommodations", wait_until="networkidle")
        page.wait_for_selector("#blindGrid button.blind-card")
        check("딥링크 복원 (tab=blind&cat=호텔·숙박)", page.locator("#view-blind").is_visible() and page.locator("#blindGrid button.blind-card").count() == 6 and "places-accommodations" in page.url, page.url)
        page.goto(f"{BASE}/index.html#xray/domain/genrank.com", wait_until="networkidle")
        page.wait_for_selector("#levList .lev-row")
        check("해시 고정 링크 복원 (#xray/domain/genrank.com)", page.locator("#view-domain").is_visible() and page.input_value("#domainSimSel") == "genrank.com" and "d=genrank.com" in page.url, page.url)
        page.goto(f"{BASE}/index.html#xray/audit/services-financial-creditcards", wait_until="networkidle")
        page.wait_for_selector("#auditVerdict")
        check("해시 고정 링크 복원 (#xray/audit/services-financial-creditcards)", page.locator("#view-audit").is_visible() and "cat=services-financial-creditcards" in page.url and "67" in page.inner_text("#echoIndependence"), page.url)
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
        lp.screenshot(path=str(SHOTS / "22_loading_banner.png"), full_page=False)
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
        ep.screenshot(path=str(SHOTS / "23_error_network.png"), full_page=False)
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
        tp.screenshot(path=str(SHOTS / "24_error_timeout.png"), full_page=False)
        tp.route("**/data/jury_data.json", lambda route: route.fulfill(path=str(ROOT / "data" / "jury_data.json"), content_type="application/json"))
        tp.click("#btnRetry")
        tp.wait_for_selector("#auditVerdict", timeout=8000)
        check("타임아웃 후 다시 불러오기 → 복구", tp.locator("#errorBanner").is_hidden() and tp.locator("#auditVerdict").count() == 1)
        tctx.close()

        # ---------------- 모바일 390×844 ----------------
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, accept_downloads=True)
        mp = mctx.new_page()
        mp.on("console", lambda m: console_errors.append("mobile: " + m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: page_errors.append("mobile: " + str(e)))
        mp.goto(BASE + "/index.html", wait_until="networkidle")
        mp.wait_for_selector("#auditVerdict")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 첫 화면(에코 진단, 탭 5개)", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "25_mobile_quicksearch.png"), full_page=False)
        mp.screenshot(path=str(SHOTS / "26_mobile_audit.png"), full_page=True)

        # 터치 영역 44px 이상 (검색창·찾기·탭·주제 칩·버튼)
        sizes = mp.evaluate("""() => {
          const h = (sel) => { const el = document.querySelector(sel); if (!el) return null; const r = el.getBoundingClientRect(); return Math.round(r.height * 10) / 10; };
          return { search: h('#quickSearch'), go: h('#quickGo'), tab: h('.tabs .tab.is-active'), pchip: h('#auditPicker .pchip'), btn: h('#btnPng'), tabsScroll: (() => { const t = document.querySelector('.tabs'); return {sw: t.scrollWidth, cw: t.clientWidth, wrap: getComputedStyle(t).flexWrap}; })() };
        }""")
        check("모바일 터치 영역 44px 이상 — 검색창·찾기·탭·주제 칩·버튼",
              all(sizes.get(k) is not None and sizes[k] >= 43.5 for k in ["search", "go", "tab", "pchip", "btn"]), sizes)
        check("모바일 상단 탭은 한 줄 가로 스크롤 스트립(flex-wrap: nowrap · overflow-x auto)", sizes["tabsScroll"]["wrap"] == "nowrap" and sizes["tabsScroll"]["sw"] > sizes["tabsScroll"]["cw"], sizes["tabsScroll"])

        mp.click("#tab-domain")
        mp.wait_for_selector("#levList .lev-row")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 도메인 X-Ray 탭", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "27_mobile_domain.png"), full_page=True)

        mp.click("#tab-wow")
        mp.wait_for_selector("#wowList .wow-row")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 주간 급변 탭", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "28_mobile_wow.png"), full_page=True)

        mp.click("#tab-blind")
        mp.wait_for_selector("#blindGrid .blind-card")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 블라인드 검증", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "29_mobile_blind.png"), full_page=True)

        mp.click("#tab-rank")
        mp.wait_for_selector(".rank-row")
        mp.wait_for_timeout(300)
        ov = mp.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        check("모바일(390) 가로 넘침 없음 — 독립성 순위", ov["sw"] <= ov["iw"] + 1, ov)
        mp.screenshot(path=str(SHOTS / "30_mobile_rank.png"), full_page=True)
        mctx.close()

        # ---------------- JS 비활성: 정적 index.html만으로 핵심 감사 결과가 보이는지 ----------------
        nctx = browser.new_context(viewport={"width": 1280, "height": 900}, java_script_enabled=False)
        np = nctx.new_page()
        np.goto(BASE + "/index.html", wait_until="load")
        st = np.inner_text("#staticSummary")
        check("JS 실행 전 정적 HTML에 v6 핵심 결과 노출 (외식 79·신용카드 67·76건·레버리지 88·42건·9/10 질문·0.368·스팀맨 95)",
              np.locator("#staticSummary").is_visible() and all(k in st for k in ["79", "67", "76건", "16건", "23건", "52건", "12건", "급등 65", "급락 11", "88", "64", "blog.naver.com", "42건", "9/10", "3/6", "91개", "0.368", "스팀맨", "95"]),
              st[:100].replace("\n", " "))
        nojs_idx = np.inner_text(".static-index")
        check("JS 없이 정적 색인에 도메인 X-Ray 21곳 그룹·링크(d/blog.naver.com/)", "도메인 X-Ray 21곳" in nojs_idx and np.locator('.static-index a[href="d/blog.naver.com/"]').count() == 1)
        np.locator("#staticSummary").scroll_into_view_if_needed()
        np.wait_for_timeout(200)
        np.screenshot(path=str(SHOTS / "31_static_nojs_summary.png"), full_page=False)
        np.goto(BASE + "/c/services-financial-creditcards/index.html", wait_until="load")
        cbody = np.inner_text("body")
        check("정적 카테고리 페이지(JS 없이) — 신용카드 67점·에코 주의·GenRank 원본 링크",
              "67" in cbody and "에코 주의" in cbody and np.locator('a[href*="genrank.com/ko-kr/c/services-financial-creditcards"]').count() >= 1,
              cbody[:80].replace("\n", " "))
        np.screenshot(path=str(SHOTS / "32_static_category_creditcards.png"), full_page=False)
        np.goto(BASE + "/q/restaurant-brands-best-general/index.html", wait_until="load")
        qbody = np.inner_text("body")
        check("정적 질문 페이지(JS 없이) — 6개 AI 원문 응답·인용 출처·독립성 지수 79·도메인 페이지 링크",
              np.locator(".resp").count() == 6 and "출처 독립성 지수" in qbody and "79" in qbody and "출처: GenRank.com" in qbody and np.locator('a[href="../../d/blog.naver.com/"]').count() >= 1,
              f"resp={np.locator('.resp').count()}")
        np.screenshot(path=str(SHOTS / "33_static_question.png"), full_page=False)
        np.goto(BASE + "/d/blog.naver.com/index.html", wait_until="load")
        dbody = np.inner_text("body")
        check("정적 도메인 X-Ray 페이지(JS 없이) — blog.naver.com 인용 42건·9/10 질문·레버리지 88·은행 65 → 87·출처 표기",
              all(k in dbody for k in ["blog.naver.com", "42건", "9/10", "88", "은행", "65 → 87", "+22", "커피", "64 → 86", "출처: GenRank.com", "도메인 X-Ray"]),
              dbody[:100].replace("\n", " "))
        np.screenshot(path=str(SHOTS / "34_static_domain_blognaver.png"), full_page=False)
        nctx.close()
        browser.close()

    httpd.shutdown()
    slow.shutdown()
    hang.shutdown()

    # ---------------- 정적 검사: API 키 비노출·출처·측정 주 표기·구 표현 제거·문서 ----------------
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

    # v6 정적 검사
    check("index.html·app.js·README에 이모지 아이콘 없음(정적)", not EMOJI_RE.search(idx) and not EMOJI_RE.search(appj) and not EMOJI_RE.search(readme),
          {"idx": EMOJI_RE.findall(idx)[:3], "app": EMOJI_RE.findall(appj)[:3], "readme": EMOJI_RE.findall(readme)[:3]})
    check("v6 정적 index.html에 JS 없이 보이는 실제 수치 (외식 79·신용카드 67·76건·16·23·52·12·65·11·순위 88→64·blog.naver.com 42건·0.368·스팀맨 95)",
          all(k in idx for k in ['id="staticSummary"', "출처 독립성 지수 · 외식 프랜차이즈", "<strong>79</strong>", "<strong>67</strong>", "76건", "급등 65", "급락 11", "16건", "23건", "52건", "12건", "쇼핑·오픈마켓", "88", "커피", "64", "42건", "9/10", "3/6", "0.368", "스팀맨", "95"]),
          [k for k in ["<strong>79</strong>", "<strong>67</strong>", "76건", "급등 65", "급락 11", "16건", "23건", "52건", "12건", "42건", "0.368", "스팀맨"] if k not in idx])
    idx_c = idx.count("https://www.genrank.com/ko-kr/c/")
    check("v6 정적 index.html에 GenRank.com 원본 링크 직접 배치 (카테고리 /ko-kr/c/ 12개 이상·질문 /ko-kr/q/·출처 /sources)",
          idx_c >= 12 and "https://www.genrank.com/ko-kr/q/restaurant-brands-best-general" in idx and "https://www.genrank.com/ko-kr/sources" in idx, f"c={idx_c}")
    check("README 상단에 사용한 GenRank API v2 경로 요약 표 (본문 1~70행)",
          all(k in readme.split("## 1. 작품 소개")[0] for k in ["GET /api/v2/categories", "GET /api/v2/models", "GET /api/v2/runs", "/categories/{key}/matrix", "/categories/{key}/rankings", "/categories/{key}/questions", "/questions/{slug}/results"]))
    check("README에 사용한 GenRank API v2 경로 목록 표·상세 경로",
          all(k in readme for k in ["API v2 경로", "GET /api/v2/categories", "GET /api/v2/models", "GET /api/v2/runs",
                                    "/categories/{key}/matrix", "/categories/{key}/rankings", "/categories/{key}/questions", "/questions/{slug}/results"]),
          "경로 표 확인")
    check("README에 정적 페이지·검색 노출·자동 갱신 안내", all(k in readme for k in ["build_static_pages.py", "og-image.png", "sitemap.xml", "robots.txt", "d/{domain}", "weekly-refresh.yml", "Jaccard", "레버리지", "교차 위험"]))
    check("index.html 메타: og:image·canonical·description·og:title", all(k in idx for k in ["og:image", "assets/og-image.png", 'rel="canonical"', 'name="description"', 'property="og:title"']))
    wf = ROOT / "scripts" / "weekly-refresh.workflow.yml"
    wft = wf.read_text(encoding="utf-8") if wf.exists() else ""
    check("GitHub Actions 주간 자동 갱신 워크플로 내용(scripts/weekly-refresh.workflow.yml · cron · GENRANK_API_KEY 시크릿 · main/gh-pages 푸시 · README 안내)",
          wf.exists() and "schedule:" in wft and "cron:" in wft and "secrets.GENRANK_API_KEY" in wft and "gh-pages" in wft and "build_static_pages.py" in wft and "weekly-refresh.workflow.yml" in readme, wft[:60])
    cat_pages = list((ROOT / "c").glob("*/index.html"))
    q_pages = list((ROOT / "q").glob("*/index.html"))
    d_pages = list((ROOT / "d").glob("*/index.html"))
    smap = (ROOT / "sitemap.xml").read_text(encoding="utf-8") if (ROOT / "sitemap.xml").exists() else ""
    check("정적 페이지: 카테고리 60·질문 10·도메인 21 + sitemap(92 URL)·robots.txt·.nojekyll",
          len(cat_pages) == 60 and len(q_pages) == 10 and len(d_pages) == 21 and smap.count("<loc>") == 92 and (ROOT / "robots.txt").exists() and (ROOT / ".nojekyll").exists(),
          f"c={len(cat_pages)} q={len(q_pages)} d={len(d_pages)} loc={smap.count('<loc>')}")
    cpage = (ROOT / "c" / "services-restaurant-brands" / "index.html").read_text(encoding="utf-8") if (ROOT / "c" / "services-restaurant-brands" / "index.html").exists() else ""
    qpage = (ROOT / "q" / "restaurant-brands-best-general" / "index.html").read_text(encoding="utf-8") if (ROOT / "q" / "restaurant-brands-best-general" / "index.html").exists() else ""
    dpage = (ROOT / "d" / "blog.naver.com" / "index.html").read_text(encoding="utf-8") if (ROOT / "d" / "blog.naver.com" / "index.html").exists() else ""
    check("정적 카테고리 페이지: 출처 독립성 79·GenRank 원본 링크(/c/·/e/)·출처 표기",
          "79" in cpage and "출처 독립성 지수" in cpage and "https://www.genrank.com/ko-kr/c/services-restaurant-brands" in cpage
          and "https://www.genrank.com/ko-kr/e/" in cpage and "출처: GenRank.com" in cpage and "공식 순위" in cpage,
          cpage[:80])
    check("정적 질문 페이지: 6개 AI 응답·인용 출처·질문 원본 링크·도메인 페이지 링크",
          qpage.count('class="resp"') == 6 and "출처 독립성 지수" in qpage and "https://www.genrank.com/ko-kr/q/restaurant-brands-best-general" in qpage and "출처: GenRank.com" in qpage and 'href="../../d/blog.naver.com/"' in qpage,
          f"resp={qpage.count('class=\"resp\"')}")
    check("정적 도메인 X-Ray 페이지: blog.naver.com 42건·9/10 질문·레버리지 88·은행 65 → 87·커피 64 → 86·canonical·출처",
          all(k in dpage for k in ["blog.naver.com", "42건", "9/10", "레버리지", "88", "65 → <b>87</b>", "+22", "64 → <b>86</b>", "출처: GenRank.com", "https://lucyleeswiss-lab.github.io/genrank-ai-jury/d/blog.naver.com/"]),
          dpage[:80])
    og = ROOT / "assets" / "og-image.png"
    check("공유 그림 assets/og-image.png 존재(1200×630)", og.exists() and og.stat().st_size > 50000, og.stat().st_size if og.exists() else 0)
    check("정적 페이지에 금지 표현 없음", not any(w in cpage or w in qpage or w in dpage for w in BANNED))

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
