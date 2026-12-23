# 접수 마감 전에

**2027년 자격증·어학, 학원·인강 결제 전날 밤 — 내 하루 공부시간 × 권장 시간 × 다음 접수 마감으로 실제 붙을 수 있는 회차를 판별하는 계산기.**
GenRank.com 주간 인덱스(API v2, 측정 주 **2026-12-20**)의 교육 카테고리 4곳·질문 4개의 **6개 AI 실제 응답**과, 시행기관 공고에서 2026-12-23에 확인한 **2027년 시험 일정 9종·원서접수 45회차**를 결합했습니다.

- 라이브: <https://lucyleeswiss-lab.github.io/genrank-ai-jury/>
- GenRank 개발 트랙 출품작 **0151** · 측정 주 2026-12-20 · 방법론 7.2 · 기준일 2026-12-23 · **출처: GenRank.com**
- **갱신 배지**: 매주 일요일 측정 주 갱신 · 마지막 수집 **2026-12-19 UTC** · 다음 갱신 **2026-12-27** · 8일 경과 시 만료 경고
- 외부 라이브러리 없음(HTML + CSS + 바닐라 JS) · 정적 호스팅(GitHub Pages) · 로그인·결제 없음

---

## 1. 빠른 시작 — 무엇이고, 어떻게 돌리고, 어떤 GenRank API를 쓰나

### 1-1. 서비스 한 줄 요약

**한 줄 요약** — 2027년 자격증·어학을 준비하는 **직장인·취준생**이 **학원·인강 결제 전날 밤**, **내 하루 공부시간**과 **다음 시험 접수 마감**으로 실제 붙을 수 있는 회차를 판별하는 계산기입니다. (확보 시간 = (시험일 − 오늘)일 × 하루 공부시간 ≥ 권장 시간×1.2 & 접수 마감 D-14 이상 → **추천** / 그 밖의 경우 **주의·다음 회차·공고 전**.) GenRank 교육 카테고리 4곳의 **공식 1위와 6개 AI 1순위가 어긋나는 사실**도 같은 데이터로 검증합니다 (아래 3절).

### 1-2. 로컬 실행·빌드 방법

```bash
# 1) 로컬에서 열기 (설치·빌드 불필요)
python3 -m http.server 8000        # 브라우저에서 http://localhost:8000/  (index.html)

# 2) 정적 사이트 다시 만들기
python3 scripts/build.py           # index.html · e/ c/ q/ m/ b/ · ics/ · sitemap.xml · data/site_data.json · data/week_meta.json
python3 scripts/make_og.py         # assets/og-image.png (1200×630, Playwright 필요)

# 3) UI·상태·정적 검증 (로컬 서버 + 헤드리스 Chromium 자동 실행)
python3 scripts/test_ui.py         # shots/*.png · shots/test_report.json — 모든 검사 PASS 시 exit 0
```

- `index.html`은 계산기 데이터를 `<script type="application/json" id="site-data">` 안에 직접 포함하므로 **JavaScript 없이도 정적 판별표·수치·GenRank 링크가 그대로 보입니다.**
- JS가 켜지면 같은 출처의 공개 스냅샷 메타 `data/week_meta.json`만 `fetchWithTimeout(…, 5000)`으로 확인합니다. GenRank API 키는 브라우저에 전달되지 않습니다.

### 1-3. 사용한 GenRank.com API v2 경로

```http
# base: https://www.genrank.com  ·  모든 요청에 Authorization: Bearer $GENRANK_API_KEY, language=ko
GET /api/v2/categories?limit=1000
GET /api/v2/models
GET /api/v2/runs?weeks=6
GET /api/v2/categories/{key}/rankings?limit=15
GET /api/v2/categories/{key}/matrix?limit=15
GET /api/v2/categories/{key}/questions?limit=50
GET /api/v2/questions/{slug}/results
```

- 수집 스크립트: `scripts/fetch_genrank.py` (`discover` · `fetch-cats` · `fetch-witness` · `fetch-duels` · `build` · `build-duels`)
- API 키는 **환경변수에서만** 읽습니다. 코드·저장소 파일·README·화면 어디에도 기록하지 않습니다 (요청 간 2.3초 간격, 429/503은 `Retry-After` 후 재시도).
- 모든 요청에 `language=ko`. 응답 캐시는 `data/_cache/`(gitignore, 저장소에 올리지 않음)에만 남습니다.

### 1-4. 자동 갱신 주기 · 만료 처리 기준

| 항목 | 내용 |
|---|---|
| 측정 주 | GenRank.com 주간 인덱스 **매주 일요일 갱신** · 마지막 수집 **2026-12-19 UTC** · 측정 주 **2026-12-20** · 다음 갱신 **2026-12-27** |
| 주간 갱신 스크립트 | `scripts/weekly-refresh.sh` — GenRank API v2 수집 → `data/jury_data.json` → `data/week_meta.json` → `scripts/build.py` 재빌드. 매주 일요일 00:30 KST(토 15:30 UTC) 기준 |
| GitHub Actions 템플릿 | `scripts/weekly-refresh.workflow.yml` — `.github/workflows/weekly-refresh.yml`로 복사하고 `GENRANK_API_KEY` 시크릿을 등록하면 매주 자동 실행. **이 저장소 연결에는 Actions 권한이 없어 자동 실행은 아직 꺼져 있으며, 수동·크론 실행(`scripts/weekly-refresh.sh`)으로 갱신합니다** |
| 만료 기준 | 화면은 열릴 때 `data/week_meta.json`을 **5초 타임아웃**으로 확인하고, 측정 주 시작일로부터 **8일 이상 경과**하면 상단에 “오래된 스냅샷” 경고 배너·다음 갱신일을 표시. 2026-12-23 기준 3일 경과 → 정상 |
| 갱신 후 확인 | `python3 scripts/test_ui.py` — `week_meta.json`·`site_data.json`의 `week_start`/`next_refresh`와 정적 페이지 전체를 다시 검증 |

### 1-5. 화면 증빙 (실제 캡처 — `python3 scripts/test_ui.py`가 저장)

| 데스크톱 첫 화면 (1280px) | 모바일 첫 화면 (390×844) |
|---|---|
| ![데스크톱 첫 화면](shots/01_desktop_home.png) | ![모바일 첫 화면](shots/11_mobile_home.png) |

**상태 처리 5종 — 로딩 · 느린 응답(5초 타임아웃) · API 오류 · 스냅샷 만료 · 빈 결과**

| 로딩 | 느린 응답 → 5초 타임아웃 | API 오류 (HTTP 500) |
|---|---|---|
| ![로딩 상태](shots/20_state_loading.png) | ![타임아웃 상태](shots/21_state_timeout.png) | ![API 오류 상태](shots/22_state_error.png) |

| 스냅샷 만료 (8일 경과) | 빈 결과 (검색·필터 0건) + 초기화 | 모바일 빈 결과 |
|---|---|---|
| ![스냅샷 만료](shots/23_state_expired.png) | ![빈 결과](shots/24_state_empty_result.png) | ![모바일 빈 결과](shots/25_mobile_empty_result.png) |

---

## 2. 무엇을 하나요 — 공부시간 × 권장시간 × 접수 마감 판별 계산기

| | |
|---|---|
| **특정 사용자·순간** | 2027년 자격증·어학을 준비하는 **직장인·취준생**이 학원·인강 **결제 전날 밤** |
| **핵심 계산** | 오늘(기준일 2026-12-23)부터 다음 시험일까지 남은 일수 × 내 하루 공부시간 = **확보 시간**, 이를 시험별 **권장 시간**과 비교해 **추천 / 주의 / 다음 회차 / 공고 전** 판별 |
| **이 서비스 아니면 알 수 없는 사실** | AI가 많이 추천한 학원·앱에 2027 공식 접수 마감을 겹쳐 보면, **이번 회차는 시간이 모자라거나 접수 마감이 먼저 오는 조합**이 보입니다 (3절) |
| **결과 뒤 바로 할 일** | 선택한 회차의 **원서접수·시험일 `.ics` 즉시 내려받기** · **주차별 공부 체크리스트 복사** · **결제 전 체크 질문 3개 복사** · GenRank 질문/카테고리/브랜드 원문 링크 |
| **첫 HTML 정적 본문** | JavaScript 없이 열어도 **오늘 기준 판별표(9개 시험 × 2h/4h)·수치·판별·GenRank 링크·출처·확인일**이 그대로 보입니다 |
| **다시 찾아올 이유** | 새 측정 주(매주 일요일)와 2027 일정 공고(JLPT 등)가 갱신되고, 계산기는 오늘 날짜로 D-Day를 다시 셉니다 |

### 판별 규칙 (화면·문서에 그대로 적힌 규칙만 사용)

- **확보 시간** = (시험일 − 오늘)일 × 하루 공부시간
- **추천** — 확보 시간 ≥ 권장 시간 × 1.2 이고 원서접수 마감까지 D-14 이상
- **주의** — 확보 시간 ≥ 권장 시간이지만 1.2배 미만, 또는 정기접수 마감이 D-14 미만
- **다음 회차** — 확보 시간 < 권장 시간 (지금 결제해도 이번 회차에는 시간이 모자람)
- **공고 전** — 시행기관이 2027년 일정을 아직 공고하지 않은 시험(JLPT)
- 지난 회차는 자동으로 건너뛰고 다음 회차로 계산합니다. 토익은 **정기접수 마감**을 기준으로 하고 **특별추가접수 마감**을 함께 표시합니다.

### 권장 학습시간 — 공식 기준이 아닌 이 도구의 가정

| 시험 | 권장 시간 | 계산 근거(가정) |
|---|---:|---|
| 정보처리기사 | 90h | 필기·실기(필답) 2단계 — 입문자 기준 90시간 |
| 9급 공무원 | 180h | 필기(국어 + 선택 2과목) + 면접 — 입문자 기준 180시간 |
| 한국사능력검정(심화) | 60h | 심화 1과목·50문항 — 입문자 기준 60시간 |
| 컴퓨터활용능력 1급 | 75h | 필기 3과목 × 15시간 + 실기 30시간 |
| SQLD | 40h | 2과목 × 20시간 |
| ADsP | 45h | 3과목 × 15시간 |
| TOEIC | 80h | LC·RC 2영역 × 40시간, 목표 700점대 입문 기준 |
| JLPT N3 | 120h | 언어지식·독해·청해 3영역 × 40시간, N3 기준 |
| 공인중개사 | 240h | 1차 2과목 + 2차 4과목 × 40시간 |

> 권장 시간은 **시행기관의 공식 기준이 아닙니다.** 목적은 “공식 합격 예측”이 아니라 “결제 전날 밤에 내 시간과 접수 마감을 먼저 확인”하는 것입니다. 기준값·근거 문구는 `data/exam_schedule.json`의 `recommended_hours`·`recommended_basis`에 있습니다.

### 오늘(2026-12-23) 기준 결과 — 첫 HTML에 정적으로 렌더

**하루 2시간(직장인 기본):** 추천 4 · 주의 2 · 다음 회차 2 · 공고 전 1
**하루 4시간(취준생 기본):** 추천 6 · 주의 1 · 다음 회차 1 · 공고 전 1

| 시험 | 다음 회차 | 원서접수 마감 | 시험일 | 확보 2h/일 vs 권장 | 판별 2h | 판별 4h | AI 추천 준비처 (GenRank 순위) |
|---|---|---|---|---|---:|---|---|---|
| 정보처리기사 | 2027년 1회 | 1/21 (D-29) | 2/12 (D-51) | 102h / 90h (113%) | 주의 | 추천 | 에듀윌 #1 · 해커스자격증 #13 |
| 9급 공무원 | 2027년 국가직 | 1/29 (D-37) | 3/27 (D-94) | 188h / 180h (104%) | 주의 | 추천 | 공단기 #3(6/6) · 에듀윌 #1 · 박문각 #2 · 해커스공무원 #7 · 메가공무원 #8 |
| 한국사능력검정(심화) | 제82회 | 1/19 (D-27) | 2/13 (D-52) | 104h / 60h (173%) | 추천 | 추천 | 에듀윌 #1 |
| 컴퓨터활용능력 1급 | 상시 첫 시험 | 1/4 (D-12) | 1/8 (D-16) | 32h / 75h (43%) | 다음 회차 | 다음 회차 | 에듀윌 #1 · 해커스자격증 #13 |
| SQLD | 제64회 | 2/5 (D-44) | 3/13 (D-80) | 160h / 40h (400%) | 추천 | 추천 | 에듀윌 #1 · 해커스자격증 #13 |
| ADsP | 제52회 | 1/29 (D-37) | 2/27 (D-66) | 132h / 45h (293%) | 추천 | 추천 | 에듀윌 #1 |
| TOEIC | 제587회 | 정기 1/4 (D-12) · 추가 1/13 | 1/16 (D-24) | 48h / 80h (60%) | 다음 회차 | 주의 | 파고다어학원 #1 · YBM 어학원 #2 · 시원스쿨 #6 · 산타 #15(3/6) · 듀오링고 #1 |
| JLPT | 공고 전 | — | — | — | 공고 전 | 공고 전 | 시사일본어학원 #3 · 파고다어학원 #1 · YBM 어학원 #2 |
| 공인중개사 | 제38회 | 8/6 (D-226) | 10/30 (D-311) | 622h / 240h (259%) | 추천 | 추천 | 에듀윌 #1 · 해커스 공인중개사 학원 #4 |

GenRank 순위는 '공무원 및 자격증 학원'(231개 브랜드)·'외국어학원'(278)·'언어 학습 앱'(200)·'코딩 부트캠프'(206) 카테고리의 측정 주 2026-12-20 공식 순위입니다. 각 브랜드가 그 시험 과정을 여는지는 브랜드마다 다릅니다 — 과정 개설은 학원에서 확인하세요.

---

## 3. 이 서비스 아니면 알 수 없는 사실 — AI 1순위 vs GenRank 공식 1위 불일치 검증

### 3-0. 총량 헤드라인

> **교육 4개 카테고리 공식 1위 중 3곳이 해당 세부 질문에서 AI 1순위 0/6**
> 공무원 및 자격증 학원 1위 **에듀윌** 0/6 · 언어 학습 앱 1위 **듀오링고** 0/6 · 외국어학원 1위 **파고다어학원** 0/6 — 코딩 부트캠프 1위 **삼성청년SW아카데미**만 AI 1순위 4/6. 측정 주 2026-12-20 · 질문 4개 × AI 6곳 실제 응답(`entities` 1순위) 기준.

(수치는 `data/jury_data.json`에서 빌드 스크립트가 직접 계산합니다 — `scripts/build.py`의 `wow_headline`, 하드코딩 아님.)

### 3-1. GenRank 데이터에서 찾은 숨은 사실 4 (공식 1위 ≠ AI 1순위)

1. **공단기 6/6 vs 에듀윌 0/6** — '9급 공무원 학원 어디가 유명해?' 질문에서 6개 AI 전원이 1순위로 꼽은 곳은 **공단기**(6/6). GenRank 종합 1위 **에듀윌**(점수 181.7·언급률 40%)은 이 질문에서 AI 1순위 0/6, 상위 3위 1/6. GPT-6 Luna와 네이버 브리핑은 박문각(38%)을 가장 많이 언급.
2. **듀오링고 0/6** — '언어 학습 앱' 공식 1위 듀오링고(점수 318.5·언급률 52%, 6개 AI 중 5곳이 최다 언급)는 '토익 공부 앱 추천해 줘' 질문에서 **AI 1순위 0/6·상위 3위 0/6**. 대신 산타·산타토익이 합쳐 3/6로 가장 많았고 해커스토익 1, 해커스 토익 기출보카 1, 진토익 1.
3. **파고다어학원 0/6** — '외국어학원' 공식 1위 파고다어학원(점수 209.4·언급률 38%, 6개 AI 중 5곳이 최다 언급)은 '스페인어나 프랑스어 배우기 좋은 학원' 질문에서 AI 1순위 0/6. 1순위는 펠리스 스페인어학원 2·세르반테스 문화원 2·사라스페인어 1·YBM어학원 신촌센터 1로 4곳에 분산. Claude Haiku 5.5는 파고다어학원(6/32)보다 YBM 어학원(8/32)을 더 많이 언급.
4. **Claude만 미국 10곳** — '코딩 부트캠프 순위 알려줘'에서 6개 AI 중 5곳의 1순위는 한국 부트캠프(삼성청년SW아카데미 4/6, SW마에스트로 1/6). Claude Haiku 5.5만 App Academy 1위 등 미국 부트캠프 10곳을 나열하며 "한국에서 듣는 곳은 거의 없다"고 답함.

### 3-2. 공식 일정 × 내 하루 시간으로 검산하면 (하루 2시간)

- **TOEIC 제587회(1/16)**: 24일 × 2h = **48h / 권장 80h (60%, 32h 부족)** → 다음 회차. AI 1순위 앱 산타·외국어학원 1위 파고다어학원을 지금 결제해도 마찬가지. 다음 회차 제588회(1/31)도 78h(98%)로 모자라고, 제589회(2/14)부터 106h로 여유가 생깁니다.
- **컴활 1급 상시 첫 시험(1/8)**: 16일 × 2h = **32h / 75h (43%, 43h 부족)** → 다음 회차. 상시검정이라 1/4 접수 후 시험일을 뒤로 잡을 수 있습니다.
- **정보처리기사 1회 필기(2/12)**: 51일 × 2h = **102h / 90h (113%)** → 주의. 원서접수 1/18~1/21(D-29)로 접수 마감이 먼저 옵니다.
- **9급 공무원(3/27)**: 94일 × 2h = **188h / 180h (104%)** → 주의. AI 6곳 만장일치 1위 공단기로 결제하기 전에 접수 마감(D-37)과 주당 시간을 먼저 맞춰야 합니다.

---

## 4. 데이터 구조와 출처

### 4-1. 파일

| 파일 | 내용 |
|---|---|
| `data/jury_data.json` | GenRank.com API v2 주간 스냅샷. 측정 주 2026-12-20, 방법론 7.2 — `categories`(60곳, 그중 교육 4곳 사용)·`duels`(질문 60개 중 교육 4곳의 6개 AI 응답)·`surfaces`(AI 6곳) |
| `data/week_meta.json` | 공개 스냅샷 메타 — `week_start`·`next_refresh`·`stale_after_days`(8)·`collection_completed_utc`. 브라우저가 5초 타임아웃으로 읽어 신선도를 판단 |
| `data/exam_schedule.json` | **2027년 시험 일정**(공식 공고 확인분) 9종·45회차 + `recommended_hours`·`recommended_basis` + 준비처 매핑(`prep`) + `meta.rule`(판별 규칙) + `meta.as_of`(2026-12-23) |
| `data/site_data.json` | 빌드 파생 데이터(카테고리 4곳 Top 15 × AI별 언급률, 질문 4개 응답, 시험별 오늘 판별) — 검증·재현용 |
| `index.html` | **정적 본문**(판별표·총량 헤드라인·숨은 사실·AI별 추천 순위·방법론·출처·색인) + 계산기용 JSON(`<script id="site-data">`) |
| `assets/app.js` | 계산기(슬라이더 0.5~6h·프리셋·시험군 필터·**검색**·회차 선택·체크리스트/질문 복사·`.ics` 생성) + **상태 처리 모듈**(`fetchWithTimeout` 5초·재시도·빈 결과 초기화·8일 만료 배너) |
| `assets/styles.css` | 편집 데스크 톤 디자인(크림 종이·먹색 활자·주홍 D-Day), 모바일 390px 대응 |
| `ics/*.ics` | 시험별 2027 전 회차 캘린더 8개 + `next-registrations.ics`(다음 접수 일정) |
| `e/{시험}/` | 시험 9종 상세 — 전 회차 일정·오늘 판별·AI 추천 준비처·체크 질문 3개 |
| `c/{카테고리}/` | 교육 카테고리 4곳 — 공식 순위 Top 15·AI별 언급률·AI 1순위 분포 |
| `q/{질문}/` | 질문 4곳 — 6개 AI 실제 응답 발췌(최대 230자)·1순위 브랜드·공식 1위 비교 |
| `m/{AI}/` | AI 6곳 — 카테고리별 최다 언급 브랜드·질문별 1순위 |
| `b/{카테고리}/{브랜드}/` | 교육 카테고리 Top 15 브랜드 60곳 — AI 6곳 언급률·연결된 시험 |
| `sitemap.xml` | 84 URL (홈 1 + e 9 + c 4 + q 4 + m 6 + b 60) |

### 4-2. 2027 시험 일정 출처 (확인일 2026-12-23)

| 시험 | 시행기관 | 공고·출처 | 상태 |
|---|---|---|---|
| 정보처리기사 | 한국산업인력공단(Q-Net) | 2027년도 국가기술자격검정 시행공고(공고 제2026-195호, 2026-11-27) — 필기 1회 1/18~1/21 접수·2/12~3/2 시험, 실기 1회 4/18 등 | 공고 확정 |
| 9급 공무원 | 인사혁신처 | 2027년도 국가공무원 공개경쟁채용시험 등 일정 공고(공고 제2026-595호, 2026-11-05) — 접수 1/25~1/29, 필기 3/27 | 공고 확정 |
| 한국사능력검정(심화) | 국사편찬위원회 | 2027년도 시행 일정(2026-10-30 보도자료·2026-11-03 공지) + 제82회 접수 안내(2026-12-11) — 제82~86회 | 공고 확정 |
| 컴퓨터활용능력 1급 | 대한상공회의소 | 2027년 상시 자격시험 시작일정 안내(2026-11-25) — 1/4 접수 개시·1/8 첫 시험·시험일 4일 전 마감 | 공고 확정(상시) |
| SQLD | 한국데이터산업진흥원 | 2027년도 데이터자격검정 시행 공고(2026-11-27) — 제64~67회 | 공고 확정 |
| ADsP | 한국데이터산업진흥원 | 2027년도 데이터자격검정 시행 공고(2026-11-27) — 제52~55회 | 공고 확정 |
| TOEIC | YBM 한국TOEIC위원회 | 2027년 TOEIC 정기시험 일정 안내(2026-11-02) — 제587~612회 26회 | 공고 확정 |
| JLPT | JLPT 한국실시위원회 | 2027년 일정 **공고 전**. 참고(2026년 공식): 1회 접수 4/1~4/19·시험 7/5, 2회 9/1~9/20·시험 12/6 | 공고 전 |
| 공인중개사 | 한국산업인력공단 | 2027년도 국가전문자격시험 시행일정 사전 재공고(공고 제2026-192호, 2026-12-08) — 제38회 8/2~8/6 접수·10/30 시험 | 사전 공고(예정) |

> 일정은 변경될 수 있습니다. 접수 전 각 시행기관 공고를 다시 확인하세요. 공식 공고에서 확인되지 않은 날짜는 넣지 않았고, JLPT는 2027년 공고가 없어 판별을 보류(공고 전)하고 2026년 공식 일정을 참고로만 표시합니다.

### 4-3. GenRank 데이터 (측정 주 2026-12-20 · 방법론 7.2)

- 출처: <https://www.genrank.com/ko-kr> 주간 인덱스 API v2 (수집 완료 2026-12-19 UTC)
- AI 6곳: GPT-6 Luna(OpenAI, 25%) · 네이버 AI 브리핑(Naver, 23%) · Claude Haiku 5.5(Anthropic, 19%) · Gemini 3.5 Flash-Lite(Google, 16%) · 구글 AI 요약(Google, 9%) · 네이버 AI탭(Naver, 8%)
- 교육 카테고리 4곳: `services-education-certification`(공무원 및 자격증 학원, 231) · `services-education-language`(외국어학원, 278) · `software-education-languages`(언어 학습 앱, 200) · `services-education-coding`(코딩 부트캠프, 206)
- 질문 4개의 실제 응답 24개: `education-certification-best-general`, `education-language-best-general`, `education-languages-best-general`, `education-coding-best-general`
- 응답 발췌는 원문에서 마크다운만 정리했고 지어낸 문장은 없습니다. 추천 브랜드(`entities`)·순위(`rankings`)·언급 횟수(`matrix`)·인용 수는 API 값 그대로입니다.
- GenRank 원문 링크: 질문 `https://www.genrank.com/ko-kr/q/{slug}` · 카테고리 `/ko-kr/c/{key}` · 브랜드 `/ko-kr/e/{slug}`

---

## 5. 실행 방법 (세부)

### 1) 로컬에서 열기 (설치·빌드 불필요)

```bash
cd genrank-ai-jury
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000/  (index.html)
```

`index.html`은 계산기 데이터를 `<script type="application/json" id="site-data">` 안에 직접 포함합니다. JS가 켜지면 `data/week_meta.json`만 같은 출처에서 읽어 최신 스냅샷 여부를 확인합니다(5초 타임아웃). `file://`로 열면 이 확인을 건너뛰고 내장 스냅샷으로 계산합니다. 로컬 서버를 쓰면 클립보드 복사가 바로 동작합니다.

### 2) 데이터 다시 수집 (GenRank API v2 · 키는 환경변수로만)

```bash
export GENRANK_API_KEY=...        # 코드·저장소 파일에는 절대 쓰지 않습니다

python3 scripts/fetch_genrank.py discover
python3 scripts/fetch_genrank.py fetch-cats --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-cats --start 30 --count 30
python3 scripts/fetch_genrank.py fetch-duels --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-duels --start 30 --count 30
python3 scripts/fetch_genrank.py build
```

또는 한 번에: `scripts/weekly-refresh.sh`

- 요청 간 2.3초 간격(분당 약 26건, 대회 한도 30건/분 이내), 429/503은 `Retry-After`만큼 기다렸다가 재시도합니다.
- 원본 응답은 `data/_cache/`에 캐시됩니다(`.gitignore` 포함, 저장소에 올리지 않음).
- 2027년 시험 일정은 `data/exam_schedule.json`에 사람이 공고 원문을 확인해 기록합니다(확인일 필드 `checked_at`).

### 3) 정적 사이트 다시 만들기

```bash
python3 scripts/build.py      # index.html · e/ c/ q/ m/ b/ · ics/ · sitemap.xml · robots.txt · data/site_data.json · data/week_meta.json
python3 scripts/make_og.py    # assets/og-image.png (1200×630) — Playwright 필요
```

### 4) UI·상태 검증 (로컬 서버 + 헤드리스 Chromium 자동 실행)

```bash
python3 scripts/test_ui.py
# → shots/*.png (01~19 화면 + 20~25 상태 화면) + shots/test_report.json · 모든 검사 PASS 시 exit 0
```

---

## 6. 사용한 GenRank API v2 경로 (상세 표)

| 경로 | 메서드 | 이 앱에서 쓰는 곳 | 수집 명령 |
|---|---|---|---|
| `/api/v2/categories?limit=1000` | GET | 카테고리 60곳 메타(이름·그룹·질문 수) — 교육 4곳 추출 | `discover` / `build` |
| `/api/v2/models` | GET | AI 6곳 모델 정보(표시 이름·제공사·가중치) | `discover` / `build` |
| `/api/v2/runs?weeks=6` | GET | 주간 실행 상태(측정 주·완료 여부) | `discover` / `build` |
| `/api/v2/categories/{key}/rankings?limit=15` | GET | 교육 카테고리 공식 순위 Top 15·점수 — c/·b/ 페이지, 판별표 준비처 | `fetch-cats` |
| `/api/v2/categories/{key}/matrix?limit=15` | GET | AI별 브랜드 언급 횟수/시도 — AI별 추천 순위, m/·b/ 페이지 | `fetch-cats` |
| `/api/v2/categories/{key}/questions?limit=50` | GET | 카테고리 질문 목록 — 대표 질문 선정 | `fetch-duels` |
| `/api/v2/questions/{slug}/results` | GET | 질문 4개의 6개 AI 원문 응답·추천 브랜드·인용 출처 — q/ 페이지, 숨은 사실 | `fetch-duels` |

- 모든 요청에 `Authorization: Bearer $GENRANK_API_KEY`(환경변수에서만 읽음) · `language=ko`.
- 응답 캐시: `data/_cache/{경로}__{쿼리}.json` (gitignore).

---

## 7. `.ics` 캘린더 파일

- 정적: `ics/{exam}.ics` — 그 시험의 2027년 전 회차(원서접수 시작·마감, 특별/추가접수, 시험일, 합격 발표, 실기·면접 일정). 각 일정은 하루 전 알림(`VALARM`)을 포함합니다.
- 정적: `ics/next-registrations.ics` — 9개 시험의 다음 회차 접수 시작·마감·시험일만 모은 달력.
- 계산기: 시험을 고르고 **목표 회차**를 선택한 뒤 「선택 회차 .ics 내려받기」 → 그 회차만의 `.ics`를 브라우저에서 바로 생성(Blob)해 저장합니다.

## 8. 안정성·접근성 — 상태 처리

| 상태 | 화면 동작 | 구현 |
|---|---|---|
| **로딩** | “최신 스냅샷 확인 중…” 상태 표시 | `checkSnapshot()` → `fetchWithTimeout("data/week_meta.json", 5000)` |
| **느린 응답** | 5초 안에 응답이 없으면 “응답이 느립니다” + **재시도** 버튼, 내장 스냅샷으로 계속 계산 | `AbortController` 5초 타이머 → `kind: "timeout"` |
| **API 오류** | HTTP 4xx·5xx·네트워크 오류 시 상태 코드와 함께 안내 + **재시도** 버튼 | `res.ok` 검사 → `kind: "http"`, `catch` → `kind: "network"` |
| **빈 결과** | 검색·시험군 필터 0건이면 “조건에 맞는 시험이 없습니다” + **필터·검색 초기화** 버튼 | `renderEmptyState()`, `data-reset-filters` |
| **스냅샷 만료** | 측정 주 시작일에서 **8일 이상** 지나면 “오래된 스냅샷” 경고 배너 + 다음 갱신일 + 재시도 | `diffDays(today, week_start) >= STALE_AFTER_DAYS(8)` |
| **새 측정 주** | 내장 스냅샷과 다른 `week_start`가 배포되면 “새로 고침” 버튼 | `meta.week_start !== DATA.week_start` |

- API 키 비노출(환경변수만), 정적 페이지마다 title·description·canonical·og:image, JSON-LD(WebApplication·FAQPage·Event·QAPage).
- 클립보드 복사 실패 시 직접 복사 모달, `.ics`는 표준 VCALENDAR 텍스트(UTF-8, 75옥텟 접기).
- 모바일 390×844: 가로 넘침 0, 버튼·칩 40px 이상, 표·일정표는 컨테이너 안에서 가로 스크롤.
- 페이지마다 측정 주 2026-12-20·기준일 2026-12-23·다음 갱신 2026-12-27·출처 GenRank.com과 시행기관 공고를 표기합니다.
- 검증 결과: `python3 scripts/test_ui.py` → `shots/test_report.json` (전부 PASS, 콘솔·JS 에러 0).

## 9. AI 도구 사용 내역

AI 코딩·설계·문서 보조: Anthropic Claude 기반 Pickle AI 에이전트로 데이터 가공 스크립트, 프론트엔드(HTML·CSS·JS), 정적 페이지 생성기, UI 테스트, README 작성을 지원받았습니다. 요구사항·컨셉·디자인·검토·승인은 사람이 했습니다.
데이터: GenRank.com API v2가 측정·공개한 질문·AI 응답·추천 브랜드·공식 순위를 출처 표기와 함께 사용했습니다. 2027년 시험 일정은 각 시행기관 공고를 직접 확인해 옮겼습니다. 외부 라이브러리·남의 코드·음악·그림을 쓰지 않았습니다.
