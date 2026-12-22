# AI 출처 에코 감사관 — AI 에코 X-Ray · 도메인 레버리지 · 교차 위험

> **비교 리뷰·추천 콘텐츠를 쓰는 에디터·블로거**와 **광고·바이럴에 휘둘리지 않고 근거 원문까지 따지는 꼼꼼한 구매자**가, 콘텐츠 **발행 직전**이나 **결제 직전**에 여는 「AI 출처 에코 감사관」입니다. 질문·브랜드·도메인을 검색하면 6개 AI의 실제 인용 출처(citations)를 **에코 고리**로 이어 보고, **도메인 레버리지·도메인 제외 시뮬레이터·AI 인용 일치도(Jaccard)·교차 위험 지수**로 “이 AI 답변이 한두 사이트를 베껴 온 에코인지”를 10초 만에 감사합니다. 지금까지는 여러 AI에 같은 질문을 던져 답을 눈으로 비교하거나 검색 상위 블로그·광고성 리뷰를 그대로 옮겨 적었지만, 이 앱은 AI들이 실제로 **어느 도메인을 인용했는지**를 모아 독립 출처 교차검증인지 특정 도메인 쏠림(에코)인지 지수로 보여 주고, 결과 뒤 **다음 행동 3단계**(요약문 복사·체크리스트·원문 묶음)와 **워치리스트·새 측정 주 알림**까지 이어 줍니다.
> GenRank.com 주간 인덱스(API v2) 실데이터 기반 · **측정 주: 2026-12-20** · 출처: GenRank.com · **GenRank 개발 트랙 출품작** (참가 번호 0151)

![첫 화면 — 6개 AI가 같은 사이트를 베껴 쓰는가 + 바로 쓰는 검색 + 에코 진단](shots/01_desktop_home_audit.png)

---

## 사용한 GenRank API v2 경로 (요약)

Base `https://www.genrank.com/api/v2` · 인증 `Authorization: Bearer $GENRANK_API_KEY` · 모든 요청 `language=ko` · 요청 간격 2.3초

| # | 메서드 · 경로 | 화면에서 쓰는 값 |
|---|---|---|
| 1 | `GET /api/v2/categories` | 카테고리 60곳(key·이름·분류·질문 수·브랜드 수) |
| 2 | `GET /api/v2/models` | 6개 AI 표면(model_id·이름·제공사·수집 방식) |
| 3 | `GET /api/v2/runs` | 측정 주(2026-12-20)·전주(2026-12-13)·방법론 7.2 |
| 4 | `GET /api/v2/categories/{key}/matrix` | 6개 AI×브랜드 4주 언급/시도(mentions/trials) → 단일 AI 집중도·교차 위험 지수 |
| 5 | `GET /api/v2/categories/{key}/rankings` | 공식 순위(rank)·전주 순위(previous_rank) → 주간 급변 76건 |
| 6 | `GET /api/v2/categories/{key}/questions` | 질문 목록(slug·text) → 인기 주제 10곳 대표 질문 |
| 7 | `GET /api/v2/questions/{slug}/results` | 6개 AI 원문 발췌(excerpt)·인용 출처(citations)·추천 엔티티(entities) → 에코 고리·Jaccard·도메인 레버리지·제외 시뮬레이터·블라인드 검증 |

- 수집 스크립트: `scripts/fetch_genrank.py` (키는 `os.environ["GENRANK_API_KEY"]`에서만 읽음 — 코드·JSON·문서에 키 값 없음).
- 데이터 파일: `data/jury_data.json` (측정 주 2026-12-20, 방법론 7.2, 60개 카테고리×15개 브랜드 + 인기 주제 10곳 witness).
- 화면이 링크하는 GenRank.com 공개 페이지(데이터 아님): `/ko-kr/c/{key}`, `/ko-kr/q/{slug}`, `/ko-kr/e/{slug}`, `/ko-kr/sources`.
- 자세한 경로별 쿼리·수집 동작은 아래 **3-3** 참고.

---

## 0. v6 변경 요약 (2026-12-22)

| 항목 | v5 → v6 |
|---|---|
| **독창성** — 에코 고리 | 6개 AI(바깥)와 최다 인용 도메인 3곳(가운데)을 선으로 잇는 **에코 고리 SVG** 추가. 선 굵기 = 인용 건수 · 붉은 선 = 최다 인용 허브 · 상위 3개 허브를 한 번도 인용하지 않은 AI는 점선 테두리로 표시(외식 프랜차이즈에서 GPT-6 Luna가 연결 0) |
| **독창성·데이터의 새 쓰임** — 파생 지표 | ① **AI 인용 일치도(Jaccard)** `|A∩B|/|A∪B|` 6×6 히트맵(질문별·10개 질문 평균) ② **도메인 레버리지 점수**(인용 건수·질문 수·AI 수·영향 브랜드 수) ③ **도메인 제외 시뮬레이터**(도메인 하나를 인용에서 빼면 출처 독립성 지수가 어떻게 바뀌나) ④ **교차 위험 지수** = 100 × (0.6 × 단일 AI 집중도 + 0.4 × min(|순위 변동|/15, 1)) |
| **독창성** — 도메인 X-Ray 탭 | 10개 질문 전역의 도메인 레버리지 순위(109개 도메인 중 상위 12), 도메인 선택 시 질문별 `현재 → 제외` 독립성 변화표, 질문별 에코 허브, AI 쌍별 평균 일치도. 새 정적 도메인 페이지 `d/{domain}/` 21곳(인용 2건 이상) |
| **사용자와 문제** — 첫 화면 바로 쓰기 | 히어로를 한 줄 제목 + 한 줄 설명으로 압축하고, 첫 화면 맨 위에 **질문·브랜드·도메인 실시간 검색창**(주제 60·브랜드 900·도메인 109)과 바로 감사 주제 10곳 칩을 배치. 검색에서 브랜드를 고르면 **브랜드 에코 카드**(공식 순위·4주 언급률·단일 AI 집중도·교차 위험·6개 AI 언급 분포)가 열림. 긴 소개는 접이식 `details`로 이동 |
| **사용자와 문제** — 다시 찾아올 이유 | `localStorage` **내 워치리스트**(주제 칩 + 점수) · **새 측정 주 알림**(지난 확인 `week/generated_at`과 현재 데이터 비교 → “새 측정 주 데이터가 도착했습니다” 배지 + 확인 완료) · **신선도 표시**(측정 주 2026-12-20 · D+2 · 다음 측정 주 2026-12-27 D-5, 7일 지나면 “만료 — 새 측정 주 갱신 대기”) |
| **핵심 기능** — 다음 행동 3단계 | 감사 결과 아래 액션 패널: ① **인용 근거 요약문 복사 · 한 줄 평 복사 · X 공유**(원클릭) ② **출처 다변화 체크리스트**(주제별 4항목, `localStorage` 저장, n/4 진행률) ③ **핵심 원문 출처 묶음**(실제 인용 URL) + GenRank 카테고리·질문·출처·정적 페이지 링크 |
| **GenRank.com 연결** — 새 주 자동 갱신 | `scripts/weekly-refresh.workflow.yml`(GitHub Actions 워크플로 내용 — 아래 3-6 참고) — 매주 일요일 00:30 KST(토 15:30 UTC)에 API v2 수집 → `jury_data.json` → 정적 페이지 재생성 → main·gh-pages 푸시(저장소 시크릿 `GENRANK_API_KEY`, 없으면 건너뜀). 앱은 7일 경과 시 만료 안내를 표시 |
| **디자인** — 모바일 완성도 | 390×844에서 전 화면 가로 넘침 0(검증), 탭은 한 줄 가로 스크롤, 터치 영역 44px 이상, Jaccard·시뮬레이터 표는 패널 안 가로 스크롤, 에코 고리 SVG 반응형 |
| **검색 노출·문서** | 정적 페이지 70곳 → **91곳**(+도메인 `d/{domain}/` 21곳), `sitemap.xml` 92 URL, 질문 페이지에서 도메인 페이지로 내부 링크. 이 README 맨 위에 **API v2 경로 요약 표** 배치 |

## 1. 작품 소개

AI가 “무엇이 좋은지” 답할 때, 설령 여러 AI가 같은 브랜드를 추천해도 **그것이 서로 다른 출처에서 나온 독립적 근거인지, 같은 사이트 한두 곳을 베껴 온 에코인지**는 알 수 없었습니다. 「AI 출처 에코 감사관」은 GenRank.com이 매주 측정해 공개하는 **한국어 AI 답변 인덱스**(6개 AI × 60개 카테고리 × 867개 브랜드 + 질문별 실제 응답·인용 출처·전주 순위)를 바탕으로 **인용 출처 도메인을 X-Ray처럼 감사**합니다.

| | |
|---|---|
| **누가 여는가** | ① 비교 리뷰·추천 콘텐츠를 쓰는 **에디터·블로거** ② 광고·바이럴에 휘둘리지 않고 근거 원문까지 따지는 **꼼꼼한 구매자** ③ 브랜드 선입견 없이 근거의 힘을 검증하려는 분 |
| **언제 여는가** | ① 리뷰·추천 글을 **발행하기 직전** “이 AI 답변이 특정 커뮤니티·제휴사 한두 곳만 베껴 온 에코인지” 10초 만에 감사할 때 ② **결제하기 직전** “이 브랜드가 이번 주 갑자기 튀어오른 바이럴·캠페인은 아닌지” 점검할 때 ③ 어떤 AI의 답을 인용할지 **근거와 인용 도메인만으로** 가려 검증할 때 |
| **지금까지는** | 여러 AI에 같은 질문을 던져 답을 눈으로 비교하거나, 검색 상위 블로그·광고성 리뷰를 그대로 옮겨 적었습니다. 답이 비슷해도 **같은 사이트를 반복 인용한 결과**일 수 있다는 점은 확인되지 않았고, 이번 주 갑자기 순위가 튀어오른 브랜드인지도 알 수 없었습니다. |
| **이 앱으로 나아지는 점** | ① **에코 고리**로 6개 AI가 어느 도메인에 몰려 있는지 한눈에 보고, **출처 독립성 지수**·**도메인 제외 시뮬레이터**·**AI 인용 일치도(Jaccard)**로 쏠림을 수치로 확인합니다. ② **도메인 X-Ray**로 도메인 하나가 몇 개 질문·AI·브랜드를 흔드는지(레버리지) 계산합니다. ③ **주간 급변 × 교차 위험 지수**로 이번 주 튀어오른 브랜드에 바이럴·캠페인 신호를 붙입니다. ④ **블라인드 근거 검증**으로 이름을 가린 근거의 타당성을 훈련합니다. ⑤ 결과 아래 **다음 행동 3단계**(복사·체크리스트·원문 묶음)와 **워치리스트·새 측정 주 알림**으로 다시 찾아오게 합니다. 로딩·느린 응답·요청 실패·0건 빈 결과도 화면에 분명히 알립니다. |

### 핵심 전문 기능 — 탭 5개 (첫 화면부터 차례로)

1. **에코 진단 (기본 탭·첫 화면)** — Echo X-Ray Diagnosis
   - **빠른 검색**: 첫 화면 검색창에서 주제 60곳 · 브랜드 900개 · 도메인 109개를 실시간 검색(주제/브랜드/도메인 그룹). 주제 → 에코 진단, 도메인 → 도메인 X-Ray, 브랜드 → **브랜드 에코 카드**(공식 순위·전주 변동·4주 언급률·단일 AI 집중도·교차 위험 지수·6개 AI 언급 막대).
   - **에코 고리 SVG**: 바깥 6개 AI와 가운데 최다 인용 도메인 3곳을 인용 건수만큼 굵은 선으로 연결. `에코 허브`(2곳 이상 AI가 함께 인용) 여부와 AI별 인용 건수, 최다 도메인도 AI 1곳에서만 인용되면 “뚜렷한 에코 허브 없음”을 문장으로 함께 제시. 외식 프랜차이즈: blog.naver.com 4건(21.1%, 네이버 브리핑 2·네이버 AI탭 2) · fchamall.com 3건(AI 3곳) · energy-news.co.kr 2건(AI 2곳), GPT-6 Luna는 상위 3허브와 **연결 0**.
   - **출처 독립성 지수** = `100 × (1 − 최다 인용 도메인 점유율)`. 78 이상 `독립 출처 교차검증 우수`, 68~77 `일부 쏠림 — 원문 확인 권장`, 67 이하 `특정 도메인 쏠림 — 에코 주의`.
   - **AI 인용 일치도(Jaccard)**: 6×6 히트맵 `|A∩B| / |A∪B|`. 외식 평균 0.086 · 최고 0.33(GPT-6 Luna↔네이버 브리핑 = 네이버 브리핑↔네이버 AI탭) · 한쪽 AI 인용이 없으면 ‘—’.
   - **도메인 제외 시뮬레이터**: 상위 6개 도메인 중 하나를 빼면 독립성 지수가 어떻게 바뀌는지 재계산. 외식에서 blog.naver.com 제외 시 79 → 80(+1), 새 최다 fchamall.com 3건(20.0%).
   - **다음 행동 3단계**: ① 인용 근거 요약문 복사 · 한 줄 평 복사 · X 공유 ② 출처 다변화 체크리스트 4항목(localStorage 저장 · 0/4 → n/4) ③ 핵심 원문 출처 묶음(실제 인용 URL 3개) + GenRank 카테고리·질문·출처·정적 페이지 링크.
   - **워치리스트 버튼** · **고정 링크 복사**(`?cat=…#xray/audit/{cat}`) · **감사 리포트 카드 PNG(1080×1350)**.
   - **도메인 분포**(109개 도메인) · **AI별 인용 감사**(단일 도메인 집중 경고) · **원문 인용 스니펫**(6개 AI 발췌 + 인용 링크).
   - 이번 주(측정 주 2026-12-20) 감사 결과 — 쇼핑·오픈마켓 **88점**, 영상 스트리밍 **86점**, 호텔·숙박 **80점**, 외식 프랜차이즈 **79점**, 카페·베이커리 **77점**, 스터디카페 **76점**, 고양이 사료·간식 **76점** / 신용카드 **67점**(blog.naver.com 7/21건 33.3%), 은행 **65점**(blog.naver.com 8/23건 34.8%), 커피 **64점**(blog.naver.com 8/22건 36.4%) — **에코 주의**.
2. **도메인 X-Ray** — Domain Leverage
   - **도메인 레버리지 점수**(0~100) = `35 × 인용 건수/최대 + 25 × 질문 수/10 + 20 × AI 수/6 + 20 × 영향 브랜드 수/최대` (영향 브랜드 = 그 도메인을 인용한 응답이 추천한 서로 다른 엔티티 수).
   - 순위: **blog.naver.com 88** (인용 42건 · 9/10 질문 · AI 3/6 · 영향 브랜드 91개) → genrank.com 60(17건·8/10·3/6·70개) → fchamall.com 34 → jumpo.shop 22 → mystudycafe.com 22 → youtube.com 20 → banksalad.com 18 → rankmin.com 17 → kr.trip.com 16 → energy-news.co.kr 15 → hankyung.com 15 → m.card-gorilla.com 14.
   - **도메인 제외 시뮬레이터**: 도메인을 고르면 질문별 `현재 → 제외` 표. blog.naver.com을 빼면 은행 **65→87(+22)**, 커피 **64→86(+22)**, 카페·베이커리 77→82(+5), 신용카드 67→71(+4), 영상 스트리밍 86→89(+3), 외식 79→80(+1), 쇼핑 88→87(−1), 스터디카페 76→73(−3), 고양이 사료·간식 76→72(−4) — 영향 질문 9곳 평균 +5.4점. 판정 변화(예: ‘특정 도메인 쏠림 — 에코 주의 → 독립 출처 교차검증 우수’)도 함께 표시.
   - **질문별 에코 허브**: 10개 질문의 최다 인용 도메인 표(신용카드 blog.naver.com 7건 AI 2/6 · 은행 blog.naver.com 8건 AI 3/6 · 호텔·숙박 map.naver.com 4건 AI 1/6 · 스터디카페 mystudycafe.com 4건 AI 4/6 · 고양이 사료·간식 genrank.com 5건 AI 3/6 등).
   - **AI 간 인용 일치도 — 10개 질문 평균**: 네이버 브리핑 ↔ 네이버 AI탭 **0.368**(최대 **0.75** — 스터디카페) · 구글 AI 요약 ↔ 네이버 AI탭 0.171 · 네이버 브리핑 ↔ 구글 AI 요약 0.137 · Gemini ↔ 구글 AI 요약 0.116 · … · **GPT-6 Luna는 다른 AI와 평균 0.007**(10개 질문에서 겹친 도메인 jumpo.shop 1개뿐). 135개 AI 쌍 평균 0.069.
3. **주간 급변 + 교차 위험** — Weekly Anomaly Radar
   - GenRank 공식 순위 `previous_rank`(전주 2026-12-13) → `rank`(이번 주 2026-12-20) ±5위 이상 **76건**(급등 65 · 급락 11, 34개 카테고리). 신호: **단일 AI 쏠림** 16 · **±10위 이상** 23 · **전주 15위 밖 진입** 52 · **인용 출처 감사 가능** 12 · **교차 위험 60+** 17.
   - **교차 위험 지수** = `100 × (0.6 × 단일 AI 집중도 + 0.4 × min(|순위 변동|/15, 1))` (4주 언급 2건 이상 브랜드). 급변 76건 중 60점 이상 17건 · 전체 900개 브랜드 중 25건. TOP 8: 스팀맨 **95**(세차·디테일링 28→15 ▲13, Gemini 4/4건=100%) · 식품안전나라 76(비타민·영양제 20→14 ▲6, GPT-6 Luna 4/4) · 스타일워시 디테일링샵 75(세차 22→12 ▲10, Claude 4/5=80%) · PDFMathTranslate 73(번역 앱 18→13 ▲5, 네이버 브리핑 3/3) · 엘라비아 C3 71 · 수면밀도 71 · 무이스요가 69 · Bugaboo Fox 5 68.
   - 필터: 브랜드·카테고리 검색, 카테고리(34곳), 신호(전체/단일 AI 쏠림/대폭 변동/표본 밖 진입/감사 가능/교차 위험 60+), 유형(전체/급등/급락). 0건이면 빈 상태 + `필터 초기화`.
   - 브랜드 이름은 `https://www.genrank.com/ko-kr/e/{slug}`, 카테고리 태그는 `/ko-kr/c/{key}` 원본 링크.
4. **블라인드 근거 원문 검증** — Blind Evidence Verification
   - 6개 AI의 실제 근거 발췌에서 **브랜드·서비스 이름을 `브랜드A·B…`로 가리고**(괄호 안 고유명, ‘카드’ 생략형, 한글 접두+라틴 제품명, 업종 접미사 줄임형까지), 답변 순서를 섞고, **AI 이름도 숨깁니다**. 근거 문장과 **인용 도메인 개수·목록**만 보고 고르면 정체·추천 브랜드·인용 도메인 수(6개 평균 비교)가 공개됩니다. `다시 하기` 지원.
5. **출처 독립성 순위** — Source Independence Ranking
   - 인기 주제 10곳을 출처 독립성 지수 순으로 정렬(쇼핑 88 → 커피 64, 평균 75.8)하고 주간 급변 이상치 요약(76 · 16 · 23 · 52 · 12 · 교차 위험 17)을 함께 보여 줍니다. `주간 급변 전체 보기 →` · `도메인 X-Ray 보기 →` · `감사 보기 →`.

### 다시 찾아올 이유 — 워치리스트 · 새 측정 주 알림 · 만료 표시

- **내 워치리스트**(`localStorage sea_watch_v1`): 감사 화면의 `워치리스트에 추가` 버튼 또는 검색으로 주제를 저장하면 첫 화면에 `주제 + 점수` 칩이 생기고, 누르면 바로 그 주제의 에코 진단이 열립니다.
- **새 측정 주 알림**(`localStorage sea_seen_v1`): 마지막으로 확인한 측정 주(`week`)와 데이터 생성 시각(`generated_at`)을 저장해 두고, 다음 방문 때 현재 `jury_data.json`과 다르면 첫 화면에 **“새 측정 주 데이터가 도착했습니다 — 지난 확인 2026-12-13 → 현재 2026-12-20 · 워치리스트 n곳을 다시 측정했습니다”** 배지와 `확인 완료` 버튼을 보여 줍니다.
- **신선도·만료 표시**: `측정 주 2026-12-20 · 데이터 경과 D+2 · 다음 측정 주 2026-12-27 예정(D-5) · 자동 갱신 GitHub Actions 매주 일요일 00:30 KST`. 측정 주에서 7일이 지나면 **“만료 — 새 측정 주 갱신 대기”**로 바뀝니다.
- **체크리스트 저장**(`localStorage sea_check_v1`): 주제별 체크 상태가 유지되어 다음 방문 때 이어서 확인할 수 있습니다.
- **고정 링크**: `?tab=domain&d=blog.naver.com#xray/domain/blog.naver.com`, `?cat=services-financial-creditcards#xray/audit/services-financial-creditcards` 형태로 탭·주제·도메인이 URL에 고정됩니다.

### 완성도 — 로딩·느린 응답·빈 결과·오류 처리 (모두 실제 동작)

| 상태 | 화면 | 구현 |
|---|---|---|
| **느린 응답** | `데이터를 불러오는 중입니다...` 로딩 배너(스피너) | 응답이 **1.2초(SLOW_MS)** 넘게 걸리면 `#loadBanner` 표시, 완료되면 자동으로 숨김 |
| **타임아웃** | `응답이 너무 늦습니다 — 8초 초과로 요청을 중단했습니다` | `AbortController` + 8초(FETCH_TIMEOUT_MS) 타이머로 `fetch` 중단 |
| **요청 실패** | `데이터 요청이 실패했습니다 (네트워크 오류)` + 사유 + **다시 불러오기** | `fetch` 예외/`AbortError`/HTTP 4xx·5xx/JSON 파싱 오류/필수 항목 누락을 각각 구분해 `#errorBanner`(role=alert)에 표시. 오류 중에는 본문을 숨기고, 버튼 클릭 시 `loadData()` 재시도 |
| **빈 결과 (주간 급변 필터)** | `조건에 맞는 급변 브랜드가 없습니다. (0건)` + **필터 초기화** | `#wowEmpty` 표시, 초기화 버튼으로 76건 복원 |
| **빈 결과 (에코 진단)** | `‘○○’ 주제는 인용 출처 감사 자료가 없습니다. (0건)` + **필터 초기화 — 감사 가능한 주제로** | 원문 응답이 공개되지 않은 50개 카테고리에서 열면 표시, 초기화 시 감사 가능한 10개 주제 중 첫 주제(외식)로 이동 |
| **빈 결과 (블라인드 검증)** | `‘○○’ 주제는 블라인드 근거 검증 자료가 없습니다. (0건)` + **필터 초기화** | `#blindEmpty` 표시 |
| **검색 결과 0건** | `‘…’와 일치하는 주제·브랜드·도메인이 없습니다` + 인기 주제 10곳 안내 | `#quickResults`에 안내 문구 표시 |
| **JS 실행 전** | `정적 스냅샷` — 이번 주 핵심 수치 | `index.html`에 직접 넣은 `#staticSummary`(외식 79 · 신용카드 67 · 도메인 레버리지 1위 blog.naver.com 42건·9/10 질문·AI 3/6·브랜드 91개, 레버리지 88 · 제외 시 은행 65→87·커피 64→86 · Jaccard 네이버 브리핑↔네이버 AI탭 0.368 · 교차 위험 1위 스팀맨 95 · 급변 76건)이 스크립트 없이도 보이고, 앱이 로드되면 숨김 |

### 모바일 완성도 (390×844 · Chromium 실측)

- 5개 탭 모두 **가로 넘침 0**(에코 진단·도메인 X-Ray·주간 급변·블라인드·독립성 순위), `document.documentElement.scrollWidth === 390`.
- 상단 탭은 한 줄 **가로 스크롤 스트립**(탭 높이 44px 이상), 첫 화면 검색창·찾기 버튼 46px, 워치 칩·시뮬레이터 칩·체크리스트 항목 44~48px.
- 에코 고리 SVG는 뷰포트 폭에 맞춰 축소(라벨·선 유지), Jaccard 히트맵과 도메인 제외 시뮬레이터 표는 **패널 안에서만 가로 스크롤**되어 페이지 넘침이 없습니다.

### 스크린샷 (`shots/` — `scripts/test_ui.py`가 실행 시 생성)

| 파일 | 내용 |
|---|---|
| `01_desktop_home_audit.png` | **첫 화면 — 한 줄 소개 + 질문·브랜드·도메인 빠른 검색 + 바로 감사 주제 + 워치리스트 + 신선도 + 에코 진단 전체** |
| `02_desktop_echo_ring.png` | **에코 고리 SVG — 6개 AI·허브 3곳·연결 7개·격리 AI(GPT-6 Luna)·에코 허브 문장** |
| `03_desktop_jaccard.png` | **AI 인용 일치도(Jaccard) 6×6 히트맵 — 평균 0.086 · 최고 0.33** |
| `04_desktop_sim.png` | **도메인 제외 시뮬레이터 — blog.naver.com 제외 79 → 80(+1)** |
| `05_desktop_action.png` | **다음 행동 3단계 — 요약문·한 줄 평 복사, X 공유, 체크리스트 4항목, 원문 출처 묶음** |
| `06_desktop_audit_echo_warn.png` | **신용카드(67점 · 특정 도메인 쏠림 · 에코 주의)** |
| `07_desktop_audit_empty.png` | **빈 결과 — 감사 자료 없는 주제 0건 안내 + 필터 초기화** |
| `08_desktop_quicksearch_brandcard.png` | **빠른 검색 → 브랜드 에코 카드(삼성 iD SIMPLE — 14위·71%·교차 위험 59)** |
| `09_desktop_watchlist_newweek.png` | **워치리스트 2곳 + 새 측정 주 도착 배지(지난 확인 2026-12-13 → 현재 2026-12-20)** |
| `10_desktop_domain_xray.png` | **도메인 X-Ray — 레버리지 순위(blog.naver.com 88 →) + 도메인 제외 시뮬레이터(65→87·64→86) + 질문별 에코 허브** |
| `11_desktop_domain_pairs.png` | **도메인 X-Ray — AI 간 인용 일치도 10개 질문 평균(네이버 브리핑↔네이버 AI탭 0.368) · GPT-6 Luna 0.007** |
| `12_desktop_wow_risk.png` | **교차 위험 지수 TOP 8 — 스팀맨 95 · 식품안전나라 76 · 스타일워시 75** |
| `13_desktop_wow_tab.png` | **주간 급변 이상치 레이더 — 76건(급등 65·급락 11) · 신호 칩 6개 · 필터** |
| `14_desktop_wow_single.png` | **신호 필터 ‘단일 AI 쏠림’ 16건** |
| `15_desktop_wow_empty.png` | **빈 결과 — 주간 급변 필터 0건 → 빈 상태 + 필터 초기화** |
| `16_desktop_blind_question.png` | **블라인드 근거 검증 — 브랜드·서비스명과 AI 이름을 가린 6개 답변** |
| `17_desktop_blind_revealed.png` | **블라인드 근거 검증 — 선택 후 정체·추천 브랜드·인용 도메인 다양성 공개** |
| `18_desktop_blind_empty.png` | **빈 결과 — 블라인드 검증 자료 없는 주제 0건** |
| `19_desktop_rank.png` | **출처 독립성 순위 10곳 + 주간 급변 이상치 요약** |
| `20_card_audit.png` | **Canvas로 생성한 감사 리포트 PNG 원본(1080×1350)** |
| `21_desktop_png_modal.png` | PNG 미리보기 모달 |
| `22_loading_banner.png` | **느린 응답(2.6초 지연) — 로딩 배너** |
| `23_error_network.png` | **요청 실패 — 오류 배너 + 사유 + 다시 불러오기** |
| `24_error_timeout.png` | **AbortController 타임아웃(8초) — ‘응답이 너무 늦습니다’** |
| `25_mobile_quicksearch.png` | 모바일 390 — 첫 화면(빠른 검색 + 바로 감사 + 워치리스트) |
| `26_mobile_audit.png` | 모바일 390 — 에코 진단(에코 고리·지표·Jaccard·시뮬레이터·액션 패널) |
| `27_mobile_domain.png` | 모바일 390 — 도메인 X-Ray(레버리지·시뮬레이터 표 가로 스크롤) |
| `28_mobile_wow.png` | 모바일 390 — 주간 급변·교차 위험 |
| `29_mobile_blind.png` | 모바일 390 — 블라인드 검증 |
| `30_mobile_rank.png` | 모바일 390 — 독립성 순위 |
| `31_static_nojs_summary.png` | **JS 비활성 상태의 정적 스냅샷(외식 79·신용카드 67·레버리지 88·0.368·스팀맨 95)** |
| `32_static_category_creditcards.png` | **JS 없이 여는 정적 카테고리 페이지(신용카드 67점)** |
| `33_static_question.png` | **JS 없이 여는 정적 질문 페이지(6개 AI 원문 응답·인용 출처·도메인 링크)** |
| `34_static_domain_blognaver.png` | **JS 없이 여는 정적 도메인 X-Ray 페이지(blog.naver.com — 인용 42건·9/10 질문·레버리지 88·은행 65 → 87)** |
| `test_report.json` | UI 검증 결과(통과/전체, 콘솔 에러 0 · JS 예외 0 · 로컬 요청 실패 0) — 실행 시 생성, 저장소에는 미포함(`.gitignore`) |

---

## 2. 실행 방법

빌드 도구가 없는 순수 정적 웹 앱입니다. 저장소 루트에서:

```bash
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000/ 열기
```

- 파일 구성: `index.html` · `assets/styles.css` · `assets/app.js` · `assets/og-image.png` · `data/jury_data.json` · 정적 페이지 `c/`·`q/`·`d/`
- 인터넷이 없어도 동작합니다(폰트는 로컬 Noto Serif/Sans CJK KR 폴백). Google Fonts는 선택적 향상용입니다.
- 화면 구성(상단 탭 5개): **에코 진단(기본·첫 화면)** · **도메인 X-Ray** · **주간 급변** · **블라인드 검증** · **독립성 순위**
- 상단 바와 하단 푸터에 **`측정 주: 2026-12-20`**, **`출처: GenRank.com`**, 공식 순위가 아님을 항상 표시합니다.
- `?tab=audit|domain|wow|blind|rank&cat=…&d=…` + 해시 `#xray/{tab}/{cat}` · `#xray/domain/{domain}` 로 딥링크할 수 있습니다.
- 앱은 ① 데이터 로드 → ② 60개 카테고리 지표 계산(`buildStats`, 교차 위험 포함) → ③ 필요할 때 `getEcho()`(출처 감사·Jaccard)·`domainLeverage()`(도메인 레버리지)·`aiPairStats()`(전역 일치도) 계산 → ④ `render()` 로 현재 탭 렌더링 순으로 동작합니다.
- **정적 페이지**: `python3 scripts/build_static_pages.py` 를 실행하면 `c/{key}/index.html` 60곳 · `q/{slug}/index.html` 10곳 · `d/{domain}/index.html` 21곳 · `sitemap.xml` · `robots.txt` · `.nojekyll` 이 생성되고 `index.html`의 `STATIC_INDEX` 색인이 갱신됩니다. 각 페이지는 JS 없이 제목·설명·순위·인용 출처·GenRank 원본 링크를 보여 줍니다.
- `localStorage` 키: `sea_watch_v1`(워치리스트) · `sea_seen_v1`(마지막 확인 측정 주) · `sea_check_v1`(체크리스트).

### 시연 영상

저장소에 커밋하지 않은 `GenRank_AI_Jury_Demo.mp4`(1분 51초 · YouTube 공개 `https://youtu.be/D-Grjx3aUCY`)는 초기 버전 화면 기준입니다. 현재 v6의 에코 고리·Jaccard·도메인 X-Ray·교차 위험·다음 행동 3단계 화면은 위 `shots/` 스크린샷과 배포 앱에서 확인할 수 있습니다.

### UI 자동 검증

```bash
python3 scripts/test_ui.py        # Playwright(Chromium) 필요
```

로컬 서버 3개(기본 8767 · 느린 응답 8768 · 타임아웃 8769)를 띄워 헤드리스 Chromium으로 실제 렌더링·상호작용을 검사하고 `shots/`에 스크린샷과 `test_report.json`을 남깁니다(`test_report.json`은 `.gitignore` 대상). 검증 범위:

- **정체성·표기**: 페이지 제목·히어로 한 줄 소개·상단/하단 `출처: GenRank.com`·`측정 주: 2026-12-20`·공식 순위 아님 고지, 탭 5개, v5 이모지 제거 유지, 구 버전 표현 제거.
- **v6 첫 화면·검색**: 첫 화면 빠른 검색창(`#quickSearch`)·바로 감사 주제 10칩(`#auditPicker`)·워치리스트 스트립·신선도(D+2, 다음 측정 주 2026-12-27 D-5), 주제 검색 → 에코 진단 이동, 브랜드 검색(맘스터치) → 브랜드 에코 카드(순위·단일 AI 집중도·교차 위험·6개 AI 막대), 도메인 검색(blog.naver.com) → 도메인 X-Ray 이동, 0건 안내.
- **에코 진단**: 외식 79점, 에코 고리 SVG(허브 3곳·경로 7개·`GPT-6 Luna` 연결 0), Jaccard 히트맵(평균 0.086, 0.33 셀), 도메인 제외 시뮬레이터(blog.naver.com 79→80, 칩 전환), 다음 행동 3단계(요약문 복사·한 줄 평 복사·X 공유 링크·체크리스트 4항목·localStorage 저장·진행률), 도메인 분포·AI별 인용 감사·원문 인용 스니펫, 신용카드 67점(67→71), 0건 빈 상태→필터 초기화, PNG 1080×1350·모달, 고정 링크 복사(`#xray/audit/…`).
- **도메인 X-Ray**: 레버리지 순위 12행(1위 blog.naver.com 88 · 42건 · 9/10 질문 · AI 3/6 · 브랜드 91개), 도메인 선택(`genrank.com`) → 시뮬레이터 갱신(17건·8/10 질문), blog.naver.com 제외 표(은행 65→87 +22 · 커피 64→86 +22 · 고양이 76→72 −4 · 평균 +5.4), 질문별 에코 허브 10행, AI 쌍 평균 표(네이버 브리핑↔네이버 AI탭 0.368, GPT-6 Luna 0.007), 레버리지 행 클릭 → 시뮬레이터 전환.
- **주간 급변·교차 위험**: 76건 목록, 교차 위험 TOP 8(스팀맨 95·식품안전나라 76·스타일워시 75), 신호 칩 6개, 교차 위험 60+ 필터 17건, 단일 AI 쏠림 16·대폭 23·표본 밖 진입 52·감사 가능 12, 유형 필터(급등 65·급락 11), 카테고리 필터(신용카드 3건), 검색 ‘청소기’, 0건 빈 상태→필터 초기화→76건 복원, `출처 감사 보기` 이동, 교차 위험 배지(교차 위험 95 등).
- **블라인드 근거 검증**: 브랜드 가림(신한카드·삼성 iD 미노출, 브랜드A 하이라이트, 줄임형 교촌·BBQ·bhc·맘스터치 가림), AI 이름 숨김, 선택 후 정체·추천 브랜드·인용 도메인 다양성 비교 공개, 다시 하기, 0건 빈 상태→필터 초기화.
- **출처 독립성 순위**: 10개 주제·지수 내림차순(쇼핑 88 → 커피 64), 주간 급변 이상치 요약(76·16·23·52·12·17), `주간 급변 전체 보기`·`도메인 X-Ray 보기`·`감사 보기` 이동, 딥링크 복원.
- **워치리스트·새 측정 주**: 워치리스트 추가 → localStorage 저장·칩 표시, 이전 측정 주를 ‘확인함’으로 시뮬레이션한 뒤 새로고침 → `#newWeekBadge` 표시 → `확인 완료` → 저장·배지 사라짐.
- **완성도**: 2.6초 지연 서버로 로딩 배너 표시/숨김, `route.abort` 네트워크 실패 → 오류 배너 → 다시 불러오기 복구, HTTP 500, JSON 파싱 오류, 12초 지연 서버로 8초 AbortController 타임아웃 → 다시 불러오기 복구.
- **반응형·정적 검사**: 모바일 390×844 5개 화면 가로 넘침 0, 터치 영역 44px 이상(주요 컨트롤), HTML/JS/JSON에 API 키 없음, `출처: GenRank.com` 표기 유지, README 상단 API 경로 표, 정적 페이지 91곳(c 60·q 10·d 21)·sitemap 92 URL, 정적 도메인 페이지 렌더링, GitHub Actions 워크플로 파일.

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
| 4 | `GET /api/v2/categories/{key}/matrix` | `language=ko&limit=15` | `fetch-cats`·`build` | 카테고리×AI 4주 언급/시도(mentions/trials) → 단일 AI 집중도·교차 위험 지수·4주 언급률 |
| 5 | `GET /api/v2/categories/{key}/rankings` | `language=ko&limit=15` | `fetch-cats`·`build` | 공식 순위(rank)·전주 순위(previous_rank)·점수 → 주간 급변 ±5위 이상 76건·교차 위험 |
| 6 | `GET /api/v2/categories/{key}/questions` | `language=ko&limit=3` | `fetch-witness` (인기 주제 10곳) | 질문 목록(slug·text) → 대표 질문 선정 |
| 7 | `GET /api/v2/questions/{slug}/results` | `language=ko` | `fetch-witness`·`build` (질문 10곳) | 6개 AI 원문 응답 발췌(excerpt)·인용 출처(citations: domain/url/title)·추천 엔티티(entities) → 에코 고리·Jaccard·도메인 레버리지·제외 시뮬레이터·원문 스니펫·블라인드 검증 |

- 수집 스크립트: `scripts/fetch_genrank.py` (`BASE = "https://www.genrank.com/api/v2"`, 키는 `os.environ["GENRANK_API_KEY"]`에서만 읽음).
- 그 밖에 앱 화면이 링크하는 GenRank.com 공개 페이지(데이터 아님): 카테고리 `https://www.genrank.com/ko-kr/c/{key}`, 질문 `https://www.genrank.com/ko-kr/q/{slug}`, 브랜드 `https://www.genrank.com/ko-kr/e/{slug}`, 출처 `https://www.genrank.com/ko-kr/sources`. 모두 실제로 열리는 주소임을 확인했습니다.

### 3-4. `data/jury_data.json` 구조

```
generated_at, source, attribution, week_start(2026-12-20), previous_week(2026-12-13), methodology_version(7.2),
surfaces[6]       : model_id, name, short, provider, weight, collection, web_search, group(naver|global)
latest_run        : 최신 주간 실행 상태
categories[60]    : key, short, group, name, name_en, level, parent_key, brands, questions_count
  ├ rankings[15]      : id, slug, name, rank, previous_rank, score      ← 주간 급변·교차 위험·브랜드 링크(/e/{slug})
  ├ matrix{surfaces, rows[15], window, total}
  │     rows[i].cells : model_id → { trials, mentions }                 ← 4주 언급/시도(단일 AI 집중도·교차 위험·4주 언급률)
  ├ questions[3]      : 질문 목록
  └ witness (상위 10개 카테고리만)
        question, week_start, methodology_version,
        responses[6]  : model_id, status, excerpt(≤180자), entities[], citations[{domain, title, url}]  ← 에코 고리·Jaccard·레버리지·블라인드
        top_domains[] : GenRank 제공 상위 도메인(앱은 응답의 citations로 직접 재집계)
```

### 3-5. 지표 정의 (앱과 감사 리포트에 그대로 표기)

| 지표 | 정의 |
|---|---|
| **출처 독립성 지수** | `100 × (1 − 최다 인용 도메인 점유율)`. 6개 AI 원문 응답(`witness.responses`)의 `citations`를 응답별 같은 URL 중복 제거 후 도메인(원문 표기 그대로, 예: blog.naver.com) 단위로 집계. 78 이상 `독립 출처 교차검증 우수`, 68~77 `일부 쏠림 — 원문 확인 권장`, 67 이하 `특정 도메인 쏠림 — 에코 주의` |
| **교차 인용 출처 비중** | 2명 이상의 AI가 함께 인용한 도메인의 인용 건수 / 전체 인용 건수 |
| **단독 AI 전용 출처** | 한 명의 AI만 인용한 인용 건수 / 전체 인용 건수 |
| **단일 도메인 집중** | 한 AI의 응답 안에서 최다 도메인의 인용 건수 / 그 AI의 전체 인용 건수 ≥ 100%(2건 이상) → 경고, ≥75% → `한 도메인에 집중` |
| **에코 고리 · 에코 허브** | 질문별로 6개 AI(바깥)와 최다 인용 도메인 3곳(가운데)을 인용 건수만큼 굵은 선으로 연결한 SVG. 선 굵기 = 1.4 + 1.7×인용 건수(최대 8.5) · 상위 3개 허브를 한 번도 인용하지 않은 AI는 점선 테두리 · AI 2곳 이상이 함께 인용한 최다 도메인을 `에코 허브`로 문장 표기 |
| **AI 인용 일치도 (Jaccard)** | 두 AI가 인용한 도메인 집합 A, B에 대해 `|A∩B| / |A∪B|` (1 = 같은 도메인만, 0 = 겹침 없음). 한쪽 AI에 인용 출처가 없는 쌍은 제외. 질문별 평균 = 비교 가능한 AI 쌍의 산술 평균, 전역 평균 = 질문별 Jaccard를 10개 질문에 대해 평균 |
| **도메인 레버리지 점수** | `35 × 인용 건수/최대 + 25 × 인용된 질문 수/10 + 20 × 인용한 AI 수/6 + 20 × 영향 브랜드 수/최대` (0~100). 영향 브랜드 = 그 도메인을 인용한 응답의 `entities` 이름 중 서로 다른 것의 수 |
| **도메인 제외 시뮬레이터** | 질문의 인용에서 선택한 도메인의 인용 건수를 뺀 뒤 `100 × (1 − 남은 인용 중 최다 도메인 점유율)`로 다시 계산. `현재 → 제외` 변화와 판정 변화를 표시(공식 판정 아님) |
| **주간 급변** | `previous_rank − rank` (공식 순위 기준, +면 상승). `|값| ≥ 5`(+ANOM)을 급등/급락으로 표시. 전주 순위가 15위 밖이어도 `previous_rank` 값 그대로 비교 |
| **표본 밖 진입 신호** | 전주 순위 `previous_rank > 15`였는데 이번 주 `rank ≤ 15`로 올라온 급등 |
| **대폭 변동 신호** | `|previous_rank − rank| ≥ 10` |
| **단일 AI 쏠림 신호** | 이 브랜드를 언급한 6개 AI의 4주 언급 횟수 합(mentions)이 2건 이상이고, 최다 언급 AI 한 곳이 그 브랜드 전체 언급의 60% 이상 |
| **교차 위험 지수** | `100 × (0.6 × 단일 AI 집중도 + 0.4 × min(|previous_rank − rank|/15, 1))` — 4주 언급 2건 이상·전주 순위가 있는 브랜드. 60 이상을 ‘높음’으로 표시. 단일 AI 집중도 = 최다 언급 AI의 mentions / 6개 AI mentions 합 |
| **4주 언급률** | `row.total.mentions / row.total.trials` — 4주간 6개 AI가 이 카테고리 질문에 답하며 브랜드를 언급한 비율 |
| **브랜드 에코 카드** | 빠른 검색에서 브랜드를 고르면 공식 순위·전주 변동·4주 언급률·단일 AI 집중도·교차 위험 지수·6개 AI mentions 막대·GenRank 브랜드/카테고리 원본 링크를 표시 |
| **블라인드 마스킹** | 카테고리 상위 15개 브랜드명 + 응답별 추천 엔티티명(괄호 안 고유명·‘카드’ 생략형·한글 접두+라틴 제품명의 접두·업종 접미사 줄임형 포함)을 `브랜드A·B…`로 치환. 답변 순서는 카테고리 key 기반 고정 난수 시드로 섞고, 공개 시 AI명·제공사·추천 브랜드(엔티티 상위 3)와 인용 도메인 개수를 표시 |

> 이 앱의 출처 독립성 지수·에코 고리·Jaccard·레버리지·제외 효과·교차 위험·주간 급변 표시는 GenRank.com이 공개한 **인용 출처(citations)**, **전주 순위(previous_rank·rank)**, **언급 횟수(mentions/trials)**, **추천 엔티티(entities)** 를 바탕으로 이 앱이 재계산한 분석이며, **GenRank.com의 공식 순위·공식 판정이 아닙니다**(GenRank 이용약관 제3조: 변경·재가중한 데이터를 GenRank.com의 결과인 것처럼 제시하지 않음). 화면 상·하단·감사 리포트 카드·정적 페이지에 `출처: GenRank.com` 과 `측정 주: 2026-12-20` 을 표기하고 각 카테고리·질문을 `https://www.genrank.com/ko-kr/c/{key}` · `/q/{slug}` 로, 브랜드를 `/e/{slug}` 로 연결합니다.
>
> 에코 진단·도메인 X-Ray·블라인드 검증은 원문 응답(`witness`)이 공개된 **인기 주제 10곳**(외식 프랜차이즈, 영상 스트리밍, 신용카드, 쇼핑·오픈마켓, 은행, 스터디카페, 카페·베이커리, 고양이 사료·간식, 커피, 호텔·숙박)에서만 제공됩니다. 나머지 50개 카테고리는 주간 급변 레이더·정적 페이지에서 다루며, 해당 탭에서 안내 문구를 보여 줍니다.

### 3-6. 주간 자동 갱신 (GitHub Actions)

- 워크플로 파일: `scripts/weekly-refresh.workflow.yml` — `schedule: cron '30 15 * * 6'` = **매주 일요일 00:30 KST**(GenRank 측정 주가 바뀌는 시점), `workflow_dispatch` 수동 실행 가능.
- 이 저장소의 GitHub App 연결(Pickle)에는 `workflows` 권한이 없어 `.github/workflows/`에 직접 푸시할 수 없습니다. GitHub 웹에서 `.github/workflows/weekly-refresh.yml`로 같은 내용을 복사해 두면 아래 단계가 매주 자동으로 돕니다. (복사 전에도 앱의 만료 안내·워치리스트 새 측정 주 배지는 그대로 동작합니다.)
- 단계: `actions/checkout` → Python 3.12 → `GENRANK_API_KEY` 시크릿으로 `fetch_genrank.py`의 `discover → fetch-cats ×2 → fetch-witness → build` → `build_static_pages.py` → 변경 시 `data/jury_data.json · index.html · c/ · q/ · d/ · sitemap.xml · robots.txt`를 커밋해 **main과 gh-pages에 푸시**.
- 시크릿이 없으면 수집을 건너뛰고 아무것도 바꾸지 않습니다. 그동안 앱은 측정 주에서 7일이 지나면 `만료 — 새 측정 주 갱신 대기`를 표시하고, 다음 주 데이터가 파일에 반영되면 `새 측정 주 데이터가 도착했습니다` 워치리스트 배지가 뜹니다.

---

## 4. 검색 노출 (v6)

- `index.html`: `title`·`meta description`·`canonical`·`og:title`·`og:description`·`og:image`(`assets/og-image.png`, 1200×630)·`twitter:card`·`theme-color`.
- 정적 페이지 **91곳**: `c/{key}/index.html` 60곳(카테고리별 제목·설명·canonical·OG, 공식 순위 Top 15, 주간 급변, 감사 요약), `q/{slug}/index.html` 10곳(질문별 제목·설명, 6개 AI 원문 응답·인용 출처·도메인 페이지 링크), `d/{domain}/index.html` **21곳**(인용 2건 이상 도메인 — 도메인 레버리지, 제외 시 독립성 변화표, 인용한 AI, 질문 링크).
- `sitemap.xml`(92 URL) · `robots.txt`(전체 허용 + sitemap) · `.nojekyll` · `index.html` 하단의 정적 페이지 색인(`#staticIndex` — 인기 주제 10 · 질문 10 · 도메인 21 · 전체 카테고리 60).
- 생성기: `scripts/build_static_pages.py` — `data/jury_data.json`만 읽어 페이지를 다시 만듭니다.

## 5. AI 도구 사용 내역 (공모전 규정 준수)

이 작품은 아래 AI 도구의 도움을 받아 제작되었으며, 사용 범위를 투명하게 밝힙니다.

- **코딩·설계·문서 작성 보조: Anthropic Claude를 기반으로 한 Pickle AI 비서(에이전트)** — 데이터 수집 스크립트(`scripts/fetch_genrank.py`), 정적 페이지 생성기(`scripts/build_static_pages.py`), 프론트엔드(`index.html`, `assets/app.js`, `assets/styles.css`), UI 테스트 스크립트(`scripts/test_ui.py`), GitHub Actions 워크플로, 이 README 작성 및 v4~v6 개편(에코 고리·AI 인용 일치도·도메인 레버리지·도메인 제외 시뮬레이터·교차 위험 지수·빠른 검색·브랜드 에코 카드·워치리스트·다음 행동 3단계·정적 도메인 페이지). 사람 개발자가 요구사항(컨셉·기능·디자인 톤·금지 사항)을 정하고 결과를 검토·승인했습니다.
- **데이터 자체의 출처: GenRank.com API v2** — 앱에 표시되는 AI 답변·언급 수치·인용 출처·전주 순위는 GenRank.com이 6개 AI 표면(GPT-6 Luna, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, Google AI Overviews, Naver AI Briefing, Naver AI Tab)에서 측정·공개한 것입니다. 원문 발췌와 인용 링크도 GenRank.com 응답 그대로(발췌 180자)입니다.
- **AI 생성 이미지·음성·영상: 앱 자체에는 사용하지 않음.** 감사 리포트 PNG는 전부 Canvas 2D 코드로 그린 도형과 텍스트이며, 스크린샷·`og-image.png`는 실제 앱 화면입니다. 초기 버전 시연 영상의 한국어 내레이션만 TTS로 생성했습니다.
- **외부 라이브러리: 없음.** 런타임 의존성 0(순수 HTML/CSS/JS). 테스트 도구로만 Python · Playwright(Chromium)를 사용했습니다.
- **API 키·비밀 정보**: 저장소에 포함되지 않으며, 환경변수(`GENRANK_API_KEY`)로만 읽습니다.

---

## 6. 라이선스

- **코드 및 문서: MIT License** — [LICENSE](LICENSE) 참조.
- **데이터: © GenRank.com, 서비스 이용약관 제3조(Data License)에 따른 출처 표기 사용** — `Source: GenRank.com`. 이 저장소는 데이터베이스 서비스가 아닌 출품작 데모 목적의 스냅샷(`data/jury_data.json`)만 포함합니다.
- 브랜드 이름·상표는 각 소유자의 것이며, 이 앱은 어떤 브랜드의 추천·후원도 의미하지 않습니다.

---

## 7. 프로젝트 구조

```
genrank-ai-jury/
├── index.html                 # 단일 페이지 앱 (탭: 에코 진단[기본] / 도메인 X-Ray / 주간 급변 / 블라인드 검증 / 독립성 순위 + 빠른 검색 + 워치리스트 + 로딩·오류 배너 + 정적 스냅샷 #staticSummary + 정적 페이지 색인)
├── assets/
│   ├── styles.css             # 크림·네이비·골드 에디토리얼 테마, 에코 고리·Jaccard·시뮬레이터·액션 패널, 반응형(390px~)
│   ├── app.js                 # 상태·지표 계산(buildStats/buildEcho/domainLeverage/aiPairStats/exclusionFor)·에코 고리 SVG·Jaccard·빠른 검색·워치리스트·Canvas PNG·URL/해시 동기화·로딩/오류 처리
│   └── og-image.png           # 공유 그림 1200×630 (실제 앱 화면)
├── data/
│   ├── jury_data.json         # 60개 카테고리 × 15개 브랜드 + 상위 10개 카테고리 witness(응답·인용) (측정 주 2026-12-20)
│   └── _cache/                # (로컬 전용, .gitignore) 수집한 GenRank API 원본 응답 캐시 — 저장소 미포함
├── c/{key}/index.html         # 정적 카테고리 페이지 60곳 (공식 순위·주간 급변·감사 요약)
├── q/{slug}/index.html        # 정적 질문 페이지 10곳 (6개 AI 원문 응답·인용 출처·도메인 링크)
├── d/{domain}/index.html      # 정적 도메인 X-Ray 페이지 21곳 (레버리지·제외 시뮬레이션·질문 링크)
├── scripts/
│   ├── fetch_genrank.py       # GenRank API v2 수집 → jury_data.json 빌드 (키는 환경변수 GENRANK_API_KEY)
│   ├── build_static_pages.py  # 정적 카테고리·질문·도메인 페이지 91곳 + sitemap·robots + index.html 색인 생성
│   └── test_ui.py             # 로컬 서버 3개 + 헤드리스 Chromium UI 검증
├── scripts/weekly-refresh.workflow.yml   # GitHub Actions 주간 자동 갱신 워크플로 내용 (→ .github/workflows/weekly-refresh.yml로 복사)
├── shots/                     # 테스트 스크린샷 · 감사 리포트 PNG (test_report.json은 실행 시 생성)
├── sitemap.xml · robots.txt · .nojekyll
├── README.md
└── LICENSE
```

### 테스트 요약 (2026-12-22 · v6)

- `python3 scripts/test_ui.py` → **164/164 통과**(`shots/test_report.json`), 콘솔 에러 0 · JS 예외 0 · 로컬 요청 실패 0 · 스크린샷 34장 생성
- 검증 항목: v6 빠른 검색(주제·브랜드·도메인)·브랜드 에코 카드, 에코 고리 SVG(허브 3곳·경로 7개·격리 AI), Jaccard 히트맵(평균 0.086·0.33), 도메인 제외 시뮬레이터(79→80·신용카드 67→71), 다음 행동 3단계(복사·체크리스트 localStorage·원문 묶음), 도메인 X-Ray(레버리지 88·제외 65→87·64→86·질문별 허브·AI 쌍 0.368), 교차 위험 TOP 8(스팀맨 95·필터 17건), 워치리스트·새 측정 주 알림·확인 완료, 신선도(D+2·D-5), 정적 페이지 91곳·sitemap 92·도메인 정적 페이지, v5 이모지 제거·에디토리얼 레이아웃 유지, 주간 급변 76건·신호/카테고리/유형 필터, 블라인드 가림·공개·다시 하기, 독립성 순위 10곳, 2.6초 지연 로딩 배너, 네트워크/HTTP 500/JSON 오류 배너→다시 불러오기 복구, 8초 AbortController 타임아웃, 모바일 390×844 5개 화면 가로 넘침 0·터치 영역 44px 이상, API 키 비노출, `출처: GenRank.com`·`측정 주: 2026-12-20` 표기, README 상단 API 경로 표, GitHub Actions 워크플로.
