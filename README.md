# AI 출처 에코 감사관 — 인용 편향·주간 급변·블라인드 근거 검증기

> **비교 리뷰·추천 콘텐츠를 쓰는 에디터·블로거**와 **광고·바이럴에 휘둘리지 않고 근거 원문까지 따지는 꼼꼼한 구매자**가, 콘텐츠 **발행 직전**이나 **결제 직전**에 여는 「AI 출처 에코 감사관」입니다. 지금까지는 여러 AI에 같은 질문을 던져 답을 눈으로 비교하거나 검색 상위 블로그·광고성 리뷰를 그대로 옮겨 적었지만, 이 앱은 **AI들이 실제로 인용한 출처 도메인(citations)을 모아** 그 답이 서로 다른 출처에서 나온 독립적인 근거인지, 같은 사이트 한두 곳을 베껴 온 **에코(쏠림)**인지 출처 독립성 지수로 감사하고, 이번 주 갑자기 순위가 튀어오른 브랜드를 **바이럴·캠페인 개입 의심 신호**와 함께 포착하며, 브랜드·서비스 이름과 AI 정체를 가린 채 근거와 인용 도메인만으로 판단하는 **팩트체크 훈련**까지 제공합니다.
> GenRank.com 주간 인덱스(API v2) 실데이터 기반 · **측정 주: 2026-12-20** · 출처: GenRank.com · **GenRank 개발 트랙 출품작** (참가 번호 0151)

![첫 화면 — 출처 에코 감사(외식 프랜차이즈 79점 · 독립 출처 교차검증 우수)](shots/01_desktop_home_audit.png)

---

## 0. v5 변경 요약 (2026-12-22)

| 항목 | v4 → v5 |
|---|---|
| **디자인과 만듦새** | 탭·제목·버튼·배지의 이모지 아이콘을 모두 제거하고, 3열 균일 카드 그리드를 **에디토리얼/비대칭 레이아웃**(상단 괘선, 세리프 큰 숫자, 번호 붙은 원장형 행 목록, 좌우 비대칭 지표·밴드)으로 재정비 |
| **GenRank.com 연결** | 데이터·브랜드·카테고리·질문 옆마다 실제 동작하는 원본 링크를 직접 배치 — 카테고리 `https://www.genrank.com/ko-kr/c/{key}`, 질문 `/ko-kr/q/{slug}`, 브랜드 `/ko-kr/e/{slug}`, 출처 `/ko-kr/sources` |
| **핵심 기능** | JS 실행 전 **정적 `index.html` 자체**에 이번 주 실제 감사 결과(외식 79 · 신용카드 67 · 주간 급변 76건 · 신호 16/23/52/12 · 급등 65/급락 11 · 독립성 순위 88→64)를 넣어 두어 "불러오는 중"만 보이던 문제 해소. 앱 로드 후에는 중복을 피해 숨김 |
| **검색 노출·문서** | `README.md`에 **사용한 GenRank API v2 경로 목록 표** 추가. 카테고리 60곳·질문 10곳 **정적 페이지**(`c/{key}/`, `q/{slug}/`)와 `sitemap.xml`·`robots.txt`·`og:image`·canonical/OG 메타, 정적 페이지 색인 추가 |

## 1. 작품 소개

AI가 “무엇이 좋은지” 답할 때, 설령 여러 AI가 같은 브랜드를 추천해도 **그것이 서로 다른 출처에서 나온 독립적 근거인지, 같은 사이트 한두 곳을 베껴 온 에코인지**는 알 수 없었습니다. 「AI 출처 에코 감사관」은 GenRank.com이 매주 측정해 공개하는 **한국어 AI 답변 인덱스**(6개 AI × 60개 카테고리 × 867개 브랜드 + 질문별 실제 응답·인용 출처·전주 순위)를 바탕으로 **인용 출처 도메인을 감사**합니다.

| | |
|---|---|
| **누가 여는가** | ① 비교 리뷰·추천 콘텐츠를 쓰는 **에디터·블로거** ② 광고·바이럴에 휘둘리지 않고 근거 원문까지 따지는 **꼼꼼한 구매자** ③ 브랜드 선입견 없이 근거의 힘을 검증하려는 분 |
| **언제 여는가** | ① 리뷰·추천 글을 **발행하기 직전** “이 AI 답변이 특정 커뮤니티·제휴사 한두 곳만 베껴 온 에코인지” 10초 만에 감사할 때 ② **결제하기 직전** “이 브랜드가 이번 주 갑자기 튀어오른 바이럴·캠페인은 아닌지” 점검할 때 ③ 어떤 AI의 답을 인용할지 **근거와 인용 도메인만으로** 가려 검증할 때 |
| **지금까지는** | 여러 AI에 같은 질문을 던져 답을 눈으로 비교하거나, 검색 상위 블로그·광고성 리뷰를 그대로 옮겨 적었습니다. 답이 비슷해도 **같은 사이트를 반복 인용한 결과**일 수 있다는 점은 확인되지 않았고, 이번 주 갑자기 순위가 튀어오른 브랜드인지도 알 수 없었습니다. |
| **이 앱으로 나아지는 점** | ① **인용 출처 에코 감사**로 ‘독립 출처 교차검증’과 ‘특정 도메인 쏠림(에코 주의)’을 출처 독립성 지수(0~100)로 가르고, 원문 인용 스니펫(응답 발췌 + 인용 링크)으로 바로 확인시킵니다. ② **주간 급변 이상치 레이더**로 전주 대비 ±5위 이상 움직인 76건을 카테고리·유형·신호별로 걸러 **일시적 바이럴·캠페인 개입 의심 신호**를 표시합니다. ③ **블라인드 근거 원문 검증**으로 브랜드·서비스 이름과 AI 이름을 가린 채 근거 문장과 인용 도메인 다양성만 보고 타당한 근거를 고르게 합니다. ④ 인기 주제 10곳의 **출처 독립성 순위**와 주간 급변 이상치 요약을 제공합니다. 로딩·느린 응답·요청 실패·0건 빈 결과도 화면에 분명히 알립니다. |

### 핵심 전문 기능 — 탭 4개 (첫 화면부터 차례로)

1. **출처 에코 감사 (기본 탭·첫 화면)** — Citation Echo & Independence Audit
   - 6개 AI의 실제 원문 응답(`witness.responses`)에 붙은 **인용 링크(citations)** 를 응답별 같은 URL 중복 제거 후 **도메인 단위**로 집계합니다.
   - **출처 독립성 지수 = 100 × (1 − 최다 인용 도메인 점유율)**. 78 이상 `독립 출처 교차검증 우수`, 68~77 `일부 쏠림 — 원문 확인 권장`, 67 이하 `특정 도메인 쏠림 — 에코 주의`.
   - **도메인 분포**: 몇 번 인용됐는지·전체의 몇 %·어느 AI가 인용했는지(교차 인용 / 단독 출처) 막대와 배지로 표시.
   - **지표 4종**: 출처 독립성 지수 · 최다 인용 도메인(점유율) · **교차 인용 출처 비중**(2명 이상 AI가 함께 인용한 도메인) · **단독 AI 전용 출처**(한 AI만 인용).
   - **AI별 인용 감사**: AI마다 인용 건수·도메인 수·다른 AI와 겹친 도메인 수·최다 도메인. 한 AI가 한 사이트만 반복 인용하면 **`단일 도메인 집중`** 경고.
   - **원문 인용 스니펫**: 6개 AI 원문 응답 발췌(최대 180자)와 그 응답에 붙은 **인용 도메인·링크 제목·URL**을 카드로 제시해 원문을 직접 확인하게 합니다.
   - 이번 주(측정 주 2026-12-20) 감사 결과 — 쇼핑·오픈마켓 **88점**, 영상 스트리밍 **86점**, 호텔·숙박 **80점**, 외식 프랜차이즈 **79점**, 카페·베이커리 **77점**, 스터디카페 **76점**, 고양이 사료·간식 **76점** (이상 우수~일부 쏠림) / 신용카드 **67점**(blog.naver.com 7/21건 33.3%), 은행 **65점**(blog.naver.com 8/23건 34.8%), 커피 **64점**(blog.naver.com 8/22건 36.4%) — **에코 주의**.
   - **감사 리포트 카드 PNG(1080×1350)** 저장(Canvas API, `출처: GenRank.com · 측정 주: 2026-12-20` 표기) · 링크 복사.
   - **GenRank.com 원본 링크**: 카테고리 `https://www.genrank.com/ko-kr/c/{key}`, 질문 `https://www.genrank.com/ko-kr/q/{slug}`, 출처 순위 `https://www.genrank.com/ko-kr/sources` 를 데이터 옆에 직접 배치.
2. **주간 급변 이상치 레이더** — Weekly Anomaly Radar
   - GenRank 공식 순위의 `previous_rank`(전주 2026-12-13)와 `rank`(이번 주 2026-12-20)를 비교해 **±5위 이상 급등·급락한 브랜드 76건**(급등 65 · 급락 11, 34개 카테고리)을 60개 카테고리에서 모아 보여 줍니다.
   - **의심 신호(휴리스틱)**: **단일 AI 쏠림**(이 브랜드 언급 2건 이상 중 한 AI가 60% 이상 → 일시적 바이럴·캠페인 개입 의심, 16건) · **대폭 급변**(±10위 이상, 23건) · **전주 15위 밖 → 이번 주 상위 15위 진입**(52건) · **인용 출처 감사 가능**(원문 응답이 공개된 카테고리, 12건).
   - **필터**: 브랜드·카테고리 검색, 카테고리 선택(34곳), 신호 선택(전체/단일 AI 쏠림/대폭 변동/표본 밖 진입/감사 가능), 유형(전체/▲ 급등/▼ 급락). 결과 **0건이면 빈 상태 + `필터 초기화`**.
   - 각 행의 **브랜드 이름은 `https://www.genrank.com/ko-kr/e/{slug}`**, **카테고리 태그는 `https://www.genrank.com/ko-kr/c/{key}`** 원본 링크입니다.
   - 예: 최대 급등 청소기·로봇청소기 **한경희 HEVS-D100** 54위→12위 ▲42 · 최대 급락 **Thorne** 6위→13위 ▼7 · 단일 AI 쏠림 예: 신용카드 **삼성 iD SIMPLE** Claude 10/14건(71%).
3. **블라인드 근거 원문 검증** — Blind Evidence Verification
   - 6개 AI의 실제 근거 발췌에서 **브랜드·서비스 이름을 `브랜드A·B…`로 가리고**(괄호 안 고유명, ‘카드’ 생략형, 한글 접두+라틴 제품명, 업종 접미사 줄임형까지), 답변 순서를 섞고, **AI 이름도 숨깁니다**.
   - 답변 근거 문장과 **인용 도메인 개수·도메인 목록**만 보고 **가장 타당한 근거 하나**를 고르면, 정체(AI 이름·제공사)와 추천 브랜드(GenRank 브랜드 원본 링크)가 공개되고 **고른 답변의 인용 도메인 수가 6개 답변 평균(예: 2.3개)보다 많은지 적은지**를 비교해 줍니다. `다시 하기(순서 새로 섞기)` 지원.
4. **출처 독립성 순위 + 주간 급변 이상치 요약** — Source Independence Ranking
   - 원문 응답·인용 출처가 공개된 **인기 주제 10곳**을 출처 독립성 지수 순으로 정렬(1위 쇼핑·오픈마켓 88점 → 10위 커피 64점). 평균 지수(75.8)와 가장 독립적인 주제·가장 쏠린 주제를 요약하고 `감사 보기 →`로 이동합니다.
   - 각 행에 **GenRank 카테고리 원본 링크**와 **정적 감사 페이지**(`c/{key}/`) 링크를 함께 둡니다.
   - **주간 급변 이상치 요약**: 76건(급등 65·급락 11) · 단일 AI 쏠림 16 · ±10위 이상 대폭 변동 23 · 전주 15위 밖 진입 52 · 인용 출처 감사 가능 12, 급변이 가장 많은 카테고리를 한 화면에 보여 주고 `주간 급변 전체 보기 →`로 이동합니다.

### 완성도 — 로딩·느린 응답·빈 결과·오류 처리 (모두 실제 동작)

| 상태 | 화면 | 구현 |
|---|---|---|
| **느린 응답** | `데이터를 불러오는 중입니다...` 로딩 배너(스피너) | 응답이 **1.2초(SLOW_MS)** 넘게 걸리면 `#loadBanner` 표시, 완료되면 자동으로 숨김 |
| **타임아웃** | `응답이 너무 늦습니다 — 8초 초과로 요청을 중단했습니다` | `AbortController` + 8초(FETCH_TIMEOUT_MS) 타이머로 `fetch` 중단 |
| **요청 실패** | `데이터 요청이 실패했습니다 (네트워크 오류)` + 사유 + **다시 불러오기** | `fetch` 예외/`AbortError`/HTTP 4xx·5xx/JSON 파싱 오류(`데이터 형식이 올바르지 않습니다`)/필수 항목 누락을 각각 구분해 `#errorBanner`(role=alert)에 표시. 오류 중에는 본문을 숨기고, 버튼 클릭 시 `loadData()` 재시도 |
| **빈 결과 (주간 급변 필터)** | `조건에 맞는 급변 브랜드가 없습니다. (0건)` + **필터 초기화** | `#wowEmpty` 표시, 초기화 버튼으로 76건 복원 |
| **빈 결과 (출처 감사)** | `‘○○’ 주제는 인용 출처 감사 자료가 없습니다. (0건)` + **필터 초기화 — 감사 가능한 주제로** | 원문 응답이 공개되지 않은 50개 카테고리에서 감사 화면을 열면 표시, 초기화 시 감사 가능한 10개 주제 중 첫 주제(외식)로 이동 |
| **빈 결과 (블라인드 검증)** | `‘○○’ 주제는 블라인드 근거 검증 자료가 없습니다. (0건)` + **필터 초기화 — 감사 가능한 주제로** | `#blindEmpty` 표시, 초기화 시 감사 가능한 첫 주제로 이동 |
| **JS 실행 전** | `정적 스냅샷` — 이번 주 핵심 수치 | `index.html`에 직접 넣은 `#staticSummary`(외식 79 · 신용카드 67 · 주간 급변 76건 · 신호 16/23/52/12 · 순위 88→64)가 스크립트 없이도 보이고, 앱이 로드되면 숨김 |

### 스크린샷 (`shots/`)

| 파일 | 내용 |
|---|---|
| `01_desktop_home_audit.png` | **첫 화면(기본 탭) — 출처 에코 감사(외식 79점 · 독립 출처 교차검증 우수) + 도메인 분포 + AI별 인용 감사 + 원문 인용 스니펫** |
| `02_desktop_audit_echo_warn.png` | **출처 에코 감사 — 신용카드(67점 · 특정 도메인 쏠림 · 에코 주의) + 단일 도메인 집중 플래그** |
| `03_desktop_audit_empty.png` | **빈 결과 — 감사 자료 없는 주제(장난감) 0건 안내 + 필터 초기화 버튼** |
| `04_desktop_wow_tab.png` | **주간 급변 이상치 레이더 — 76건(급등 65·급락 11) · 신호 요약 칩 · 카테고리/신호/유형 필터** |
| `05_desktop_wow_single.png` | **신호 필터 '단일 AI 쏠림' 16건 — 배지·최다 언급 AI 표시** |
| `06_desktop_wow_empty.png` | **빈 결과 — 주간 급변 필터 0건 → 빈 상태 + 필터 초기화 버튼** |
| `07_desktop_blind_question.png` | **블라인드 근거 검증 — 브랜드·서비스명과 AI 이름을 가린 6개 답변(브랜드A·B… 하이라이트 + 인용 도메인)** |
| `08_desktop_blind_revealed.png` | **블라인드 근거 검증 — 선택 후 정체·추천 브랜드·인용 도메인 다양성 비교 공개** |
| `09_desktop_blind_empty.png` | **빈 결과 — 블라인드 검증 자료 없는 주제 0건 안내 + 필터 초기화** |
| `10_desktop_rank.png` | **출처 독립성 순위(10개 주제) + 주간 급변 이상치 요약(76건·신호별 건수·급변 카테고리)** |
| `11_card_audit.png` | **Canvas로 생성한 출처 에코 감사 리포트 PNG 원본(1080×1350)** |
| `12_desktop_png_modal.png` | PNG 미리보기 모달 |
| `13_loading_banner.png` | **느린 응답(2.6초 지연) — ‘데이터를 불러오는 중입니다...’ 로딩 배너** |
| `14_error_network.png` | **요청 실패 — 오류 배너 + 사유 + ‘다시 불러오기’ 버튼** |
| `15_error_timeout.png` | **AbortController 타임아웃(8초) — ‘응답이 너무 늦습니다’ 오류 배너** |
| `16_mobile_audit.png` / `17_mobile_wow.png` / `18_mobile_blind.png` / `19_mobile_rank.png` | 모바일 390px — 출처 감사 · 주간 급변 · 블라인드 검증 · 독립성 순위 |
| `20_static_nojs_summary.png` | **JS 비활성 상태의 정적 스냅샷(외식 79 · 신용카드 67 · 주간 급변 76건)** |
| `21_static_category_creditcards.png` | **JS 없이 여는 정적 카테고리 페이지(신용카드 67점)** |
| `22_static_question.png` | **JS 없이 여는 정적 질문 페이지(6개 AI 원문 응답·인용 출처)** |
| `test_report.json` | UI 검증 결과(통과/전체, 콘솔 에러 0 · JS 예외 0 · 로컬 요청 실패 0) — 실행 시 생성, 저장소에는 미포함(`.gitignore`) |

---

## 2. 실행 방법

빌드 도구가 없는 순수 정적 웹 앱입니다. 저장소 루트에서:

```bash
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000/ 열기
```

- 파일 구성: `index.html` · `assets/styles.css` · `assets/app.js` · `assets/og-image.png` · `data/jury_data.json` · 정적 페이지 `c/`·`q/`
- 인터넷이 없어도 동작합니다(폰트는 로컬 Noto Serif/Sans CJK KR 폴백). Google Fonts는 선택적 향상용입니다.
- 화면 구성(상단 탭 4개): **출처 감사(기본·첫 화면)** · **주간 급변** · **블라인드 검증** · **독립성 순위**
- 상단 바와 하단 푸터에 **`측정 주: 2026-12-20`**, **`출처: GenRank.com`**, 공식 순위가 아님을 항상 표시합니다.
- `?tab=audit|wow|blind|rank&cat=…` 로 딥링크할 수 있습니다.
- 앱은 ① 데이터 로드 → ② 60개 카테고리 지표 계산(`buildStats`) → ③ 필요할 때 `getEcho()` 로 출처 감사 지수 계산(캐시) → ④ `render()` 로 현재 탭 렌더링 순으로 동작합니다.
- **정적 페이지**: `python3 scripts/build_static_pages.py` 를 실행하면 `c/{key}/index.html` 60곳 · `q/{slug}/index.html` 10곳 · `sitemap.xml` · `robots.txt` · `.nojekyll` 이 생성되고 `index.html`의 `STATIC_INDEX` 색인이 갱신됩니다. 각 페이지는 JS 없이 제목·설명·순위·인용 출처·GenRank 원본 링크를 보여 줍니다.

### 시연 영상

저장소에 커밋하지 않은 `GenRank_AI_Jury_Demo.mp4`(1분 51초 · YouTube 공개 `https://youtu.be/D-Grjx3aUCY`)는 초기 버전 화면 기준입니다. 현재 v5의 출처 에코 감사·주간 급변 이상치 레이더·블라인드 근거 검증·정적 페이지 화면은 위 `shots/` 스크린샷과 배포 앱에서 확인할 수 있습니다.

### UI 자동 검증

```bash
python3 scripts/test_ui.py        # Playwright(Chromium) 필요
```

로컬 서버 3개(기본 8767 · 느린 응답 8768 · 타임아웃 8769)를 띄워 헤드리스 Chromium으로 실제 렌더링·상호작용을 검사하고 `shots/`에 스크린샷과 `test_report.json`을 남깁니다(`test_report.json`은 `.gitignore` 대상). 검증 범위:

- **정체성·표기**: 페이지 제목·히어로(쓰는 사람·여는 순간·지금까지는·이 앱은)·상단/하단 `출처: GenRank.com`·`측정 주: 2026-12-20`·공식 순위 아님 고지, 탭 4개, v5 이모지 제거(탭·본문·정적 파일), 구 버전의 표현과 탭이 화면·HTML·JS·README에 남아 있지 않음.
- **v5 디자인**: 비대칭 히어로 밴드(넓은 첫 항목 + 좁은 두 항목), AI 감사·스니펫이 3열 카드 그리드가 아닌 원장형 행 목록인지 계산 스타일로 확인.
- **v5 GenRank.com 연결**: 감사 화면의 카테고리 `/ko-kr/c/{key}`·질문 `/ko-kr/q/{slug}` 링크(주제 전환 시 교체 포함), 주간 급변 76행의 카테고리 `/c/`·브랜드 `/e/` 링크, 블라인드 카테고리·질문 링크, 독립성 순위 10행의 카테고리 링크·정적 페이지 링크.
- **v5 정적 스냅샷**: JS 비활성 컨텍스트에서 `#staticSummary`가 실제 수치(외식 79 · 신용카드 67 · 76건 · 16·23·52·12 · 급등 65·급락 11)와 함께 보이고, JS 로드 후에는 숨겨지는지.
- **v5 정적 페이지**: `c/` 60곳·`q/` 10곳·`sitemap.xml` 71 URL·`robots.txt`·`.nojekyll`·`og-image.png` 존재, 정적 카테고리(신용카드 67점·에코 주의·GenRank 링크)와 질문(6개 AI 응답·인용 출처) 페이지를 JS 없이 렌더링.
- **출처 에코 감사**: 외식 79점(도메인 12개·AI 카드 6개·원문 스니펫 6개·인용 링크 10개 이상), 신용카드 67점·단일 도메인 집중·blog.naver.com, 주제 칩 10개, 0건 빈 상태→필터 초기화, 감사 리포트 PNG(1080×1350·파일명·모달), 링크 복사.
- **주간 급변 이상치 레이더**: 76건 목록, 급등/급락 패널, 신호 칩 5개, 신호 필터(단일 AI 쏠림 16·대폭 23·표본 밖 진입 52·감사 가능 12), 유형 필터(급등 65·급락 11), 카테고리 필터(신용카드 3건·감사 가능 배지), 검색 ‘청소기’, 0건 빈 상태→필터 초기화→76건 복원, `출처 감사 보기` 이동.
- **블라인드 근거 검증**: 브랜드 가림(신한카드·삼성 iD 미노출, 브랜드A 하이라이트, 줄임형 교촌·BBQ·bhc·맘스터치 가림), AI 이름 숨김, 선택 후 정체·추천 브랜드·인용 도메인 다양성 비교 공개, 다시 하기, 0건 빈 상태→필터 초기화.
- **출처 독립성 순위**: 10개 주제·지수 내림차순(쇼핑 88 → 커피 64), 주간 급변 이상치 요약(76·16·23·52·12), `주간 급변 전체 보기`·`감사 보기` 이동, 딥링크 복원.
- **완성도**: 2.6초 지연 서버로 로딩 배너 표시/숨김, `route.abort` 네트워크 실패 → 오류 배너 → 다시 불러오기 복구, HTTP 500, JSON 파싱 오류, 12초 지연 서버로 8초 AbortController 타임아웃(8.4초 만에 오류 배너) → 다시 불러오기 복구.
- **반응형·정적 검사**: 모바일 390px 4개 화면 가로 넘침 없음, HTML/JS/JSON에 API 키 없음(수집 스크립트는 `GENRANK_API_KEY` 환경변수만 읽음), `출처: GenRank.com` 표기 유지, README API 경로 표·정적 페이지 안내.

---

## 3. 데이터 갱신 방법

### 3-1. API 키

`GENRANK_API_KEY` 환경변수로만 읽습니다. **키 값은 코드·JSON·문서 어디에도 저장하지 않습니다.**

```bash
export GENRANK_API_KEY=...

python3 scripts/fetch_genrank.py discover
python3 scripts/fetch_genrank.py fetch-cats --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-cats --start 30 --count 30
python3 scripts/fetch_genrank.py fetch-witness
python3 scripts/fetch_genrank.py build
python3 scripts/build_static_pages.py
```

### 3-2. 수집 동작

- **요청 간격 2.3초**(분당 약 26건) — 대회 개발 트랙 한도(분당 30건 · 하루 1,000건 · 월 10,000건) 안에서 429 없이 수집합니다.
- `429`/`503` 응답은 `Retry-After`만큼 기다렸다가 최대 4회 재시도합니다.
- 성공한 원본 응답은 로컬 `data/_cache/`에 캐시되어 재실행 시 해당 요청을 다시 보내지 않습니다(`.gitignore` 대상, 저장소 미포함).
- 이번 수집: 라이브 호출 **150건**(discover 3 + 카테고리 60×2=120 + 질문 10 + 질문 결과 10 + 대표 질문 교체분 7), 429·재시도 0건.

### 3-3. 사용한 GenRank API v2 경로 목록

Base URL: `https://www.genrank.com/api/v2` · 인증: `Authorization: Bearer $GENRANK_API_KEY` · 모든 요청에 `language=ko` · 요청 간격 2.3초.

| # | 메서드 · 경로 | 쿼리 | 쓰는 곳 | 화면에서 쓰는 값 |
|---|---|---|---|---|
| 1 | `GET /api/v2/categories` | `language=ko&limit=1000` | `discover`·`build` | 카테고리 60곳(key·이름·분류·질문 수·브랜드 수) |
| 2 | `GET /api/v2/models` | `language=ko` | `discover`·`build` | 6개 AI 표면(model_id·이름·제공사·가중치·수집 방식) |
| 3 | `GET /api/v2/runs` | `language=ko&weeks=6` | `discover`·`build` | 최신 주간 실행 상태·측정 주(2026-12-20)·방법론 7.2 |
| 4 | `GET /api/v2/categories/{key}/matrix` | `language=ko&limit=15` | `fetch-cats`·`build` | 카테고리×AI 4주 언급/시도(mentions/trials) → 단일 AI 쏠림 신호, 4주 언급률 |
| 5 | `GET /api/v2/categories/{key}/rankings` | `language=ko&limit=15` | `fetch-cats`·`build` | 공식 순위(rank)·전주 순위(previous_rank)·점수 → 주간 급변 ±5위 이상 76건 |
| 6 | `GET /api/v2/categories/{key}/questions` | `language=ko&limit=3` | `fetch-witness` (인기 주제 10곳) | 질문 목록(slug·text) → 대표 질문 선정 |
| 7 | `GET /api/v2/questions/{slug}/results` | `language=ko` | `fetch-witness`·`build` (질문 10곳) | 6개 AI 원문 응답 발췌(excerpt)·인용 출처(citations: domain/url/title)·추천 엔티티(entities) → 출처 에코 감사·원문 스니펫·블라인드 검증 |

- 수집 스크립트: `scripts/fetch_genrank.py` (`BASE = "https://www.genrank.com/api/v2"`, 키는 `os.environ["GENRANK_API_KEY"]`에서만 읽음).
- 그 밖에 앱 화면이 링크하는 GenRank.com 공개 페이지(데이터 아님): 카테고리 `https://www.genrank.com/ko-kr/c/{key}`, 질문 `https://www.genrank.com/ko-kr/q/{slug}`, 브랜드 `https://www.genrank.com/ko-kr/e/{slug}`, 출처 `https://www.genrank.com/ko-kr/sources`. 모두 실제로 열리는 주소임을 확인했습니다.

### 3-4. `data/jury_data.json` 구조

```
generated_at, source, attribution, week_start(2026-12-20), previous_week(2026-12-13), methodology_version(7.2),
surfaces[6]       : model_id, name, short, provider, weight, collection, web_search, group(naver|global)
latest_run        : 최신 주간 실행 상태
categories[60]    : key, short, group, name, name_en, level, parent_key, brands, questions_count
  ├ rankings[15]      : id, slug, name, rank, previous_rank, score      ← 주간 급변 레이더·브랜드 링크(/e/{slug})가 사용
  ├ matrix{surfaces, rows[15], window, total}
  │     rows[i].cells : model_id → { trials, mentions }                 ← 4주 언급/시도(단일 AI 쏠림 신호·4주 언급률)
  ├ questions[3]      : 질문 목록
  └ witness (상위 10개 카테고리만)
        question, week_start, methodology_version,
        responses[6]  : model_id, status, excerpt(≤180자), entities[], citations[{domain, title, url}]  ← 출처 감사·블라인드가 사용
        top_domains[] : GenRank 제공 상위 도메인(앱은 응답의 citations로 직접 재집계)
```

### 3-5. 지표 정의 (앱과 감사 리포트에 그대로 표기)

| 지표 | 정의 |
|---|---|
| **출처 독립성 지수** | `100 × (1 − 최다 인용 도메인 점유율)`. 화면에 실린 6개 AI 원문 응답(`witness.responses`)의 `citations`를 응답별 같은 URL 중복 제거 후 **도메인(원문 표기 그대로, 예: blog.naver.com)** 단위로 집계. 78 이상 `독립 출처 교차검증 우수`, 68~77 `일부 쏠림 — 원문 확인 권장`, 67 이하 `특정 도메인 쏠림 — 에코 주의` |
| **교차 인용 출처 비중** | 2명 이상의 AI가 함께 인용한 도메인의 인용 건수 / 전체 인용 건수 |
| **단독 AI 전용 출처** | 한 명의 AI만 인용한 인용 건수 / 전체 인용 건수 — AI마다 다른 고유 근거의 양 |
| **단일 도메인 집중** | 한 AI의 응답 안에서 최다 도메인의 인용 건수 / 그 AI의 전체 인용 건수 ≥ 100%(2건 이상) → 경고, ≥75% → `한 도메인에 집중` |
| **주간 급변** | `previous_rank − rank` (공식 순위 기준, +면 상승). `|값| ≥ 5`(+ANOM)을 급등/급락으로 표시. 전주 순위가 15위 밖이어도 `previous_rank` 값 그대로 비교 |
| **표본 밖 진입 신호** | 전주 순위 `previous_rank > 15`(비교 표본 15위 밖)였는데 이번 주 `rank ≤ 15` 로 올라온 급등 |
| **대폭 변동 신호** | `|previous_rank − rank| ≥ 10` |
| **단일 AI 쏠림 신호** | 이 브랜드를 언급한 6개 AI의 4주 언급 횟수 합(mentions)이 2건 이상이고, 최다 언급 AI 한 곳이 그 브랜드 전체 언급의 60% 이상 — 특정 AI 답변에만 등장하는 **일시적 바이럴·캠페인 개입 의심 신호** |
| **4주 언급률** | `row.total.mentions / row.total.trials` — 4주간 6개 AI가 이 카테고리 질문에 답하며 브랜드를 언급한 비율 |
| **블라인드 마스킹** | 카테고리 상위 15개 브랜드명 + 응답별 추천 엔티티명(괄호 안 고유명·‘카드’ 생략형·한글 접두+라틴 제품명의 접두·업종 접미사 줄임형 포함)을 `브랜드A·B…`로 치환. 답변 순서는 카테고리 key 기반 고정 난수 시드로 섞고, 공개 시 AI명·제공사·추천 브랜드(엔티티 상위 3)와 인용 도메인 개수를 표시 |

> 이 앱의 출처 독립성 지수·도메인 분포·주간 급변 표시는 GenRank.com이 공개한 **인용 출처(citations)**, **전주 순위(previous_rank·rank)**, **언급 횟수(mentions/trials)** 를 바탕으로 이 앱이 재계산한 분석이며, **GenRank.com의 공식 순위·공식 판정이 아닙니다**(GenRank 이용약관 제3조: 변경·재가중한 데이터를 GenRank.com의 결과인 것처럼 제시하지 않음). 화면 상·하단·감사 리포트 카드에 `출처: GenRank.com` 과 `측정 주: 2026-12-20` 을 표기하고 각 카테고리·질문을 `https://www.genrank.com/ko-kr/c/{key}` · `/q/{slug}` 로, 브랜드를 `/e/{slug}` 로 연결합니다.
>
> 출처 감사·블라인드 검증은 원문 응답(`witness`)이 공개된 **인기 주제 10곳**(외식 프랜차이즈, 영상 스트리밍, 신용카드, 쇼핑·오픈마켓, 은행, 스터디카페, 카페·베이커리, 고양이 사료·간식, 커피, 호텔·숙박)에서만 제공됩니다. 나머지 50개 카테고리는 주간 급변 레이더·정적 페이지에서 다루며, 해당 탭에서 안내 문구를 보여 줍니다. 도메인 집계는 사람이 넣은 `top_domains`를 그대로 쓰지 않고 화면에 실린 응답의 `citations`에서 직접 계산하므로, 화면에 보이는 인용 링크 수와 지수가 항상 일치합니다.

---

## 4. 검색 노출 (v5)

- `index.html`: `title`·`meta description`·`canonical`·`og:title`·`og:description`·`og:image`(`assets/og-image.png`, 1200×630)·`twitter:card`·`theme-color`.
- 정적 페이지: `c/{key}/index.html` 60곳(카테고리별 제목·설명·canonical·OG, 공식 순위 Top 15, 주간 급변, 감사 요약), `q/{slug}/index.html` 10곳(질문별 제목·설명, 6개 AI 원문 응답·인용 출처).
- `sitemap.xml`(71 URL) · `robots.txt`(전체 허용 + sitemap) · `.nojekyll` · `index.html` 하단의 정적 페이지 색인(`#staticIndex`).
- 생성기: `scripts/build_static_pages.py` — `data/jury_data.json`만 읽어 페이지를 다시 만듭니다.

---

## 5. AI 도구 사용 내역 (공모전 규정 준수)

이 작품은 아래 AI 도구의 도움을 받아 제작되었으며, 사용 범위를 투명하게 밝힙니다.

- **코딩·설계·문서 작성 보조: Anthropic Claude를 기반으로 한 Pickle AI 비서(에이전트)** — 데이터 수집 스크립트(`scripts/fetch_genrank.py`), 정적 페이지 생성기(`scripts/build_static_pages.py`), 프론트엔드(`index.html`, `assets/app.js`, `assets/styles.css`), UI 테스트 스크립트(`scripts/test_ui.py`), 이 README 작성 및 v4~v5 개편(출처 에코 감사·주간 급변 이상치 레이더·블라인드 근거 검증·출처 독립성 순위·에디토리얼 레이아웃·정적 페이지). 사람 개발자가 요구사항(컨셉·기능·디자인 톤·금지 사항)을 정하고 결과를 검토·승인했습니다.
- **데이터 자체의 출처: GenRank.com API v2** — 앱에 표시되는 AI 답변·언급 수치·인용 출처·전주 순위는 GenRank.com이 6개 AI 표면(GPT-6 Luna, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, Google AI Overviews, Naver AI Briefing, Naver AI Tab)에서 측정·공개한 것입니다. 원문 발췌와 인용 링크도 GenRank.com 응답 그대로(발췌 180자)입니다.
- **AI 생성 이미지·음성·영상: 앱 자체에는 사용하지 않음.** 감사 리포트 PNG는 전부 Canvas 2D 코드로 그린 도형과 텍스트이며, 스크린샷·`og-image.png`는 실제 앱 화면입니다. 초기 버전 시연 영상의 한국어 내레이션만 TTS로 생성했습니다.
- **외부 라이브러리: 없음.** 런타임 의존성 0(순수 HTML/CSS/JS). 테스트 도구로만 Python · Playwright(Chromium)를 사용했습니다.
- **API 키·비밀 정보**: 저장소에 포함되지 않으며, 환경변수로만 읽습니다.

---

## 6. 라이선스

- **코드 및 문서: MIT License** — [LICENSE](LICENSE) 참조.
- **데이터: © GenRank.com, 서비스 이용약관 제3조(Data License)에 따른 출처 표기 사용** — `Source: GenRank.com`. 이 저장소는 데이터베이스 서비스가 아닌 출품작 데모 목적의 스냅샷(`data/jury_data.json`)만 포함합니다.
- 브랜드 이름·상표는 각 소유자의 것이며, 이 앱은 어떤 브랜드의 추천·후원도 의미하지 않습니다.

---

## 7. 프로젝트 구조

```
genrank-ai-jury/
├── index.html                 # 단일 페이지 앱 (탭: 출처 감사[기본] / 주간 급변 / 블라인드 검증 / 독립성 순위 + 로딩·오류 배너 + 정적 스냅샷 #staticSummary + 정적 페이지 색인)
├── assets/
│   ├── styles.css             # 크림·네이비·골드 에디토리얼 테마, v5 비대칭 레이아웃, 반응형(390px~)
│   ├── app.js                 # 상태·지표 계산(buildStats/buildEcho)·렌더링·블라인드 마스킹·Canvas PNG·URL 동기화·로딩/오류 처리·GenRank 원본 링크
│   └── og-image.png           # 공유 그림 1200×630 (실제 앱 화면)
├── data/
│   ├── jury_data.json         # 60개 카테고리 × 15개 브랜드 + 상위 10개 카테고리 witness(응답·인용) (측정 주 2026-12-20)
│   └── _cache/                # (로컬 전용, .gitignore) 수집한 GenRank API 원본 응답 캐시 — 저장소 미포함
├── c/{key}/index.html         # 정적 카테고리 페이지 60곳 (공식 순위·주간 급변·감사 요약)
├── q/{slug}/index.html        # 정적 질문 페이지 10곳 (6개 AI 원문 응답·인용 출처)
├── scripts/
│   ├── fetch_genrank.py       # GenRank API v2 수집 → jury_data.json 빌드 (키는 환경변수 GENRANK_API_KEY)
│   ├── build_static_pages.py  # 정적 카테고리·질문 페이지 70곳 + sitemap·robots + index.html 색인 생성
│   └── test_ui.py             # 로컬 서버 3개 + 헤드리스 Chromium UI 검증
├── shots/                     # 테스트 스크린샷 · 감사 리포트 PNG (test_report.json은 실행 시 생성)
├── sitemap.xml · robots.txt · .nojekyll
├── README.md
└── LICENSE
```

### 테스트 요약 (2026-12-22 · v5)

- `python3 scripts/test_ui.py` → **105/105 통과**(`shots/test_report.json`), 콘솔 에러 0 · JS 예외 0 · 로컬 요청 실패 0 · 스크린샷 22장 생성
- 검증 항목: v5 이모지 제거·비대칭 레이아웃·GenRank 원본 링크(카테고리/질문/브랜드/출처)·정적 스냅샷(JS 비활성)·정적 페이지 70곳·sitemap·og-image, 출처 감사 지수·등급·도메인 분포·AI별 인용 감사·원문 인용 스니펫·PNG 카드(1080×1350), 주간 급변 76건·신호/카테고리/유형 필터(16·23·52·12 · 65·11)·0건 빈 상태, 블라인드 가림·공개·다시 하기(교촌·BBQ·bhc·맘스터치 줄임형 가림 포함), 독립성 순위 10곳·이상치 요약, 2.6초 지연 로딩 배너, 네트워크/HTTP 500/JSON 오류 배너→다시 불러오기 복구, 8초 AbortController 타임아웃(8.4초), 모바일 390px 4개 화면 가로 넘침 없음, API 키 비노출, `출처: GenRank.com`·`측정 주: 2026-12-20` 표기, README API 경로 표.
