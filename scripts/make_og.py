#!/usr/bin/env python3
"""OG 이미지(1200×630) 생성 — 「AI 취향 블라인드 월드컵」 v7

실행:
    python3 scripts/make_og.py
결과:
    assets/og-image.png
"""
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "og-image.png"

HTML = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;700;800;900&family=Noto+Serif+KR:wght@700;900&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{width:1200px;height:630px;background:#f4ecda;color:#14213d;font-family:"Noto Sans KR",sans-serif;position:relative;overflow:hidden}
body:before{content:"";position:absolute;inset:0;background:repeating-linear-gradient(0deg,transparent 0 40px,rgba(20,33,61,.05) 40px 41px)}
.frame{position:absolute;inset:20px;border:6px solid #14213d}
.frame:after{content:"";position:absolute;inset:10px;border:2px solid #b98f2e}
.wrap{position:absolute;inset:48px 56px;display:flex;flex-direction:column}
.top{display:flex;align-items:center;gap:16px}
.seal{width:74px;height:74px;background:#e2c26d;display:flex;align-items:center;justify-content:center;font-family:"Noto Serif KR",serif;font-weight:900;font-size:22px}
.kick{font-size:20px;font-weight:800;letter-spacing:.08em;color:#b98f2e}
h1{font-family:"Noto Serif KR",serif;font-weight:900;font-size:66px;line-height:1.08;letter-spacing:-.02em;margin-top:18px}
h1 em{font-style:normal;box-shadow:inset 0 -.34em 0 #f3e2ad}
.sub{font-size:25px;font-weight:700;color:#2d3a5c;margin-top:12px}
.duel{display:flex;align-items:center;gap:14px;margin-top:22px}
.card{flex:1;background:#fdf9ef;border:2px solid #2d3a5c;border-radius:6px;padding:14px 52px 14px 18px;font-size:18px;line-height:1.5;color:#2d3a5c;box-shadow:5px 5px 0 rgba(20,33,61,.12);position:relative}
.card b{position:absolute;right:14px;top:8px;font-family:"Noto Serif KR",serif;font-size:34px;color:#e2c26d;line-height:1}
.vs{width:52px;height:52px;border-radius:50%;background:#14213d;color:#e2c26d;display:flex;align-items:center;justify-content:center;font-family:"Noto Serif KR",serif;font-weight:900;font-size:19px;border:2px solid #e2c26d;flex:none}
.foot{position:absolute;left:56px;right:56px;bottom:46px;display:flex;justify-content:space-between;align-items:center;font-size:19px;font-weight:700;color:#5a6684;border-top:2px solid #b98f2e;padding-top:14px}
.foot b{color:#14213d}
</style></head><body>
<div class="frame"></div>
<div class="wrap">
  <div class="top"><div class="seal">월드컵</div><div class="kick">AI 취향 월드컵 · 6라운드 1:1 · 측정 주 2026-12-20</div></div>
  <h1>이름을 가린 두 AI,<br><em>당신의 취향은 어느 쪽?</em></h1>
  <div class="sub">6라운드 1:1 블라인드 선택 → 내 소비 취향과 닮은 AI는? · 도전장으로 친구와 겨루기</div>
  <div class="duel">
    <div class="card"><b>A</b>“가장 믿을 만한 고양이 사료 브랜드는?” — 로얄캐닌·힐스·퓨리나 프로플랜이 가장 자주 꼽힙니다…</div>
    <div class="vs">VS</div>
    <div class="card"><b>B</b>“가장 믿을 만한 고양이 사료 브랜드는?” — 고양이 사료는 연령·건강 상태·입맛에 따라 기준이 달라지기 때문에…</div>
  </div>
  <div class="foot"><span>질문 60개 · AI 6곳 · 실제 답변 360개 — <b>출처: GenRank.com</b></span><span><b>GenRank 개발 트랙 출품작 0151</b></span></div>
</div>
</body></html>"""


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
        page.set_content(HTML, wait_until="networkidle")
        page.evaluate("() => document.fonts.ready.then(() => true)")
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT), clip={"x": 0, "y": 0, "width": 1200, "height": 630})
        browser.close()
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
