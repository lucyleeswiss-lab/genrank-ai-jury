# ⚖️ AI 배심원 판결기 (AI Jury Verdict)

> **사도 될까? 뭐 고를까?** — 네이버 AI 2명과 글로벌 AI 4명, 6명의 AI 배심원에게 붙여 보는 법정 평결기.
> GenRank.com 주간 인덱스(API v2) 실데이터 기반 · **GenRank 개발 트랙 출품작**

![만장일치 판결 예시](shots/02_desktop_vs_unanimous.png)

---

## 1. 작품 소개

AI가 "무엇이 좋은지" 답할 때, **어느 AI에게 묻느냐에 따라 답이 갈립니다.**
「AI 배심원 판결기」는 GenRank.com이 매주 측정해 공개하는 **한국어 AI 답변 인덱스**(6개 AI × 60개 카테고리 × 900개 브랜드)를 법정 브리프처럼 보여 주고, 두 브랜드를 맞대결시켜 **6인 배심원의 표와 판결문**을 내려 주는 웹 앱입니다.

| | |
|---|---|
| 🎯 핵심 질문 | "넷플릭스 vs TVING, AI 6명은 어디에 표를 줄까?" / "나에게 맞는 신용카드는?" |
| 🧑‍⚖️ 배심원 6명 | **네이버 AI 2명** (네이버 브리핑 23%, 네이버 AI탭 8%) + **글로벌 AI 4명** (GPT-6 Luna 25%, Claude 19%, Gemini 16%, 구글 AI 요약 9%) |
| 🗓 데이터 | GenRank 주간 인덱스 **2026-12-20** (이전 주 2026-12-13) · 방법론 7.2 · 60개 카테고리 · 867개 브랜드 · 900개 순위 행 |
| 🖼 공유 | 한 번 누르면 **AI 배심원 판결서 PNG(1080×1350)** 생성 + 링크 복사 + URL 쿼리 동기화 |

### 주요 기능

1. **초기 화면에서 바로 체험**
   - 인기 결정 주제 프리셋 10개(외식 프랜차이즈 · 영상 스트리밍 · 신용카드 · 쇼핑·오픈마켓 · 은행 · 스터디카페 · 카페·베이커리 · 고양이 사료·간식 · 커피 · 호텔·숙박) + 전체 60개 카테고리 검색·선택
   - **⚔️ A vs B 맞대결**: 6명의 배심원이 각자 어느 쪽을 더 많이 언급했는지(언급률 = mentions/trials) 배심원석 UI로 보여 주고 판결문을 냅니다.
     - `만장일치 승 🏆` (6:0) · `국산 AI vs 글로벌 AI 정면 충돌 ⚡` (네이버 진영과 글로벌 진영이 정반대로 갈림) · `박빙 접전 ⚖️` (3:3 또는 4:2) · `다수결 승 ⚖️` (5:1 이상)
     - `🎲 랜덤 대결`, `🔄 A ↔ B 바꾸기` 지원
   - **🏛️ 카테고리 전체 평결**: 1~15위 브랜드의 **만장일치 지수(Consensus)** 와 **분열 지수(Split Index)** 를 계산하고 브랜드별 배지(`만장일치` · `국산파 픽` · `글로벌파 픽` · `접전`)를 표시합니다. 6칸 히트매트릭스로 배심원별 언급률을 한눈에 보고, 각 행의 `⚔️ 1위와 대결` 버튼으로 바로 맞대결로 넘어갑니다.
2. **내 취향 배심원 가중치 슬라이더**
   - `네이버 AI 비중 0~100%`를 움직이거나 프리셋(`글로벌 기준파` 10% · `균형 평결` 50% · `한국 로컬 실사용파` 90%)을 누르면 가중 지지율·가중 순위·판결문이 실시간으로 재계산됩니다.
   - 표심과 가중 평결이 엇갈리면 "가중치로 평결이 뒤집혔습니다" 안내를 띄웁니다.
3. **판결서 카드 PNG 저장 & 링크 공유**
   - Canvas API로 클라이언트에서 즉시 `AI 배심원 판결서` PNG(1080×1350)를 그려 다운로드합니다. 카드 하단에 **`출처: GenRank.com`** 과 `genrank.com/ko-kr/c/{key}` 주소가 항상 들어갑니다.
   - `?cat=<key>&mode=vs&a=<slug>&b=<slug>&w=<0~100>` 형태로 URL을 동기화하고, `🔗 링크 복사` 버튼을 제공합니다.
4. **🏆 AI 분열 명예의 전당 탭**
   - 60개 카테고리 중 **가장 만장일치인 Top 5** 와 **가장 의견이 갈리는 Top 5** 를 나란히 비교하고, 카드를 누르면 그 카테고리의 판결로 바로 이동합니다. 전체 60개 카테고리 표도 제공합니다.
5. **🎙️ 배심원 발언록**
   - 인기 주제 10곳은 실제 질문과 6개 AI의 원문 응답 발췌(최대 180자), 응답별 인용 출처 도메인, **인용 출처 도메인 Top 3** 를 보여 줍니다.
6. **디자인 · 접근성**
   - 크림·네이비·골드 고대비 에디토리얼/법정 브리프 톤, 모바일 390px와 데스크톱 모두 대응(가로 넘침 없음), 키보드 포커스·aria 레이블·`prefers-reduced-motion` 대응.

### 스크린샷 (`shots/`)

| 파일 | 내용 |
|---|---|
| `01_desktop_all.png` | 데스크톱 — 카테고리 전체 평결(외식 프랜차이즈) + 배심원 발언록 |
| `02_desktop_vs_unanimous.png` | A vs B 만장일치 승 (맘스터치 6:0 샐러디) |
| `03_desktop_vs_clash.png` | 국산 AI vs 글로벌 AI 정면 충돌 ⚡ (파라다이스시티 vs 포레스트 리솜) |
| `04_desktop_vs_weight90.png` | 슬라이더 90% — 가중치로 평결이 뒤집힌 안내 |
| `05_desktop_vs_close.png` | 박빙 접전 ⚖️ 3:3 (넷플릭스 vs TVING) |
| `06_desktop_hall.png` | 명예의 전당 탭 (만장일치 Top 5 · 분열 Top 5 · 60개 전체 표) |
| `07_desktop_witness.png` | 배심원 발언록 클로즈업 |
| `08_card_vs.png` / `08_card_vs_clash.png` / `08_card_all.png` | Canvas로 생성한 판결서 PNG 원본(1080×1350) |
| `09_desktop_png_modal.png` | PNG 미리보기 모달 |
| `10_mobile_all.png` / `11_mobile_vs.png` / `12_mobile_hall.png` | 모바일 390px 전체 평결 · A vs B · 명예의 전당 |
| `test_report.json` | UI 검증 46개 항목 결과(46/46 통과, 콘솔 에러 0) — 저장소에는 포함하지 않음(실행 시 생성) |

---

## 2. 실행 방법

빌드 도구가 없는 순수 정적 웹 앱입니다. 저장소 루트(`genrank-ai-jury/`)에서:

```bash
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000/ 열기
```

- 파일 구성: `index.html` · `assets/styles.css` · `assets/app.js` · `data/jury_data.json`
- 인터넷이 없어도 동작합니다(폰트는 로컬 Noto Serif/Sans CJK KR 폴백). Google Fonts는 선택적 향상용입니다.

### 시연 영상

`GenRank_AI_Jury_Demo.mp4` — 1분 51초 · 1920×1080 · 30fps · H.264/AAC. 실제 배포 앱(GitHub Pages) 화면으로 ① 사건 주제 선택 → ② A vs B 맞대결·6인 배심원석 → ③ 호텔·숙박 정면 충돌·가중치 슬라이더 역전 → ④ 명예의 전당·배심원 발언록·판결서 PNG 저장 흐름을 한국어 내레이션(문장과 동일한 자막)으로 시연합니다. 영상에는 `출처: GenRank.com` 이 항상 표시됩니다. (영상 파일은 저장소에 커밋하지 않았습니다.)

### UI 자동 검증 (선택)

```bash
python3 scripts/test_ui.py        # Playwright(Chromium) 필요
```

로컬 `http.server`를 띄워 헤드리스 Chromium으로 실제 렌더링·상호작용(A vs B, 슬라이더, 명예의 전당, 검색, PNG 다운로드, 링크 복사, 모바일 390px)을 검사하고 `shots/`에 스크린샷과 `test_report.json`을 남깁니다(`test_report.json`은 `.gitignore` 대상으로 저장소에는 커밋하지 않습니다).

---

## 3. 데이터 갱신 방법

### 3-1. API 키

`GENRANK_API_KEY` 환경변수로만 읽습니다. **키 값은 코드·JSON·문서 어디에도 저장하지 않습니다.**

```bash
export GENRANK_API_KEY=...            # 셸 환경변수로 직접 넣거나
# Pickle 볼트 named secret(GENRANK_API_KEY)을 쓰는 환경에서는 이름으로 참조됩니다

python3 scripts/fetch_genrank.py discover
python3 scripts/fetch_genrank.py fetch-cats --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-cats --start 30 --count 30
python3 scripts/fetch_genrank.py fetch-witness
python3 scripts/fetch_genrank.py build
```

### 3-2. 수집 동작

- **요청 간격 2.3초**(분당 약 26건) — 대회 개발 트랙 한도(분당 30건 · 하루 1,000건 · 월 10,000건) 안에서 429 없이 수집합니다.
- `429`/`503` 응답은 `Retry-After`(또는 본문 `retry_after_seconds`)만큼 기다렸다가 최대 4회 재시도합니다.
- 성공한 원본 응답은 로컬 `data/_cache/`에 캐시되어 재실행 시 해당 요청을 다시 보내지 않습니다(캐시 삭제 후 재실행하면 새 주간 데이터로 갱신).
- `data/_cache/`는 `.gitignore` 대상이라 이 저장소에는 포함되지 않습니다. 저장소에는 완성된 `data/jury_data.json`만 들어 있으므로, 데이터를 다시 쌓거나 갱신하려면 위 API 키를 직접 넣고 수집 명령을 실행해야 합니다.
- 이번 수집: 라이브 호출 **150건** (discover 3 + 카테고리 60×2=120 + 질문 10 + 질문 결과 10 + 대표 질문 교체분 7), 429·재시도 0건.
- 화면에는 `GET /categories/{key}/matrix?limit=15`, `GET /categories/{key}/rankings?limit=15`, 상위 10개 카테고리의 `GET /categories/{key}/questions?limit=3` 와 `GET /questions/{slug}/results`를 사용합니다.

### 3-3. `data/jury_data.json` 구조

```
generated_at, source, attribution, week_start, previous_week, methodology_version,
surfaces[6]       : model_id, name, short, provider, weight, collection, web_search, group(naver|global)
latest_run            : 최신 주간 실행 상태(completed, 2938/2938 질문)
categories[60]        : key, short, group, name, name_en, level, parent_key, brands, questions_count
  ├ rankings[15]      : id, slug, name, rank, previous_rank, score          (GenRank 공식 주간 순위)
  ├ matrix{surfaces, rows[15], window, total}
  │     rows[i].cells : model_id → { trials, mentions }                     (배심원 6명의 4주 언급/시도)
  ├ questions[3]      : 상위 10개 카테고리의 질문 목록
  └ witness           : 대표 질문 + 6개 AI 원문 응답 발췌(≤180자) + 응답별 인용 출처 + 인용 도메인 Top 3
```

### 3-4. 지표 정의 (앱과 판결서에 그대로 표기)

| 지표 | 정의 |
|---|---|
| 언급률 `r(s)` | 배심원(표면) `s`의 `mentions / trials` (그 AI가 4주간 이 카테고리 질문에 답하며 브랜드를 언급한 비율) |
| 진영 지지율 `nRate`, `gRate` | 네이버 진영: `Σ w_s·r(s) / Σ w_s` (s∈네이버 AI 2명) · 글로벌 진영: 같은 방식(글로벌 AI 4명). `w_s`는 GenRank `/models` 공개 가중치 |
| 가중 지지율 `wRate` | `λ·nRate + (1−λ)·gRate`, `λ` = 슬라이더의 네이버 AI 비중(0~1) |
| **만장일치 지수** | 6명의 AI가 각자 뽑은 Top 5가 전체(균형 `(nRate+gRate)/2`) Top 5와 겹치는 비율의 평균 (0~100%) |
| **분열 지수** | 균형 Top 5 브랜드에서 `|nRate − gRate|`의 평균 (%p) — 네이버 AI vs 글로벌 AI 지지율 격차 |
| 브랜드 배지 | 진영별 점유율 격차 `nRate/ΣnRate − gRate/ΣgRate`(×100): 1.5%p 미만 `만장일치`, +4%p 이상 `국산파 픽`, −4%p 이하 `글로벌파 픽`, 그 사이 `접전` |
| A vs B 판결 | 배심원 6명이 각자 더 높은 언급률을 가진 쪽에 1표 → 6:0 `만장일치`, 진영이 정확히 갈리면 `정면 충돌`, 3:3·4:2 `박빙 접전`, 5:1 이상 `다수결` |
| 공식 1위 | GenRank 주간 순위 1위(`rankings[0]`, 원점수 기반) — 앱의 가중 순위와 구분해 표기 |

> ⚠️ 이 앱의 지지율·가중 순위·판결문은 GenRank.com이 공개한 **언급 횟수(mentions/trials)** 를 바탕으로 이 앱이 재계산한 분석이며, **GenRank.com의 공식 순위가 아닙니다**(GenRank 이용약관 제3조: 변경·재가중한 데이터를 GenRank.com의 결과인 것처럼 제시하지 않음). 화면 상·하단·판결 카드에 `출처: GenRank.com` 을 표기하고 각 카테고리를 `https://www.genrank.com/ko-kr/c/{key}` 로 연결합니다.

---

## 4. AI 도구 사용 내역 (공모전 규정 준수)

이 작품은 아래 AI 도구의 도움을 받아 제작되었으며, 사용 범위를 투명하게 밝힙니다.

- **코딩·설계·문서 작성 보조: Anthropic Claude를 기반으로 한 Pickle AI 비서(에이전트)** — 데이터 수집 스크립트(`scripts/fetch_genrank.py`), 프론트엔드(`index.html`, `assets/app.js`, `assets/styles.css`), UI 테스트 스크립트(`scripts/test_ui.py`), 이 README 초안 작성 및 수정. 사람 개발자가 요구사항(컨셉·기능·디자인 톤·금지 사항)을 정하고 결과를 검토·승인했습니다.
- **데이터 자체의 출처: GenRank.com API v2** — 앱에 표시되는 AI 답변과 언급 수치는 GenRank.com이 6개 AI 표면(GPT-6 Luna, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, Google AI Overviews, Naver AI Briefing, Naver AI Tab)에서 측정·공개한 것입니다. 발언록의 원문 발췌도 GenRank.com 응답 그대로(180자로 자름)입니다.
- **AI 생성 이미지·음성·영상: 앱 자체에는 사용하지 않음.** 판결서 PNG는 전부 Canvas 2D 코드로 그린 도형과 텍스트이며, 스크린샷은 실제 앱 화면입니다. 시연 영상의 한국어 내레이션만 TTS(음성 합성, `ko-kr-assistant-3`)로 생성했고, 화면은 실제 배포 앱의 브라우저 화면에 자막·커서·`출처: GenRank.com` 표기를 합성한 것입니다.
- **외부 라이브러리: 없음.** 런타임 의존성 0(순수 HTML/CSS/JS). 테스트 도구로만 Python · Playwright(Chromium)를 사용했습니다.
- **API 키·비밀 정보**: 저장소에 포함되지 않으며, 환경변수로만 읽습니다.

---

## 5. 라이선스

- **코드 및 문서: MIT License** — [LICENSE](LICENSE) 참조.
- **데이터: © GenRank.com, GenRank.com 서비스 이용약관 제3조(Data License)에 따른 출처 표기 사용** — `Source: GenRank.com`. 데이터의 재판매·전체 인덱스 재제공은 허용 범위가 아니므로 이 저장소는 데이터베이스 서비스가 아닌 출품작 데모 목적의 스냅샷(`data/jury_data.json`)만 포함합니다.
- 브랜드 이름·상표는 각 소유자의 것이며, 이 앱은 어떤 브랜드의 추천·후원도 의미하지 않습니다.

---

## 6. 프로젝트 구조

```
genrank-ai-jury/
├── index.html                 # 단일 페이지 앱 (탭: 평결 법정 / 명예의 전당)
├── assets/
│   ├── styles.css             # 크림·네이비·골드 에디토리얼 테마, 반응형(390px~)
│   └── app.js                 # 상태·지표 계산·렌더링·Canvas 판결서 PNG·URL 동기화
├── data/
│   ├── jury_data.json         # 60개 카테고리 × 15개 브랜드 (2026-12-20 주간)
│   └── _cache/                # (로컬 전용, .gitignore) 수집한 GenRank API 원본 응답 캐시 — 저장소에는 미포함
├── scripts/
│   ├── fetch_genrank.py       # GenRank API v2 수집 → jury_data.json 빌드
│   └── test_ui.py             # 로컬 서버 + 헤드리스 Chromium UI 검증
├── shots/                     # 테스트 스크린샷 · 판결서 PNG (test_report.json은 실행 시 생성)
├── README.md
└── LICENSE
```

### 테스트 요약 (2026-12-21)

- `python3 scripts/test_ui.py` → **46/46 통과**, 콘솔 에러 0 · JS 예외 0 · 로컬 요청 실패 0
- 확인 항목: 초기 렌더/프리셋 10개/카테고리 60개/브랜드 15행, 출처 표기·링크, A vs B 만장일치·정면 충돌·박빙 접전 판결, 슬라이더 90%/프리셋 가중치 실시간 재계산과 평결 뒤집힘 안내, 랜덤 대결·A↔B 교환, 링크 복사(클립보드 일치), PNG 다운로드 파일명·1080×1350 크기·미리보기 모달, 1위와 대결 전환, 카테고리 검색, 발언록/발언록 없는 카테고리 안내, 명예의 전당 Top5·Top5·60행 및 카드 이동, URL 딥링크 복원, 모바일 390px 가로 넘침 없음.
