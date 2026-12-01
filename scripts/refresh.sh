#!/bin/bash
# Signal Desk 一键刷新：抓取 GitHub Trending 最新排名 -> 重建离线单文件页面
# 用法：bash scripts/refresh.sh [--full]
#   --full  同时尝试 GitHub Search API 扩展候选池与元数据补全（需要 GITHUB_TOKEN）
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$ROOT/data/refresh.log"
cd "$ROOT"

mkdir -p "$(dirname "$LOG")"
echo "[$(date '+%Y-%m-%d %H:%M:%S %z')] refresh start" >> "$LOG"

FETCH_ARGS=(--force)
if [[ "${1:-}" != "--full" ]]; then
  FETCH_ARGS+=(--skip-search --no-enrich)
fi

if ! python3 scripts/fetch_rank.py "${FETCH_ARGS[@]}" >> "$LOG" 2>&1; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S %z')] fetch failed, keeping existing data" >> "$LOG"
  exit 1
fi

if ! python3 scripts/build_site.py >> "$LOG" 2>&1; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S %z')] build failed" >> "$LOG"
  exit 1
fi

echo "[$(date '+%Y-%m-%d %H:%M:%S %z')] refresh done" >> "$LOG"
python3 -c "import json,datetime; d=json.load(open('data/meta.json')); print('updatedAt:', d['updatedAt'], '| counts:', d['counts'])"
