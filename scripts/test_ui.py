#!/usr/bin/env python3
"""AI 취향 블라인드 월드컵 (v7) — 로컬 서버 + 헤드리스 Chromium(Playwright) UI 검증·스크린샷

검증 범위
  · 홈: 한 줄 제목·설명, 「월드컵 시작」(오늘의 6경기) / 「자유 6경기」, 주제 필터 칩 7종, 데이터 규모·신선도, 내 기록(localStorage)
  · 게임 6라운드: 질문·A/B 이름 가린 실제 응답 발췌(모델명 비노출) → 선택 → 즉시 정체·제공사·추천 브랜드 Top 3·인용 수·
    공식 1위 비교·GenRank 질문 원문 링크 공개 → 다음 라운드. 라운드마다 서로 다른 모델 2곳, 연속 라운드 같은 대결 쌍 회피
  · 결과: 닮은 AI(동률 공동 표기)·취향 별명·AI별 선택 수 막대·파생 지표 3종(공식 1위 일치·평균 제시 브랜드·평균 인용 출처)·
    라운드별 요약·도전장 링크 복사·X 공유 링크·localStorage 기록
  · 공유 카드: 캔버스 1080×1350 PNG 미리보기·다운로드(파일명 .png)
  · 도전장: 링크 인코딩(q·p·s) → 새 컨텍스트에서 같은 질문·같은 A/B 배치 재생 → '나 ○○파 vs 상대 △△파, n경기 같은 선택'
    (같은 선택 6/6 · 일부만 같은 링크 3/6) · 잘못된 도전장 링크 오류 안내
  · 오늘의 6경기: 날짜 시드 고정(같은 날 두 번째 방문도 같은 질문), 완료 기록 → 홈 '오늘의 6경기 완료 · 결과 보기' → 재열람
  · 한 질문 대결(#q=slug) · 주제 팩(금융·통신) 6라운드 전부 해당 그룹인지
  · 모바일 390×844: 홈·라운드·공개·결과·공유 모달 가로 넘침 0 · 터치 영역 44px 이상 · A/B 세로 배치
  · 상태: 느린 응답 로딩 배너(2.6초 지연) · HTTP 500 오류 + 다시 불러오기 · 8초 타임아웃 · 빈 결과(duels=[])
  · JS 비활성: 첫 HTML에 히어로·정적 색인 150+ 링크·측정 주·출처 표기
  · 정적 페이지: g/{질문} 60 · m/{AI} 6 · c/ 60 · q/ 10 · d/ 21 — title·description·og:image·canonical·측정 주·출처
  · 정적 검사: API 키 비노출, 이모지 없음, sitemap 158 URL, README(첫 화면 이미지·실행 방법·API 경로 표), 데이터 품질

실행:
    python3 scripts/test_ui.py
결과:
    shots/*.png  +  shots/test_report.json
"""
import base64
import functools
import http.server
import json
import os
import re
import socketserver
import threading
import time
from pathlib import Path

# 번들 Chromium 라이브러리(로컬 환경에 있을 때만) — 없으면 시스템 기본값 사용
_DEPS = Path("/workspace/.pw-browsers/deps/usr/lib/x86_64-linux-gnu")
if _DEPS.exists():
    os.environ["LD_LIBRARY_PATH"] = str(_DEPS) + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")
    if Path("/workspace/.pw-browsers").exists():
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/workspace/.pw-browsers")

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots"
PORT = 8767          # 기본 정적 서버
SLOW_PORT = 8768     # jury_data.json 을 2.6초 늦게 응답 (로딩 배너)
HANG_PORT = 8769     # jury_data.json 을 12초 늦게 응답 (8초 타임아웃)
ERR_PORT = 8770      # jury_data.json 에 HTTP 500
EMPTY_PORT = 8771    # duels 를 빈 배열로 응답 (빈 결과 안내)
BASE = f"http://127.0.0.1:{PORT}"

EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u2700-\u27BF\u2605\u2B50]")
MODEL_NAMES = ["GPT-6 Luna", "네이버 브리핑", "Claude Haiku 5.5", "Gemini 3.5 Flash-Lite", "구글 AI 요약", "네이버 AI탭"]
PACK_GROUPS = {
    "미디어·게임": ["미디어·콘텐츠", "게임"],
    "금융·통신": ["금융", "통신"],
    "여행·공간": ["여행·숙박", "공간"],
    "앱·AI·전자": ["앱·AI", "전자기기", "자동차"],
    "키즈·교육": ["키즈·장난감", "교육·학습"],
    "뷰티·건강": ["뷰티·패션", "건강", "피트니스"],
    "외식·반려동물·생활": ["외식·카페", "식품·음료", "반려동물", "홈·리빙", "쇼핑·플랫폼", "생활 서비스"],
}

results = []


def check(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print(("PASS " if ok else "FAIL ") + name + ((" — " + str(detail)[:220]) if detail and not ok else ""))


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


class ErrorHandler(QuietHandler):
    def do_GET(self):
        if "jury_data.json" in self.path:
            body = b'{"error":"test"}'
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


class EmptyHandler(QuietHandler):
    def do_GET(self):
        if "jury_data.json" in self.path:
            src = json.loads((ROOT / "data" / "jury_data.json").read_text(encoding="utf-8"))
            src["duels"] = []
            body = json.dumps(src, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


class ThreadingServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_servers():
    socketserver.TCPServer.allow_reuse_address = True
    servers = []
    for port, handler in [(PORT, QuietHandler), (SLOW_PORT, SlowHandler), (HANG_PORT, HangHandler),
                          (ERR_PORT, ErrorHandler), (EMPTY_PORT, EmptyHandler)]:
        srv = ThreadingServer(("127.0.0.1", port), functools.partial(handler, directory=str(ROOT)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
    return servers


# ---------------------------------------------------------------------------
# helpers for browser flows
# ---------------------------------------------------------------------------
def body_text(page):
    return page.inner_text("body")


def pick_round(page, side):
    """현재 라운드에서 side(0=A,1=B)를 고르고 공개 정보를 돌려준다."""
    before = body_text(page)
    card = "#cardA" if side == 0 else "#cardB"
    page.click(card)
    page.wait_for_selector("#reveal:not([hidden])", timeout=5000)
    reveal_lead = page.inner_text("#revealLead")
    chosen_h3 = page.inner_text("#revealChosen h3")
    other_h3 = page.inner_text("#revealOther h3")
    chosen_models = [m for m in MODEL_NAMES if m in chosen_h3]
    other_models = [m for m in MODEL_NAMES if m in other_h3]
    brands = page.eval_on_selector_all("#revealChosen .brand-chip", "els => els.map(e => e.innerText.replace(/\\n/g,' '))")
    next_label = page.inner_text("#btnNext")
    return {
        "before": before, "lead": reveal_lead, "chosen": chosen_h3, "other": other_h3,
        "chosen_model": chosen_models[0] if chosen_models else None,
        "other_model": other_models[0] if other_models else None,
        "brands": brands, "next": next_label,
        "question": page.inner_text("#roundQuestion"), "meta": page.inner_text("#roundMeta"),
    }


def play_full_cup(page, sides=None, pause=40):
    """6라운드를 sides(길이 6, 0/1) 대로 진행한다. 기본은 모두 A(0)."""
    n = 6 if sides is None else len(sides)
    picks = []
    for i in range(n):
        side = 0 if sides is None else sides[i]
        info = pick_round(page, side)
        picks.append(info)
        page.click("#btnNext")
        page.wait_for_timeout(pause)
    return picks


def parse_challenge_url(url):
    frag = url.split("#", 1)[1]
    out = {}
    for kv in frag.split("&"):
        k, _, v = kv.partition("=")
        out[k] = v
    return out


def main():
    SHOTS.mkdir(exist_ok=True)
    servers = start_servers()
    console_errors = []
    page_errors = []
    failed_local = []

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # =====================================================================
        # 1) 데스크톱 — 홈 · 6라운드 · 결과 · 카드 · 도전장
        # =====================================================================
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True,
                                  permissions=["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("requestfailed", lambda r: failed_local.append(r.url) if "127.0.0.1" in r.url else None)

        page.goto(BASE + "/index.html", wait_until="networkidle")
        page.wait_for_selector("#homeStats .stat-pill", timeout=8000)
        home_text = body_text(page)
        check("홈: 제목·한 줄 설명", "이름을 가린 두 AI" in page.inner_text("#homeTitle") and "당신의 취향은 어느 쪽?" in page.inner_text("#homeTitle"))
        check("홈: 시작 버튼 2개(오늘의 6경기/자유 6경기)", "오늘의 6경기" in page.inner_text("#btnStartToday") and "자유 6경기" in page.inner_text("#btnStartFree"))
        stats = page.inner_text("#homeStats")
        check("홈: 데이터 규모 60질문·6AI·360답변", "60" in stats and "360" in stats and "6" in stats and "측정 주" in stats, stats.replace("\n", " "))
        chips = page.eval_on_selector_all("#topicChips .chip", "els => els.map(e => e.innerText.replace(/\\s+/g,' ').trim())")
        check("홈: 주제 필터 칩 7종", len(chips) == 7 and any("금융·통신" in c for c in chips) and any("미디어·게임" in c for c in chips), chips)
        check("홈: 측정 주·출처 표기", "측정 주" in home_text and "2026-12-20" in home_text and "GenRank.com" in home_text)
        check("홈: 신선도(D+2·다음 측정 주)", "D+2" in page.inner_text("#homeFresh") and "2026-12-27" in page.inner_text("#homeFresh"), page.inner_text("#homeFresh"))
        check("홈: 긴 설명은 접이식 details", page.eval_on_selector("details.home-more", "e => !e.open") and "6라운드 1:1" in (page.text_content("details.home-more") or ""))
        check("홈: 기록 없을 때 내 기록 숨김", page.eval_on_selector("#myRecord", "e => e.hidden"))
        page.screenshot(path=str(SHOTS / "01_desktop_home.png"), full_page=True)

        # ---- 오늘의 6경기 시작 ----
        page.click("#btnStartToday")
        page.wait_for_selector("#screen-game:not([hidden])", timeout=5000)
        check("게임: 라운드 표시 1 / 6", page.inner_text("#roundCount").strip() == "1 / 6", page.inner_text("#roundCount"))
        check("게임: 진행 표시 점 6개·첫 점 활성", page.eval_on_selector_all("#roundTrack .rt-seg", "e => e.length") == 6 and page.eval_on_selector_all("#roundTrack .rt-seg.is-now", "e => e.length") == 1)
        q1 = page.inner_text("#roundQuestion")
        tA, tB = page.inner_text("#textA"), page.inner_text("#textB")
        check("게임: 질문·A/B 발췌 표시", len(q1) > 4 and len(tA) > 80 and len(tB) > 80 and tA != tB, f"q={q1} lenA={len(tA)} lenB={len(tB)}")
        game_text = page.inner_text("#screen-game")
        check("게임: 선택 전 AI 이름 비노출", all(m not in game_text for m in MODEL_NAMES), [m for m in MODEL_NAMES if m in game_text])
        check("게임: GenRank 질문 원문 링크", "/q/" in page.get_attribute("#roundGenrank", "href") and page.get_attribute("#roundGenrank", "href").startswith("https://www.genrank.com/ko-kr/q/"), page.get_attribute("#roundGenrank", "href"))
        check("게임: 주제 메타(오늘의 6경기)", "오늘의 6경기" in page.inner_text("#roundMeta"), page.inner_text("#roundMeta"))
        page.wait_for_timeout(320)
        page.screenshot(path=str(SHOTS / "02_desktop_round_ab.png"))

        # ---- 라운드 1 선택 → 공개 ----
        page.click("#cardA")
        page.wait_for_selector("#reveal:not([hidden])", timeout=5000)
        r1 = {
            "lead": page.inner_text("#revealLead"), "chosen": page.inner_text("#revealChosen h3"), "other": page.inner_text("#revealOther h3"),
            "brands": page.eval_on_selector_all("#revealChosen .brand-chip", "els => els.map(e => e.innerText.replace(/\\n/g,' '))"),
            "stat": page.inner_text("#revealChosen .stat-line"), "off": page.inner_text("#revealChosen .official-line"),
            "next": page.inner_text("#btnNext"), "model_link": page.get_attribute("#roundDuelPage", "href"),
            "chosen_cls": page.get_attribute("#cardA", "class"), "other_cls": page.get_attribute("#cardB", "class"),
            "aria": page.get_attribute("#cardA", "aria-pressed"),
            "chosen_prov": page.inner_text("#revealChosen .prov"), "other_prov": page.inner_text("#revealOther .prov"),
        }
        check("공개: '당신이 고른 A는 ○○'", "당신이 고른 A는" in r1["lead"] and any(m in r1["lead"] for m in MODEL_NAMES), r1["lead"])
        check("공개: 고른/다른 쪽 모델명·제공사", any(m in r1["chosen"] for m in MODEL_NAMES) and any(m in r1["other"] for m in MODEL_NAMES) and bool(r1["chosen_prov"]) and bool(r1["other_prov"]) and r1["chosen_prov"] != r1["other_prov"], r1["chosen"] + " / " + r1["other"] + " / " + r1["chosen_prov"])
        check("공개: 추천 브랜드 Top 3 칩", 1 <= len(r1["brands"]) <= 3, r1["brands"])
        check("공개: 인용 출처 수·추천 브랜드 수 표시", "추천 브랜드" in r1["stat"] and "인용 출처" in r1["stat"], r1["stat"])
        check("공개: 공식 1위 비교 한 줄", "공식 1위" in r1["off"], r1["off"])
        check("공개: 선택 카드 강조·비활성", "is-chosen" in (r1["chosen_cls"] or "") and "is-other" in (r1["other_cls"] or "") and page.eval_on_selector("#cardA", "e => e.disabled") and r1["aria"] == "true")
        check("공개: 다음 버튼·질문 비교 링크", r1["next"].startswith("다음 라운드") and r1["model_link"].startswith("g/"), r1["model_link"])
        page.wait_for_timeout(320)
        page.screenshot(path=str(SHOTS / "03_desktop_reveal.png"))

        # ---- 나머지 5라운드 진행하며 규칙 확인 ----
        rounds = [{"question": q1, "meta": page.inner_text("#roundMeta"), "chosen": r1["chosen"], "other": r1["other"]}]
        # r1 모델명 추출
        for i in range(5):
            page.click("#btnNext")   # 1→2, 2→3, …, 5→6
            page.wait_for_timeout(60)
            q = page.inner_text("#roundQuestion")
            side = [1, 0, 1, 0, 1][i]
            info = pick_round(page, side)
            rounds.append({"question": q, "meta": info["meta"], "chosen": info["chosen"], "other": info["other"], "next": info["next"]})
            if i == 4:
                check("게임: 마지막 라운드 버튼 '결과 보기'", "결과 보기" in info["next"], info["next"])
        page.click("#btnNext")   # 라운드 6 선택 후 → 결과
        page.wait_for_timeout(60)
        page.wait_for_selector("#screen-result:not([hidden])", timeout=5000)

        # 규칙: 라운드마다 서로 다른 모델 2곳 · 같은 쌍 연속 회피
        def models_in(txt):
            return tuple(sorted(m for m in MODEL_NAMES if m in txt))
        pairs, ok_two, ok_diff, ok_consec = 0, True, True, True
        prev_pair = None
        for r in rounds:
            cm = [m for m in MODEL_NAMES if m in r["chosen"]]
            om = [m for m in MODEL_NAMES if m in r["other"]]
            if not cm or not om or cm[0] == om[0]:
                ok_two = False
            pair = tuple(sorted([cm[0] if cm else "?", om[0] if om else "?"]))
            if pair == prev_pair:
                ok_consec = False
            prev_pair = pair
            pairs += 1
        check("게임: 6라운드 질문 6개 서로 다름", len(set(r["question"] for r in rounds)) == 6, [r["question"] for r in rounds])
        check("게임: 라운드마다 서로 다른 AI 2곳", ok_two)
        check("게임: 연속 라운드 같은 대결 쌍 없음", ok_consec, [r["chosen"] + " / " + r["other"] for r in rounds])

        # ---- 결과 화면 ----
        res_text = body_text(page)
        title = page.inner_text("#resultTitle")
        check("결과: 닮은 AI 제목", any(m in title for m in MODEL_NAMES) or "공동 1위" in title, title)
        check("결과: 취향 별명", "취향 별명" in res_text and any(k in res_text for k in ("충성파", "또렷", "탐험가")), res_text[:200])
        dist_n = page.eval_on_selector_all(".dist-row", "e => e.length")
        counts_sum = page.evaluate("() => Array.from(document.querySelectorAll('.dist-row .dc')).reduce((a, e) => a + parseInt(e.innerText) || 0, 0)")
        check("결과: AI별 선택 수 6행·합계 6표", dist_n == 6 and counts_sum == 6, f"{dist_n} / {counts_sum}")
        cards = page.eval_on_selector_all(".metric-card .mk", "els => els.map(e => e.innerText)")
        check("결과: 파생 지표 3종 카드", len(cards) == 3 and any("공식 1위" in c for c in cards) and any("평균 제시 브랜드" in c for c in cards) and any("평균 인용 출처" in c for c in cards), cards)
        ritems = page.eval_on_selector_all(".round-item", "e => e.length")
        check("결과: 라운드별 선택 요약 6행", ritems == 6, ritems)
        check("결과: 각주(측정 주·API v2·출품작 0151)", "측정 주 2026-12-20" in res_text and "API v2" in res_text and "출품작 0151" in res_text)
        xhref = page.get_attribute("a[href*='twitter.com/intent/tweet']", "href")
        check("결과: X 공유 링크", "twitter.com/intent/tweet" in xhref and "text=" in xhref and "url=" in xhref, xhref[:120])
        mid = page.evaluate("() => { const c = JSON.parse(localStorage.getItem('gr_wc_v7_store') || '{}'); return {today: c.today && c.today.date, hist: (c.history || []).length, s: c.today && c.today.desc && c.today.desc.s}; }")
        check("결과: localStorage 오늘의 6경기·히스토리 저장", bool(mid["today"]) and mid["hist"] >= 1 and len(mid["s"] or "") == 6, mid)
        page.wait_for_timeout(360)
        page.screenshot(path=str(SHOTS / "04_desktop_result.png"), full_page=True)

        # ---- 공유 카드 ----
        page.click("#btnCard")
        page.wait_for_selector("#cardModal:not([hidden])", timeout=4000)
        cv = page.evaluate("() => { const c = document.getElementById('shareCanvas'); return {w: c.width, h: c.height, len: c.toDataURL('image/png').length}; }")
        prev_src = page.get_attribute("#sharePreview", "src")
        check("카드: 캔버스 1080×1350 PNG 미리보기", cv["w"] == 1080 and cv["h"] == 1350 and cv["len"] > 20000 and prev_src.startswith("data:image/png"), cv)
        dl_name = ""
        try:
            with page.expect_download(timeout=5000) as dl:
                page.click("#btnDownloadCard")
            dl_info = dl.value
            dl_name = dl_info.suggested_filename
            dl_info.save_as(str(SHOTS / "05_desktop_share_card.png"))
        except Exception as e:  # noqa: BLE001
            check("카드: PNG 다운로드 이벤트", False, str(e)[:120])
        check("카드: PNG 저장 파일명·파일", dl_name.endswith(".png") and (SHOTS / "05_desktop_share_card.png").exists() and (SHOTS / "05_desktop_share_card.png").stat().st_size > 20000, dl_name)
        page.screenshot(path=str(SHOTS / "14b_desktop_card_modal.png"))
        page.click("#btnCloseModal")
        page.wait_for_timeout(100)
        check("카드: 모달 닫기", page.eval_on_selector("#cardModal", "e => e.hidden"))

        # ---- 도전장 링크 복사 ----
        page.click("[data-action='copy-challenge']")
        page.wait_for_timeout(300)
        clip = page.evaluate("() => navigator.clipboard.readText().catch(() => '')")
        check("도전장: 링크 복사(clipboard)", clip.startswith("http") and "#c=1&q=" in clip and "&p=" in clip and "&s=" in clip, clip[:100])
        check("도전장: 토스트 안내", "도전장 링크를 복사" in page.inner_text("#toast"), page.inner_text("#toast"))
        ch_params = parse_challenge_url(clip)
        check("도전장: q 6개·p 6자·s 6비트", len(ch_params["q"].split(",")) == 6 and len(ch_params["p"]) == 6 and len(ch_params["s"]) == 6 and set(ch_params["s"]) <= {"0", "1"}, ch_params)
        res_title_1 = title

        # ---- 같은 컨텍스트: 홈으로 → 오늘의 6경기 완료 기록 ----
        page.click("[data-action='home']")
        page.wait_for_selector("#screen-home:not([hidden])", timeout=4000)
        rec_text = page.inner_text("#myRecord")
        check("홈: 오늘의 6경기 완료 기록 카드", "오늘의 6경기 완료" in rec_text and "결과 보기" in rec_text and "나는" in rec_text, rec_text.replace("\n", " "))
        page.screenshot(path=str(SHOTS / "24_desktop_home_record.png"))
        page.click("[data-action='open-record']")
        page.wait_for_selector("#screen-result:not([hidden])", timeout=4000)
        check("홈: 기록 '결과 보기' 재열람 동일 결과", page.inner_text("#resultTitle") == res_title_1, page.inner_text("#resultTitle"))
        page.click("[data-action='home']")
        page.wait_for_selector("#screen-home:not([hidden])", timeout=4000)

        # ---- 오늘의 6경기 날짜 시드 고정: 다시 시작해도 같은 질문 ----
        page.click("#btnStartToday")
        page.wait_for_selector("#screen-game:not([hidden])", timeout=4000)
        q_again = page.inner_text("#roundQuestion")
        check("오늘의 6경기: 같은 날 같은 첫 질문(날짜 시드)", q_again == rounds[0]["question"], f"{q_again} vs {rounds[0]['question']}")
        page.click("[data-action='quit']")
        page.wait_for_selector("#screen-home:not([hidden])", timeout=4000)

        # ---- 자유 6경기: 무작위로 진행 후 그만두기 ----
        page.click("#btnStartFree")
        page.wait_for_selector("#screen-game:not([hidden])", timeout=4000)
        check("자유 6경기: 라운드 표시·모드", "자유 6경기" in page.inner_text("#roundMeta") and page.inner_text("#roundCount").strip() == "1 / 6", page.inner_text("#roundMeta"))
        pick_round(page, 0)
        page.click("[data-action='quit']")
        page.wait_for_selector("#screen-home:not([hidden])", timeout=4000)

        # ---- 주제 팩: 금융·통신 ----
        page.click("#topicChips .chip[data-pack='money']")
        check("주제 칩: aria-pressed + 시작 버튼 라벨 변경", page.get_attribute("#topicChips .chip[data-pack='money']", "aria-pressed") == "true" and "금융·통신" in page.inner_text("#btnStartToday"), page.inner_text("#btnStartToday").replace("\n", " "))
        page.click("#btnStartToday")
        page.wait_for_selector("#screen-game:not([hidden])", timeout=4000)
        pack_groups_ok = True
        pack_metas = []
        for i in range(6):
            meta = page.inner_text("#roundMeta")
            pack_metas.append(meta)
            if not any(("· " + g + " ›") in meta or (" " + g + " ›") in meta for g in PACK_GROUPS["금융·통신"]):
                pack_groups_ok = False
            info = pick_round(page, 0)
            page.click("#btnNext")
            page.wait_for_timeout(60)
        page.wait_for_selector("#screen-result:not([hidden])", timeout=5000)
        check("주제 팩: 금융·통신 6라운드 전부 해당 그룹", pack_groups_ok, pack_metas[:2])
        check("주제 팩: 결과 kicker에 팩 이름", "금융·통신" in page.inner_text("#resultBody .kicker"), page.inner_text("#resultBody .kicker"))
        page.click("[data-action='home']")
        page.wait_for_selector("#screen-home:not([hidden])", timeout=4000)
        page.click("#topicChips .chip[data-pack='money']")
        check("주제 칩: 다시 눌러 해제", page.get_attribute("#topicChips .chip[data-pack='money']", "aria-pressed") == "false" and "오늘의 6경기" in page.inner_text("#btnStartToday"))

        # ---- 한 질문 대결 (#q=slug) ----
        page.goto(BASE + "/index.html#q=cat-food-brands-trusted-ko", wait_until="networkidle")
        page.wait_for_selector("#screen-game:not([hidden])", timeout=6000)
        check("한 질문 대결: #q= 로 바로 시작", page.inner_text("#roundQuestion") == "가장 믿을 만한 고양이 사료 브랜드는?" and page.inner_text("#roundCount").strip() == "1 / 1", page.inner_text("#roundQuestion") + " / " + page.inner_text("#roundCount"))
        check("한 질문 대결: 모드 메타", "한 질문 대결" in page.inner_text("#roundMeta"), page.inner_text("#roundMeta"))
        page.screenshot(path=str(SHOTS / "08_desktop_single_duel.png"))
        pick_round(page, 0)
        page.click("#btnNext")
        page.wait_for_selector("#screen-result:not([hidden])", timeout=5000)
        check("한 질문 대결: 결과 화면", "한 질문 대결입니다" in body_text(page) and any(m in page.inner_text("#resultTitle") for m in MODEL_NAMES))
        page.click("[data-action='home']")
        page.wait_for_selector("#screen-home:not([hidden])", timeout=4000)

        # ---- 잘못된 도전장 ----
        page.goto(BASE + "/index.html#c=1&q=nope&p=a&s=0", wait_until="networkidle")
        page.wait_for_selector("#challengeBanner", timeout=6000)
        check("잘못된 도전장: 오류 배너", "도전장 링크를 읽을 수 없습니다" in page.inner_text("#challengeSlot"), page.inner_text("#challengeSlot").replace("\n", " ")[:120])
        page.screenshot(path=str(SHOTS / "25_desktop_challenge_invalid.png"))
        page.click("[data-action='challenge-dismiss']")
        page.wait_for_timeout(150)
        check("잘못된 도전장: 닫기 후 해시 제거", page.query_selector("#challengeBanner") is None and page.evaluate("() => location.hash") == "", page.evaluate("() => location.hash"))

        # =====================================================================
        # 2) 도전장: 새 컨텍스트(다른 사람)에서 같은 링크 재생
        # =====================================================================
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
        page2 = ctx2.new_page()
        page2.on("console", lambda m: console_errors.append("ctx2: " + m.text) if m.type == "error" else None)
        page2.on("pageerror", lambda e: page_errors.append("ctx2: " + str(e)))
        page2.goto(clip, wait_until="networkidle")
        page2.wait_for_selector("#challengeBanner", timeout=8000)
        check("도전장: 방문자 홈에 도전장 배너", "친구가 같은 6경기로 도전장을 보냈습니다" in page2.inner_text("#challengeSlot") and page2.query_selector("#btnChallengePlay") is not None)
        page2.screenshot(path=str(SHOTS / "07_desktop_challenge_banner.png"))
        page2.click("#btnChallengePlay")
        page2.wait_for_selector("#screen-game:not([hidden])", timeout=4000)
        check("도전장: 같은 첫 질문", page2.inner_text("#roundQuestion") == rounds[0]["question"], page2.inner_text("#roundQuestion"))
        tA2, tB2 = page2.inner_text("#textA"), page2.inner_text("#textB")
        sender_bits = [int(c) for c in ch_params["s"]]
        # 같은 s(첫 비트 0 → A) 이므로 첫 라운드 A/B 발췌가 보낸 사람의 그 라운드와 같아야 한다
        check("도전장: 같은 A/B 배치(첫 라운드 발췌 동일)", tA2 == tA and tB2 == tB, f"{len(tA2)}/{len(tB2)}")
        check("도전장: 모드 메타", "친구 도전장" in page2.inner_text("#roundMeta"), page2.inner_text("#roundMeta"))
        # 보낸 사람과 같은 선택(sender_bits)으로 6라운드 → 같은 선택 6/6
        for i in range(6):
            pick_round(page2, sender_bits[i])
            page2.click("#btnNext")
            page2.wait_for_timeout(60)
        page2.wait_for_selector("#screen-result:not([hidden])", timeout=5000)
        cr_text = page2.inner_text("#challengeResult")
        check("도전장 결과: 나 ○○파 vs 상대 △△파", "VS" in cr_text and "나 " in cr_text and "상대 " in cr_text and (any(m in page2.inner_text(".cr-title") for m in MODEL_NAMES) or "공동 1위" in page2.inner_text(".cr-title")), page2.inner_text(".cr-title"))
        check("도전장 결과: 6경기 중 6경기 같은 선택", "6경기 중 6경기가 같은 선택" in cr_text, [ln for ln in cr_text.split("\n") if "같은 선택" in ln])
        check("도전장 결과: 라운드별 같음 6개", page2.eval_on_selector_all("#challengeResult .same.is-same", "e => e.length") == 6)
        check("도전장 결과: 상대 1위 표수 = 보낸 사람 s 기준", page2.evaluate("() => document.getElementById('challengeResult').dataset.same") == "6")
        page2.wait_for_timeout(360)
        page2.screenshot(path=str(SHOTS / "06_desktop_challenge_result.png"), full_page=True)

        # ---- 같은 도전장, 다른 선택(3개만 같게) → 3/6 ----
        flip = list(ch_params["s"])
        for pos in (0, 2, 4):
            flip[pos] = "1" if flip[pos] == "0" else "0"
        url_partial = clip.split("#")[0] + "#c=1&q=" + ch_params["q"] + "&p=" + ch_params["p"] + "&s=" + "".join(flip)
        ctx3 = browser.new_context(viewport={"width": 1280, "height": 900})
        page3 = ctx3.new_page()
        page3.on("pageerror", lambda e: page_errors.append("ctx3: " + str(e)))
        page3.goto(url_partial, wait_until="networkidle")
        page3.wait_for_selector("#challengeBanner", timeout=8000)
        page3.click("#btnChallengePlay")
        page3.wait_for_selector("#screen-game:not([hidden])", timeout=4000)
        for i in range(6):
            pick_round(page3, sender_bits[i])   # 내 선택은 원래 s 그대로 → 0,2,4 라운드만 다름
            page3.click("#btnNext")
            page3.wait_for_timeout(60)
        page3.wait_for_selector("#screen-result:not([hidden])", timeout=5000)
        cr3 = page3.inner_text("#challengeResult")
        check("도전장 결과: 일부만 같은 링크 → 3경기 같음", "6경기 중 3경기가 같은 선택" in cr3 and page3.eval_on_selector_all("#challengeResult .same.is-diff", "e => e.length") == 3, [ln for ln in cr3.split("\n") if "같은 선택" in ln])
        ctx3.close()

        # 재도전(같은 도전장 다시 받기)
        page2.click("#challengeResult [data-action='replay']")
        page2.wait_for_selector("#screen-game:not([hidden])", timeout=4000)
        check("도전장: 다시 받기 → 1라운드부터", page2.inner_text("#roundCount").strip() == "1 / 6" and page2.inner_text("#roundQuestion") == rounds[0]["question"])
        ctx2.close()

        # =====================================================================
        # 3) 상태 화면: 로딩(느린 응답) · 오류(500) · 타임아웃(8초) · 빈 결과
        # =====================================================================
        ctx_s = browser.new_context(viewport={"width": 1280, "height": 900})
        ps = ctx_s.new_page()
        ps.goto(f"http://127.0.0.1:{SLOW_PORT}/index.html", wait_until="domcontentloaded")
        ps.wait_for_timeout(600)
        loading_visible = ps.eval_on_selector("#loadBanner", "e => !e.hidden && getComputedStyle(e).display !== 'none'")
        ps.screenshot(path=str(SHOTS / "20_state_loading.png"))
        check("상태: 느린 응답 중 로딩 배너 표시", loading_visible)
        ps.wait_for_selector("#homeStats .stat-pill", timeout=8000)
        check("상태: 로딩 후 정상 렌더·배너 숨김", ps.eval_on_selector("#loadBanner", "e => e.hidden"))
        ctx_s.close()

        ctx_e = browser.new_context(viewport={"width": 1280, "height": 900})
        pe = ctx_e.new_page()
        pe.goto(f"http://127.0.0.1:{ERR_PORT}/index.html", wait_until="domcontentloaded")
        pe.wait_for_selector("#errorPanel:not([hidden])", timeout=6000)
        err_text = pe.inner_text("#errorPanel")
        check("상태: HTTP 500 → 오류 안내·다시 불러오기", "데이터를 불러오지 못했습니다" in err_text and "500" in err_text and pe.query_selector("#btnRetry") is not None, err_text.replace("\n", " ")[:160])
        pe.screenshot(path=str(SHOTS / "21_state_error.png"))
        pe.click("#btnRetry")
        pe.wait_for_timeout(500)
        check("상태: 다시 불러오기 → 여전히 오류면 오류 패널 유지", pe.eval_on_selector("#errorPanel", "e => !e.hidden"))
        ctx_e.close()

        ctx_h = browser.new_context(viewport={"width": 1280, "height": 900})
        ph = ctx_h.new_page()
        t0 = time.time()
        ph.goto(f"http://127.0.0.1:{HANG_PORT}/index.html", wait_until="domcontentloaded")
        ph.wait_for_selector("#errorPanel:not([hidden])", timeout=14000)
        elapsed = time.time() - t0
        check("상태: 8초 타임아웃 → 중단 안내", "너무 늦어" in ph.inner_text("#errorTitle") and 7.0 <= elapsed <= 13.0, f"{elapsed:.1f}s · {ph.inner_text('#errorTitle')}")
        ph.screenshot(path=str(SHOTS / "22_state_timeout.png"))
        ctx_h.close()

        ctx_m = browser.new_context(viewport={"width": 1280, "height": 900})
        pm = ctx_m.new_page()
        pm.goto(f"http://127.0.0.1:{EMPTY_PORT}/index.html", wait_until="domcontentloaded")
        pm.wait_for_selector("#emptyPanel:not([hidden])", timeout=6000)
        check("상태: 빈 결과(duels=[]) → 빈 결과 안내", "지금은 결투 질문이 없습니다" in pm.inner_text("#emptyPanel") and pm.eval_on_selector("#screen-home", "e => e.hidden"))
        pm.screenshot(path=str(SHOTS / "23_state_empty.png"))
        ctx_m.close()
        ctx.close()

        # =====================================================================
        # 4) 모바일 390×844
        # =====================================================================
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                   permissions=["clipboard-read", "clipboard-write"])
        mp = mctx.new_page()
        mp.on("console", lambda m: console_errors.append("mobile: " + m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: page_errors.append("mobile: " + str(e)))

        def overflow(pg):
            return pg.evaluate("() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth")

        mp.goto(BASE + "/index.html", wait_until="networkidle")
        mp.wait_for_selector("#homeStats .stat-pill", timeout=8000)
        check("모바일: 홈 가로 넘침 0", overflow(mp) <= 1, overflow(mp))
        small_targets = mp.evaluate("""() => Array.from(document.querySelectorAll('#btnStartToday, #btnStartFree, #topicChips .chip')).map(e => [e.innerText.replace(/\\s+/g,' ').trim().slice(0,20), Math.round(e.getBoundingClientRect().height)]).filter(x => x[1] < 44)""")
        check("모바일: 홈 터치 영역 44px 이상", len(small_targets) == 0, small_targets)
        mp.wait_for_timeout(450)
        mp.screenshot(path=str(SHOTS / "10_mobile_home.png"), full_page=True)

        mp.click("#btnStartToday")
        mp.wait_for_selector("#screen-game:not([hidden])", timeout=4000)
        mp.wait_for_timeout(300)
        check("모바일: 라운드 가로 넘침 0·A/B 세로 배치", overflow(mp) <= 1 and mp.eval_on_selector("#cardA", "e => e.getBoundingClientRect().top") < mp.eval_on_selector("#cardB", "e => e.getBoundingClientRect().top"), overflow(mp))
        card_h = mp.eval_on_selector("#cardA", "e => Math.round(e.getBoundingClientRect().height)")
        check("모바일: A/B 카드 높이 44px 이상", card_h >= 44, card_h)
        check("모바일: 선택 전 모델명 비노출", all(m not in mp.inner_text("#screen-game") for m in MODEL_NAMES))
        mp.screenshot(path=str(SHOTS / "11_mobile_round.png"), full_page=True)
        mp.tap("#cardA")
        mp.wait_for_selector("#reveal:not([hidden])", timeout=4000)
        mp.wait_for_timeout(400)
        check("모바일: 공개 화면 가로 넘침 0", overflow(mp) <= 1, overflow(mp))
        nxt_h = mp.eval_on_selector("#btnNext", "e => Math.round(e.getBoundingClientRect().height)")
        check("모바일: 다음 버튼 44px 이상", nxt_h >= 44, nxt_h)
        mp.screenshot(path=str(SHOTS / "12_mobile_reveal.png"), full_page=True)
        for i in range(5):
            mp.tap("#btnNext")
            mp.wait_for_timeout(60)
            mp.tap("#cardA")
            mp.wait_for_timeout(60)
        mp.tap("#btnNext")
        mp.wait_for_selector("#screen-result:not([hidden])", timeout=5000)
        mp.wait_for_timeout(400)
        check("모바일: 결과 가로 넘침 0", overflow(mp) <= 1, overflow(mp))
        act_small = mp.evaluate("""() => Array.from(document.querySelectorAll('.result-actions .btn')).map(e => [e.innerText.trim(), Math.round(e.getBoundingClientRect().height)]).filter(x => x[1] < 44)""")
        check("모바일: 결과 버튼 터치 영역 44px 이상", len(act_small) == 0, act_small)
        mp.screenshot(path=str(SHOTS / "13_mobile_result.png"), full_page=True)
        mp.tap("#btnCard")
        mp.wait_for_selector("#cardModal:not([hidden])", timeout=4000)
        mp.wait_for_timeout(300)
        check("모바일: 공유 카드 모달 가로 넘침 0·미리보기", overflow(mp) <= 1 and mp.eval_on_selector("#sharePreview", "e => e.getBoundingClientRect().width > 100"), overflow(mp))
        mp.screenshot(path=str(SHOTS / "14_mobile_share_modal.png"))
        mctx.close()

        # =====================================================================
        # 5) JS 비활성 · 정적 페이지
        # =====================================================================
        nojs = browser.new_context(java_script_enabled=False, viewport={"width": 1280, "height": 900})
        np = nojs.new_page()
        np.goto(BASE + "/index.html", wait_until="load")
        ntext = np.inner_text("body")
        nlinks = np.eval_on_selector_all("a", "e => e.length")
        check("JS 비활성: 히어로·설명·측정 주·출처 표기", "이름을 가린 두 AI" in ntext and "측정 주" in ntext and "출처: GenRank.com" in ntext, len(ntext))
        check("JS 비활성: 정적 색인 링크 150개 이상", nlinks >= 150, nlinks)
        nojs.close()

        sctx = browser.new_context(viewport={"width": 1100, "height": 900})
        sp = sctx.new_page()
        sp.on("console", lambda m: console_errors.append("static: " + m.text) if m.type == "error" else None)

        sp.goto(BASE + "/g/cat-food-brands-trusted-ko/", wait_until="load")
        gt = sp.inner_text("body")
        ghtml = sp.content()
        g_resp = sp.eval_on_selector_all(".resp", "e => e.length")
        check("정적 g/: 질문·6개 AI 응답·브랜드 Top3", "가장 믿을 만한 고양이 사료 브랜드는?" in gt and g_resp == 6 and sp.eval_on_selector_all(".brands", "e => e.length") == 6, g_resp)
        check("정적 g/: 블라인드 대결 링크(#q=)·GenRank 원문·og", "index.html#q=cat-food-brands-trusted-ko" in ghtml and "genrank.com/ko-kr/q/cat-food-brands-trusted-ko" in ghtml and 'property="og:image"' in ghtml and "측정 주 2026-12-20" in gt)
        check("정적 g/: title·description", "고양이 사료" in sp.title() and 'name="description"' in ghtml)
        sp.screenshot(path=str(SHOTS / "15_static_duel_page.png"), full_page=True)

        sp.goto(BASE + "/m/claude-haiku-5.5/", wait_until="load")
        mt = sp.inner_text("body")
        check("정적 m/: AI 이름·1순위 브랜드·인용 도메인·질문별 응답", "Claude Haiku 5.5" in mt and "자주 1순위로 뽑은 브랜드 Top 10" in mt and "자주 인용한 도메인 Top 10" in mt and sp.eval_on_selector_all(".resp", "e => e.length") == 60, sp.eval_on_selector_all(".resp", "e => e.length"))
        sp.screenshot(path=str(SHOTS / "16_static_model_page.png"), full_page=True)

        sp.goto(BASE + "/c/products-pets-cat-food/", wait_until="load")
        ct = sp.inner_text("body")
        check("정적 c/: 카테고리 순위·출처 독립성·g/ 링크", "고양이 사료·간식" in ct and "공식 순위 Top 15" in ct and "출처 독립성 지수" in ct and "g/cat-food-brands-trusted-ko/" in sp.content())
        sp.screenshot(path=str(SHOTS / "17_static_category_page.png"), full_page=False)

        sp.goto(BASE + "/q/cat-food-brands-trusted-ko/", wait_until="load")
        qtxt = sp.inner_text("body")
        check("정적 q/: 인용 출처 감사 유지 + g/ 링크", "출처 독립성 지수" in qtxt and "6개 AI 원문 응답 발췌와 인용 출처" in qtxt and "g/cat-food-brands-trusted-ko/" in sp.content())
        sp.screenshot(path=str(SHOTS / "18_static_question_audit.png"), full_page=False)

        sp.goto(BASE + "/d/blog.naver.com/", wait_until="load")
        dt = sp.inner_text("body")
        check("정적 d/: 도메인 X-Ray 유지", "blog.naver.com" in dt and "도메인 제외 시뮬레이터" in dt)
        sp.screenshot(path=str(SHOTS / "19_static_domain.png"), full_page=False)
        sctx.close()

        browser.close()

    # =====================================================================
    # 6) 정적 검사
    # =====================================================================
    check("콘솔 에러 0", len(console_errors) == 0, console_errors[:3])
    check("JS 페이지 에러 0", len(page_errors) == 0, page_errors[:3])
    check("로컬 요청 실패 0", len(failed_local) == 0, failed_local[:3])

    # 페이지 수: g 60, m 6, c 60, q 10, d 21, index
    gpages = sorted((ROOT / "g").glob("*/index.html"))
    mpages = sorted((ROOT / "m").glob("*/index.html"))
    cpages = sorted((ROOT / "c").glob("*/index.html"))
    qpages = sorted((ROOT / "q").glob("*/index.html"))
    dpages = sorted((ROOT / "d").glob("*/index.html"))
    check("정적 페이지 수: g 60 · m 6 · c 60 · q 10 · d 21", len(gpages) == 60 and len(mpages) == 6 and len(cpages) == 60 and len(qpages) == 10 and len(dpages) == 21,
          f"{len(gpages)}/{len(mpages)}/{len(cpages)}/{len(qpages)}/{len(dpages)}")

    all_pages = [ROOT / "index.html"] + gpages + mpages + cpages + qpages + dpages
    bad_meta = []
    for fp in all_pages:
        t = fp.read_text(encoding="utf-8")
        if not ('<title>' in t and 'name="description"' in t and 'property="og:image"' in t and 'rel="canonical"' in t
                and "측정 주 2026-12-20" in t and "GenRank.com" in t):
            bad_meta.append(str(fp.relative_to(ROOT)))
    check("모든 페이지: title·description·og:image·canonical·측정 주·출처", len(bad_meta) == 0, bad_meta[:5])

    sm = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    n_urls = sm.count("<url>")
    check("sitemap.xml: 158 URL (홈1+g60+m6+c60+q10+d21)", n_urls == 158 and "/g/cat-food-brands-trusted-ko/" in sm and "/m/claude-haiku-5.5/" in sm, n_urls)
    check("robots.txt·.nojekyll", "Sitemap: https://lucyleeswiss-lab.github.io/genrank-ai-jury/sitemap.xml" in (ROOT / "robots.txt").read_text(encoding="utf-8") and (ROOT / ".nojekyll").exists())

    # 이모지 없음 (사용자 화면 파일)
    emoji_hits = []
    for fp in [ROOT / "index.html", ROOT / "assets" / "app.js", ROOT / "assets" / "styles.css"] + gpages[:5] + mpages + cpages[:3] + qpages[:2] + dpages[:2]:
        txt = fp.read_text(encoding="utf-8")
        m = EMOJI_RE.search(txt)
        if m:
            emoji_hits.append(f"{fp.name}:{m.group(0)}")
    check("이모지 없음(앱·정적 페이지)", len(emoji_hits) == 0, emoji_hits[:5])

    # API 키 비노출
    key_val = os.environ.get("GENRANK_API_KEY", "")
    leaked = []
    for fp in ROOT.rglob("*"):
        if not fp.is_file() or ".git" in fp.parts or "data/_cache" in str(fp) or fp.suffix in (".png", ".jpg", ".zip", ".pyc"):
            continue
        if fp.name == "test_ui.py" or "__pycache__" in str(fp):
            continue
        try:
            txt = fp.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if "Bearer " in txt and re.search(r"Bearer\s+[A-Za-z0-9_\-\.]{20,}", txt):
            leaked.append(str(fp.relative_to(ROOT)) + " (Bearer token)")
        if key_val and key_val in txt:
            leaked.append(str(fp.relative_to(ROOT)) + " (env key value)")
    check("API 키 비노출(저장소 파일 스캔)", len(leaked) == 0, leaked[:5])

    # 데이터 품질
    data = json.loads((ROOT / "data" / "jury_data.json").read_text(encoding="utf-8"))
    duels = data.get("duels") or []
    ok_resp = sum(1 for d in duels for r in d.get("responses", []) if r.get("status") == "ok" and r.get("excerpt"))
    long_ex = [len(r["excerpt"]) for d in duels for r in d.get("responses", []) if r.get("excerpt") and len(r["excerpt"]) > 231]
    md_bad = [d["slug"] for d in duels for r in d.get("responses", []) if r.get("excerpt") and ("**" in r["excerpt"] or "](http" in r["excerpt"])]
    min_ok = min(sum(1 for r in d.get("responses", []) if r.get("status") == "ok") for d in duels) if duels else 0
    check("데이터: duels 60 · ok 응답 360 · 질문마다 6개 AI", len(duels) == 60 and ok_resp == 360 and min_ok == 6, f"duels={len(duels)} ok={ok_resp} min={min_ok}")
    check("데이터: 발췌 230자 이내·마크다운 링크 잔여 없음", len(long_ex) == 0 and len(md_bad) == 0, [long_ex[:3], md_bad[:3]])
    check("데이터: 측정 주 2026-12-20·방법론 7.2·출처", data.get("week_start") == "2026-12-20" and str(data.get("methodology_version")) == "7.2" and data.get("source") == "GenRank.com")

    # README
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    r_checks = {
        "v7 이름": "AI 취향 블라인드 월드컵" in readme,
        "첫 화면 이미지": "![첫 화면](shots/01_desktop_home.png)" in readme,
        "실행 방법(정적 서버)": "python3 -m http.server" in readme,
        "데이터 재수집·키 환경변수": "GENRANK_API_KEY" in readme and "fetch-duels" in readme and "build-duels" in readme,
        "API v2 경로 표": "| 경로" in readme and "/questions/{slug}/results" in readme and "/categories/{key}/questions" in readme,
        "빈 결과·오류 안내": "빈 결과" in readme and "오류" in readme,
        "주간 자동 갱신 안내": "weekly-refresh.workflow.yml" in readme,
        "정적 페이지 목록": "g/" in readme and "m/" in readme,
        "테스트 명령": "python3 scripts/test_ui.py" in readme,
    }
    for k, v in r_checks.items():
        check("README: " + k, v)

    # 리포트
    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    (SHOTS / "test_report.json").write_text(json.dumps({"passed": passed, "total": total, "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n=== {passed}/{total} PASS ===")
    for srv in servers:
        srv.shutdown()
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
