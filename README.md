# AI 취향 블라인드 월드컵

**이름을 가린 두 AI의 실제 답변, 당신의 취향은 어느 쪽?** — 6라운드 1:1 선택으로 내 소비 취향과 닮은 AI와 취향 별명을 찾는 게임입니다.
GenRank.com 주간 인덱스(API v2, 측정 주 **2026-12-20**)의 실제 질문 **60개** · AI **6곳** · 응답 **360개**로 겨룹니다.

![첫 화면](shots/01_desktop_home.png)

- 라이브: <https://lucyleeswiss-lab.github.io/genrank-ai-jury/>
- GenRank 개발 트랙 출품작 **0151** · 측정 주 2026-12-20 · 방법론 7.2 · **출처: GenRank.com**
- 외부 라이브러리 없음(HTML + CSS + 바닐라 JS), 정적 호스팅(GitHub Pages)

---

## 1. 무엇을 하나요

| | |
|---|---|
| **한 줄** | 라운드마다 실제 GenRank 질문 1개와 이름을 가린 두 AI(A·B)의 실제 응답 발췌를 보여 주고, 더 취향에 가까운 쪽을 탭합니다. 고르면 정체·추천 브랜드·인용 출처가 바로 공개됩니다. |
| **6라운드 결과** | “당신의 소비 취향과 닮은 AI는 ○○” · 취향 별명 · AI별 선택 수 막대 · 라운드별 선택 요약 |
| **파생 지표** | ① 내가 고른 답변의 1순위 추천 브랜드가 그 카테고리 GenRank 공식 1위와 같은 비율(공식 1위 추종형 / 숨은 보석 발굴형) ② 고른 답변의 평균 제시 브랜드 수 ③ 평균 인용 출처 수 |
| **공유** | 캔버스 PNG 공유 카드(1080×1350) 미리보기·다운로드 · **도전장 링크** 복사 · X 공유 |
| **도전장** | 링크를 연 친구가 **같은 6경기·같은 A/B 배치**로 겨루고 “나 ○○파 vs 상대 △△파, 6경기 중 n경기 같은 선택”을 봅니다 |
| **다시 찾아올 이유** | `localStorage`에 오늘의 6경기 완료·히스토리 저장 → 홈에서 “오늘의 6경기 완료 · 결과 보기”, “지난 결과” 카드 |

### 게임 규칙 (구현 그대로)

- **라운드 구성**: 결투 질문 풀 60개(카테고리 60곳에서 대표 질문 1개씩) 중 고른 질문마다, 응답이 모두 있는 AI 6곳 중 **서로 다른 2곳**을 골라 A/B로 배치합니다. A/B 위치는 난수(시드)로 정해지고, **연속 라운드에서 같은 대결 쌍은 나오지 않도록** 배치합니다(가능하면 직전 라운드와 모델이 겹치지 않는 쌍을 먼저 고릅니다).
- **오늘의 6경기**: `Asia/Seoul` 날짜 + 주제 팩으로 고정한 시드 → 같은 날 재방문·다른 사람이 같은 버튼을 눌러도 같은 질문 6개·같은 A/B 배치(날짜 시드 고정).
- **자유 6경기**: 무작위 시드로 6경기.
- **주제 팩 칩 7종**: 아래 표의 그룹 중 실제 결투 질문이 있는 주제(질문 수 7~12개)에서 6경기를 뽑습니다. 칩을 누르면 시작 버튼 라벨이 바뀝니다(다시 누르면 해제).

| 주제 팩 | 포함 카테고리 그룹 | 질문 수 |
|---|---|---|
| 미디어·게임 | 미디어·콘텐츠, 게임 | 7 |
| 금융·통신 | 금융, 통신 | 8 |
| 여행·공간 | 여행·숙박, 공간 | 8 |
| 앱·AI·전자 | 앱·AI, 전자기기, 자동차 | 8 |
| 키즈·교육 | 키즈·장난감, 교육·학습 | 8 |
| 뷰티·건강 | 뷰티·패션, 건강, 피트니스 | 9 |
| 외식·반려동물·생활 | 외식·카페, 식품·음료, 반려동물, 홈·리빙, 쇼핑·플랫폼, 생활 서비스 | 12 |

- **한 질문 대결**: `index.html#q={질문 slug}` (예: `#q=cat-food-brands-trusted-ko`) — 그 질문 하나로 바로 1라운드 대결. 질문별 정적 페이지 `g/{slug}/`의 “이 질문으로 블라인드 대결 해 보기” 링크가 이 주소로 연결됩니다.
- **도전장 링크 형식**: `#c=1&q={slug1,…,slug6}&p={6자}&s={6비트}`
  - `q` 질문 slug 목록(라운드 순서), `p` 라운드별 A/B 배치(36진수 1자 = 왼쪽 AI 번호 × 6 + 오른쪽 AI 번호), `s` 보낸 사람이 고른 쪽(0=A, 1=B).
  - 방문자는 같은 질문·같은 배치로 겨루고, `s`와 내 선택을 라운드마다 비교해 **n경기 같은 선택**을 계산합니다. 잘못된·잘린 링크는 오류 배너를 띄웁니다.
- **결과의 동률**: 가장 많이 선택된 AI가 2곳 이상이면 **공동 1위로 모두 표기**합니다(“공동 1위 — ○○ 3표 · △△ 3표”).
- **취향 별명**: 고른 답변의 평균 인용 출처 수(≥3 ‘근거를 따지는’, ≥1.5 ‘두루 살피는’, 그 외 ‘끌리면 고르는’) + 공식 1위 일치율(≥50% ‘공식 1위 추종형’, <50% ‘숨은 보석 발굴형’)을 합친 문구입니다. 선택 성향 배지(한 우물 파는 충성파 / 취향이 또렷한 편 / 오픈 마인드 탐험가)는 최다 선택 수 기준.
- **공식 1위 일치 판정**: 고른 답변의 1순위 추천 브랜드(`entities` rank 최소)와 그 카테고리 GenRank 공식 1위(`rankings` 1위)를 정규화 비교합니다 — 소문자화, 괄호·괄호 속 표기 제거, `주식회사`·`브랜드`·`brand` 제거, 공백·문장부호 제거 후 같거나(길이 3 이상) 한쪽이 다른 쪽을 포함. 브랜드명 표기 차이(한·영)로 일치하지 않는 경우가 있어 이 수치는 앱이 계산한 **재미용 지표**이며 GenRank.com의 공식 판정이 아닙니다.
- **평균 제시 브랜드 수** = 고른 답변의 서로 다른 추천 브랜드(`entities`) 수 평균, **평균 인용 출처 수** = 고른 답변의 인용 출처(`citations`) 수 평균.

---

## 2. 실행 방법

### 1) 로컬에서 열기 (설치·빌드 불필요)

```bash
cd genrank-ai-jury
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000/  (index.html)
```

`index.html` 은 `data/jury_data.json` 을 `fetch` 합니다. `file://` 로 직접 열면 브라우저가 fetch 를 막으므로 위처럼 정적 서버로 여세요. (로컬 서버를 쓰면 클립보드 복사도 바로 동작합니다.)

### 2) 데이터 다시 수집 (GenRank API v2 · 키는 환경변수로만)

```bash
export GENRANK_API_KEY=...        # 코드·저장소 파일에는 절대 쓰지 않습니다 (볼트의 named secret 사용 권장)

# (처음부터 전체 재수집할 때)
python3 scripts/fetch_genrank.py discover
python3 scripts/fetch_genrank.py fetch-cats --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-cats --start 30 --count 30
python3 scripts/fetch_genrank.py fetch-witness                 # 상위 10개 주제 원문 응답 180자 발췌 (q/ 감사 페이지용)
python3 scripts/fetch_genrank.py fetch-duels --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-duels --start 30 --count 30   # 60개 카테고리 대표 질문 1개씩 → 결투 풀(230자 발췌)
python3 scripts/fetch_genrank.py build                         # jury_data.json 전체 재구성 (duels[] 포함)

# 이미 jury_data.json 이 있고 duels[] 만 새로 받을 때
python3 scripts/fetch_genrank.py fetch-duels --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-duels --start 30 --count 30
python3 scripts/fetch_genrank.py build-duels
```

- 요청 간 2.3초 간격(분당 약 26건, 대회 한도 30건/분 이내), 429/503은 `Retry-After` 만큼 기다렸다가 재시도합니다.
- 원본 응답은 `data/_cache/` 에 캐시되어 재실행 시 네트워크 호출을 아낍니다(`.gitignore` 에 포함, 저장소에 올리지 않음).
- 대표 질문 선정: 상위 10개 카테고리는 고정 픽(`WITNESS_PICK`), 나머지는 질문 점수(active 가산, `general`·`brands`·`-ko` 가산, “순위·브랜드·가장·추천” 키워드 가산). 결과가 성공하지 않으면 다음 후보 질문으로 넘어가고, 응답이 2개 미만이면 결투 풀에서 제외합니다.

### 3) 정적 페이지 · OG 이미지 다시 만들기

```bash
python3 scripts/build_static_pages.py   # g/ m/ c/ q/ d/ · sitemap.xml · robots.txt · index.html 정적 색인 갱신
python3 scripts/make_og.py              # assets/og-image.png (1200×630) — Playwright 필요
```

### 4) UI 검증 (로컬 서버 5개 + 헤드리스 Chromium 자동 실행)

```bash
python3 scripts/test_ui.py
# → shots/*.png 저장 + shots/test_report.json · 모든 검사 PASS 시 exit 0
```

---

## 3. 사용한 GenRank API v2 경로

| 경로 | 메서드 | 이 앱에서 쓰는 곳 | 수집 명령 |
|---|---|---|---|
| `/api/v2/categories?limit=1000` | GET | 카테고리 60곳 메타(이름·그룹·질문 수) | `fetch_genrank.py discover` / `build` |
| `/api/v2/models` | GET | AI 6곳 모델 정보(표시 이름·제공사·수집 방식·가중치) | `discover` / `build` |
| `/api/v2/runs?weeks=6` | GET | 주간 실행 상태(측정 주·완료 여부) | `discover` / `build` |
| `/api/v2/categories/{key}/rankings?limit=15` | GET | 카테고리 공식 순위 Top 15 — 공식 1위 일치 판정·주간 급변·c/ 페이지 | `fetch-cats` |
| `/api/v2/categories/{key}/matrix?limit=15` | GET | AI별 언급 횟수 — 주간 급변 신호(단일 AI 쏠림) | `fetch-cats` |
| `/api/v2/categories/{key}/questions?limit=50` | GET | 카테고리 질문 목록 — 결투 대표 질문 선정 | `fetch-duels` |
| `/api/v2/questions/{slug}/results` | GET | 질문 1개의 6개 AI 원문 응답(`response_text`)·추천 브랜드(`entities`)·인용 출처(`citations`) | `fetch-witness` · `fetch-duels` |

- 모든 요청에 `Authorization: Bearer $GENRANK_API_KEY`(환경변수에서만 읽음) · `language=ko`.
- 응답 캐시: `data/_cache/{경로}__{쿼리}.json` (gitignore). `fetch-duels` 는 `data/_cache/_duels_index.json` 에 카테고리별 선정 질문을 기록합니다.

---

## 4. 데이터

`data/jury_data.json` (GenRank.com API v2 주간 스냅샷, 측정 주 **2026-12-20**, 방법론 **7.2**, 전주 2026-12-13)

| 키 | 내용 |
|---|---|
| `week_start` · `previous_week` · `methodology_version` | 측정 주·전주·방법론 |
| `surfaces[6]` | AI 6곳: `openai/gpt-6-luna`(GPT-6 Luna·OpenAI), `anthropic/claude-haiku-5.5`(Claude Haiku 5.5·Anthropic), `google/gemini-3.5-flash-lite`(Gemini 3.5 Flash-Lite·Google), `serpapi/google-ai-overview`(구글 AI 요약·Google), `serpapi/naver-ai-overview`(네이버 브리핑·Naver), `serpapi/naver-ai-mode`(네이버 AI탭·Naver) |
| `categories[60]` | 카테고리 60곳: 공식 순위 15행, AI별 언급 matrix, 질문 3개, (원문 응답 주제 10곳은 `witness`) |
| `duels[60]` | **v7 결투 풀** — 카테고리마다 대표 질문 1개: `slug` · `text` · `category_key/short/group` · `official_top`(공식 1위 이름) · `week_start` · `methodology_version` · `responses[6]` |

`duels[].responses[]` 각 항목:

| 필드 | 내용 |
|---|---|
| `model_id` | AI 6곳 중 하나 |
| `status` · `excerpt` | 응답 상태, **원문 발췌 최대 230자** |
| `entities[]` · `entities_total` | 응답이 추천한 브랜드와 순위(`rank`) — 게임의 “추천 브랜드 Top 3” |
| `citations[]` · `citations_total` · `citation_domains[]` | 인용 출처(도메인·URL·제목, 표시용 상위 3건) · 전체 인용 수 · 전체 인용 도메인 목록 |

**발췌 규칙**: 원문 `response_text` 에서 마크다운 링크 `[라벨](url)`·표 구분선·표 파이프(|)→` · `·강조 기호(`**`, `` ` ``)·제목 기호(`#`)·각주 `[1, 2]`·이모지만 걷어 내고 230자에서 자릅니다. **원문에 없는 말은 지어내지 않습니다.**

**표기**: 홈·게임·결과·모든 정적 페이지·공유 카드에 `측정 주 2026-12-20` 과 `출처: GenRank.com` 을 표기합니다. 모든 카드의 “GenRank.com 질문 원문 ↗” 은 `https://www.genrank.com/ko-kr/q/{slug}` 로 연결됩니다.

---

## 5. 정적 페이지 · SEO

스크립트 없이 열리는 정적 HTML(첫 응답에 본문 포함, 페이지마다 `<title>`·`description`·`canonical`·`og:*`·`twitter:*`·측정 주·출처):

| 경로 | 수 | 내용 |
|---|---|---|
| `/` (`index.html`) | 1 | 게임 앱 + JS 비활성 시에도 보이는 히어로·설명·정적 색인(150+ 링크) |
| `/g/{question-slug}/` | **60** | 질문별 블라인드 대결 페이지 — 6개 AI 답변 발췌·추천 브랜드 Top 3·인용 출처 수·공식 순위 Top 5·“이 질문으로 블라인드 대결 해 보기”(`index.html#q=…`) |
| `/m/{model-slug}/` | **6** | AI별 프로필 — 자주 1순위로 뽑은 브랜드 Top 10·자주 인용한 도메인 Top 10·공식 1위 일치율·질문별 응답 60곳 |
| `/c/{category-key}/` | 60 | 카테고리 공식 순위 Top 15·주간 급변·(원문 응답 주제 10곳) 출처 독립성 |
| `/q/{question-slug}/` | 10 | 인용 출처 감사(원문 응답 180자 발췌·인용 링크·출처 독립성 지수) — v6 유지 |
| `/d/{domain}/` | 21 | 도메인 X-Ray(레버리지·제외 시뮬레이터) — v6 유지 |
| `sitemap.xml` | **158 URL** | 위 전체 + 홈 |
| `robots.txt` · `.nojekyll` · `assets/og-image.png` | | 크롤 허용·Jekyll 비활성·대표 이미지(1200×630) |

모델 slug: `gpt-6-luna` · `claude-haiku-5.5` · `gemini-3.5-flash-lite` · `google-ai-overview` · `naver-ai-overview` · `naver-ai-mode`.

---

## 6. 안정성 · 빈 결과 · 오류 안내

| 상황 | 화면 |
|---|---|
| 로딩 중(느린 응답) | 상단 로딩 배너 “질문과 AI 답변을 불러오는 중입니다…” (2.6초 지연 테스트 통과) |
| 요청 실패(HTTP 500·네트워크) | 오류 패널 “데이터를 불러오지 못했습니다” + 실패 사유(HTTP 500 등) + **다시 불러오기** 버튼 |
| 응답 지연 8초 초과 | `AbortController` 로 중단 → “데이터 응답이 너무 늦어 중단했습니다” + 다시 불러오기 |
| JSON 형식 오류 | “데이터를 읽지 못했습니다” |
| **빈 결과**(`duels` 가 없거나 응답 2개 미만 질문뿐) | “지금은 결투 질문이 없습니다” 빈 결과 패널 + 다시 불러오기 + 데이터 재수집 안내 |
| 잘못된 도전장 링크 | 홈에 “도전장 링크를 읽을 수 없습니다” 배너 + 새 월드컵 시작 |
| 클립보드 복사 실패 | 링크가 담긴 직접 복사 모달(텍스트 선택) |
| 알 수 없는 `#q=` 질문 | 홈 + 토스트 “질문을 찾을 수 없습니다.” |

- **API 키 비노출**: 수집 스크립트는 `GENRANK_API_KEY` 환경변수에서만 키를 읽고 어떤 파일에도 쓰지 않습니다. `data/_cache/`(원본 응답)·키 값은 저장소에 없습니다 — `scripts/test_ui.py` 가 저장소 전체 파일에서 키 값·`Bearer <토큰>` 패턴을 스캔해 확인합니다.
- 결과·기록은 브라우저 `localStorage`(`gr_wc_v7_store`)에만 저장됩니다(서버 없음). 저장이 막힌 환경에서는 기록 카드만 생략됩니다.

---

## 7. 주간 자동 갱신

`scripts/weekly-refresh.workflow.yml` 은 매주 일요일 00:30 KST(토요일 15:30 UTC)에 `fetch-*` → `build` → `build-duels` → `build_static_pages.py` 를 돌려 `data/jury_data.json`·`g/ m/ c/ q/ d/`·`sitemap.xml`·`index.html` 색인을 갱신하고 main·gh-pages에 푸시하는 GitHub Actions 워크플로 템플릿입니다.

> 이 저장소의 GitHub App에는 `workflows` 권한이 없어 `.github/workflows/` 로 직접 푸시할 수 없어 `scripts/` 안에 템플릿으로 두었습니다. GitHub 웹에서 `.github/workflows/weekly-refresh.yml` 로 복사하고 저장소 Secrets 에 `GENRANK_API_KEY` 를 등록하면 자동 실행이 시작됩니다. 시크릿이 없으면 수집을 건너뛰고 아무 것도 바꾸지 않습니다.

---

## 8. 파일 구조

```
index.html                     게임 앱(홈·게임·결과·모달·정적 색인)
assets/app.js                  게임 로직(시드·A/B 배치·결과 계산·도전장 인코딩·공유 카드 캔버스)
assets/styles.css              크림·남색·금색 테마 · 모바일 390×844 대응 · prefers-reduced-motion
assets/og-image.png            1200×630 대표 이미지
data/jury_data.json            GenRank 주간 스냅샷 (categories 60 · duels 60 · surfaces 6)
scripts/fetch_genrank.py       API v2 수집 (discover · fetch-cats · fetch-witness · fetch-duels · build · build-duels)
scripts/build_static_pages.py  정적 페이지 생성 (g/ m/ c/ q/ d/ · sitemap · 정적 색인)
scripts/make_og.py             OG 이미지 생성
scripts/test_ui.py             UI·상태·정적 검사 + 스크린샷
scripts/weekly-refresh.workflow.yml  주간 자동 갱신 워크플로 템플릿
g/ m/ c/ q/ d/                 정적 페이지 157곳
shots/                         스크린샷 + test_report.json
sitemap.xml · robots.txt · .nojekyll · LICENSE(MIT)
```

---

## 9. 스크린샷 (`shots/`)

| 파일 | 화면 |
|---|---|
| `01_desktop_home.png` | 홈(데스크톱, 전체) — 제목·시작 버튼·주제 칩·정적 색인 |
| `02_desktop_round_ab.png` | 라운드 1 — 질문과 이름 가린 A/B 답변 |
| `03_desktop_reveal.png` | 선택 직후 공개 — 모델명·제공사·추천 브랜드 Top 3·인용 수·공식 1위 비교 |
| `04_desktop_result.png` | 결과(전체) — 닮은 AI·취향 별명·AI별 선택 수·파생 지표·라운드별 요약 |
| `05_desktop_share_card.png` | 공유 카드 PNG(1080×1350, 캔버스 산출물) |
| `14b_desktop_card_modal.png` | 공유 카드 미리보기 모달 |
| `07_desktop_challenge_banner.png` | 도전장 링크로 들어온 홈의 도전장 배너 |
| `06_desktop_challenge_result.png` | 도전장 결과 — 나 ○○파 vs 상대 △△파, n경기 같은 선택 |
| `08_desktop_single_duel.png` | 한 질문 대결(`#q=`) |
| `24_desktop_home_record.png` | 홈의 “오늘의 6경기 완료 · 결과 보기” 기록 카드 |
| `25_desktop_challenge_invalid.png` | 잘못된 도전장 링크 오류 배너 |
| `10_mobile_home.png` · `11_mobile_round.png` · `12_mobile_reveal.png` · `13_mobile_result.png` · `14_mobile_share_modal.png` | 모바일 390×844 홈·라운드·공개·결과·공유 모달 |
| `15_static_duel_page.png` · `16_static_model_page.png` | 정적 g/ 질문 대결 페이지 · m/ AI 프로필 |
| `17_static_category_page.png` · `18_static_question_audit.png` · `19_static_domain.png` | 정적 c/ · q/ · d/ 페이지 |
| `20_state_loading.png` · `21_state_error.png` · `22_state_timeout.png` · `23_state_empty.png` | 로딩 · HTTP 500 오류 · 8초 타임아웃 · 빈 결과 |

---

## 10. 테스트가 확인하는 것 (`scripts/test_ui.py`)

홈(제목·버튼·칩·통계·신선도) → 오늘의 6경기 6라운드 자동 진행(선택 전 모델명 비노출, 라운드마다 다른 AI 2곳, 연속 같은 쌍 없음, 공개 정보) → 결과(닮은 AI·별명·막대 합계 6·지표 3종·요약 6행·X 링크·localStorage) → 공유 카드(1080×1350·PNG 다운로드) → 도전장 링크 복사·새 컨텍스트 재생(6/6) → 일부만 같은 링크(3/6) → 오늘의 6경기 완료 기록·재열람·날짜 시드 고정 → 자유 6경기 → 주제 팩(금융·통신 6라운드 전부 해당 그룹) → 한 질문 대결 → 잘못된 도전장 → 로딩/500/타임아웃/빈 결과 → 모바일 390×844 가로 넘침 0·터치 44px → JS 비활성 히어로·색인 링크 → 정적 페이지 g·m·c·q·d → 콘솔/JS 에러 0 → 키 비노출·이모지 없음·메타 태그·sitemap 158·데이터 품질(발췌 230자·360응답)·README 항목.

---

## 11. AI 도구와 자료

- 제작 보조: Anthropic Claude 기반 AI 에이전트가 데이터 수집 스크립트, 프론트엔드(HTML·CSS·JS), 정적 페이지 생성기, 테스트, README 작성을 도왔습니다. 요구사항·컨셉·검토·승인은 사람이 했습니다.
- 데이터: GenRank.com API v2 가 측정·공개한 질문, AI 응답 발췌, 추천 브랜드, 인용 출처, 공식 순위를 출처 표기(`출처: GenRank.com`, 측정 주 2026-12-20)와 함께 사용했습니다.
- 앱에는 AI 생성 이미지·음성·영상, 외부 라이브러리, 남의 코드·음악·그림을 쓰지 않았습니다. OG 이미지는 이 페이지의 HTML을 스크린샷으로 만든 것입니다.
- 시연 영상(기존 유지): <https://youtu.be/D-Grjx3aUCY>

## 12. 라이선스

MIT — `LICENSE` 참고. 데이터의 권리는 GenRank.com 에 있습니다.
