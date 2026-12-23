#!/usr/bin/env bash
# 접수 마감 전에 — 주간 GenRank 스냅샷 갱신 (수동 실행 / cron 용)
# 매주 일요일 00:30 KST(토요일 15:30 UTC) 전후에 실행합니다.
#   크론 예: 30 0 * * 0  cd /path/to/genrank-ai-jury && GENRANK_API_KEY=... scripts/weekly-refresh.sh
# 필요: GENRANK_API_KEY 환경변수 (저장소·화면·README에 절대 기록하지 않음)
# GitHub Actions 자동 실행용 템플릿은 scripts/weekly-refresh.workflow.yml 에 있습니다.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${GENRANK_API_KEY:-}" ]; then
  echo "GENRANK_API_KEY 환경변수가 없어 수집을 건너뜁니다. 기존 스냅샷은 그대로 둡니다." >&2
  exit 1
fi

python3 scripts/fetch_genrank.py discover
python3 scripts/fetch_genrank.py fetch-cats --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-cats --start 30 --count 30
python3 scripts/fetch_genrank.py fetch-witness
python3 scripts/fetch_genrank.py fetch-duels --start 0 --count 30
python3 scripts/fetch_genrank.py fetch-duels --start 30 --count 30
python3 scripts/fetch_genrank.py build
python3 scripts/fetch_genrank.py build-duels
python3 scripts/build.py

echo "갱신 완료: data/week_meta.json 의 week_start 와 index.html 상단 측정 주·다음 갱신일을 확인하세요."
echo "검증: python3 scripts/test_ui.py"
