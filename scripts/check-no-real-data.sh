#!/usr/bin/env bash
# Refuse real-data files (CLAUDE.md: no real data in git). Single source of the
# pattern, used by the pre-commit hook and by CI.
#
#   check-no-real-data.sh FILE...     check the given paths (pre-commit)
#   check-no-real-data.sh --history   check every path ever added in git history (CI)
set -euo pipefail

# Case-insensitive. Spreadsheets, data exports, the docs inventory, env files,
# database dumps and encrypted backups.
PATTERN='(\.(xlsx|xlsm|xlsb|xls|ods|numbers|csv|tsv)$|(^|/)docs-inventory/|(^|/)\.env$|\.sql(\.gz)?$|\.dump$|\.age$)'
# Public index constituent lists (spec §5.2) are allowed.
ALLOWED='^apps/api/src/algo_trader/modules/market/universe/[^/]+\.csv$'

if [[ "${1:-}" == "--history" ]]; then
  # Every path that ever existed: no rename detection (a rename to .xlsx shows
  # as the new name), merges included (-m), plus the current tree.
  paths=$( { git log --all --no-renames -m --name-only --format=; git ls-files; } | sort -u)
else
  paths=$(printf '%s\n' "$@")
fi

bad=$(printf '%s\n' "$paths" | grep -iE "$PATTERN" | grep -vE "$ALLOWED" || true)
if [[ -n "$bad" ]]; then
  echo "Real data files must never be committed (CLAUDE.md):"
  printf '%s\n' "$bad" | sed 's/^/  /'
  exit 1
fi
