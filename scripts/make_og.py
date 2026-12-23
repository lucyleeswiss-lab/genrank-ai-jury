#!/usr/bin/env python3
"""OG 이미지(1200×630) 생성 — 「📅 접수 마감 전에」 v8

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
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;700;800;900&family=Noto+Serif+KR:wght@700;900&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{width:1200px;height:630px;background:#F6F1E4;color:#14202E;font-family:"Noto Sans KR",sans-serif;position:relative;overflow:hidden}
body:before{content:"";position:absolute;inset:0;background:repeating-linear-gradient(0deg,transparent 0 46px,rgba(20,32,46,.05) 46px 47px)}
.top{position:absolute;left:0;right:0;top:0;height:66px;background:#14202E;border-bottom:4px solid #C4452B;display:flex;align-items:center;justify-content:space-between;padding:0 54px;color:#F3EDDD}
.top .b{display:flex;align-items:center;gap:12px}
.seal{background:#C4452B;color:#fff;font-family:"JetBrains Mono",monospace;font-weight:700;font-size:13px;letter-spacing:.08em;padding:7px 10px;border-radius:3px;transform:rotate(-2deg)}
.top .b strong{font-family:"Noto Serif KR",serif;font-weight:900;font-size:23px}
.top .m{font-size:14px;color:#C8C2B2}
.top .m b{font-family:"JetBrains Mono",monospace;color:#fff}
.wrap{position:absolute;left:54px;right:54px;top:92px}
.kick{font-size:15px;font-weight:800;color:#7E2616;letter-spacing:.02em}
h1{font-family:"Noto Serif KR",serif;font-weight:900;font-size:72px;line-height:1.06;letter-spacing:-.02em;margin-top:8px}
h1 em{font-style:normal;box-shadow:inset 0 -.32em 0 rgba(196,69,43,.22)}
.sub{font-size:22px;font-weight:700;color:#39485A;margin-top:12px;line-height:1.45}
.sub b{color:#14202E;box-shadow:inset 0 -.3em 0 rgba(196,69,43,.18)}
.rows{display:flex;gap:14px;margin-top:24px}
.card{flex:1;background:#FFFCF4;border:2px solid #D6CCB6;border-radius:12px;padding:14px 16px;border-left:6px solid #C4452B}
.card .k{font-family:"JetBrains Mono",monospace;font-size:12px;font-weight:700;color:#7E2616}
.card .t{font-size:16px;font-weight:800;margin:3px 0}
.card .v{font-family:"JetBrains Mono",monospace;font-size:22px;font-weight:700}
.card .s{font-size:12.5px;color:#6A7280;line-height:1.45}
.badge{display:inline-block;font-size:12px;font-weight:800;padding:2px 9px;border-radius:99px;border:1.5px solid;margin-left:6px;vertical-align:3px}
.ok{color:#1B6E4B;background:#E3F0E7;border-color:#1B6E4B}
.warn{color:#8F5600;background:#FAEDD3;border-color:#8F5600}
.next{color:#4E5665;background:#E8E7E2;border-color:#4E5665}
.foot{position:absolute;left:54px;right:54px;bottom:26px;display:flex;justify-content:space-between;align-items:center;font-size:14.5px;font-weight:700;color:#5B6572;border-top:2px solid #D6CCB6;padding-top:12px}
.foot b{color:#14202E}
</style></head><body>
<div class="top"><div class="b"><span class="seal">D-DAY</span><strong>접수 마감 전에</strong></div><div class="m">기준일 <b>2026-12-23</b> · 측정 주 <b>2026-12-20</b> · 출처 GenRank.com</div></div>
<div class="wrap">
  <div class="kick">GenRank 개발 트랙 출품작 0151 · 2027 공식 시험일 × GenRank AI 추천 × 내 하루 공부시간</div>
  <h1>AI 추천 1위, <em>접수 마감 전에</em></h1>
  <div class="sub">2027년 자격증·어학을 준비하는 직장인·취준생이 <b>학원·인강 결제 전날 밤</b>, 내 하루 공부시간과 다음 시험 접수일 기준 실제로 붙을 수 있는 조합을 확인하는 도구</div>
  <div class="rows">
    <div class="card"><div class="k">TOEIC 제587회 · D-24</div><div class="t">24일 × 2h = 48h / 권장 80h</div><div class="v">60%<span class="badge next">다음 회차</span></div><div class="s">접수 마감 D-12 · AI 1순위 앱 산타(3/6)</div></div>
    <div class="card"><div class="k">정보처리기사 2027년 1회 · D-51</div><div class="t">51일 × 2h = 102h / 권장 90h</div><div class="v">113%<span class="badge warn">주의</span></div><div class="s">접수 1/18~1/21 · GenRank 1위 에듀윌</div></div>
    <div class="card"><div class="k">한국사능력검정 제82회 · D-52</div><div class="t">52일 × 2h = 104h / 권장 60h</div><div class="v">173%<span class="badge ok">추천</span></div><div class="s">접수 1/12~1/19 · 접수 마감 D-27</div></div>
  </div>
</div>
<div class="foot"><span>2027 시험 9종 · 원서접수 45회차 · GenRank 교육 카테고리 4곳 · AI 6곳 응답 24개</span><span><b>lucyleeswiss-lab.github.io/genrank-ai-jury</b></span></div>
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
