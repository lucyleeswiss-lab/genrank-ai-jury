#!/usr/bin/env bash
# 접수 마감 전에 v10 — 주간 GenRank 스냅샷 갱신 (수동 실행·cron 용)
# 매주 일요일 00:30 KST(토요일 15:30 UTC) 전후에 실행합니다.
#   크론 예: 30 0 * * 0  cd /path/to/genrank-ai-jury && GENRANK_API_KEY=... scripts/weekly-refresh.sh
# 필요: GENRANK_API_KEY 환경변수 (저장소·화면·README에 절대 기록하지 않음)
# GitHub Actions 자동 실행: .github/workflows/weekly-refresh.yml (매주 일요일 00:30 KST)
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${GENRANK_API_KEY:-}" ]; then
  echo "GENRANK_API_KEY 환경변수가 없어 수집을 건너뜁니다. 기존 스냅샷은 그대로 둡니다." >&2
  exit 1
fi

# 1) 직전 측정 주 축약본(data/prev_week.json)을 남겨 주간 변동 비교 기반을 만든다
python3 scripts/fetch_genrank.py save-prev
# 2) 직전 주 API 캐시를 비우고 새 측정 주를 수집한다
rm -rf data/_cache
python3 scripts/fetch_genrank.py discover
python3 scripts/fetch_genrank.py fetch-cats --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-cats --start 30 --count 30
python3 scripts/fetch_genrank.py fetch-witness
python3 scripts/fetch_genrank.py fetch-duels --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-duels --start 30 --count 30
# 3) jury_data.json(duels 포함) → 정적 페이지·주간 변동 재빌드
python3 scripts/fetch_genrank.py build
python3 scripts/build.py

echo "갱신 완료: data/week_meta.json 의 week_start 와 index.html 상단 측정 주·다음 갱신일을 확인하세요."
echo "검증: python3 scripts/test_ui.py"
