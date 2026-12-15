#!/usr/bin/env bash
# Package the independent validation kit. No customer data or author code belongs here.
set -euo pipefail
set -o noclobber
output="${1:?pass a new source archive path}"
project="$(cd "$(dirname "$0")" && pwd)"
python="${PYTHON:-python3}"
"$python" -B "$project/validate_storefronts.py"
"$python" -B "$project/validate_storefronts.py" --card "$project/examples/atelier-paper/card.json"
"$python" -B "$project/validate_storefronts.py" --card "$project/examples/nordic-grid/card.json"
files=(STOREFRONTS.md package-storefronts.sh requirements.txt storefronts.json storefronts.schema.json
       validate_storefronts.py examples/atelier-paper/card.json examples/nordic-grid/card.json
       tests/test_storefronts.py)
for name in "${files[@]}"; do
  [[ -f "$project/$name" && ! -L "$project/$name" ]] || exit 1
done
tar --format=gnu --mtime="@${SOURCE_DATE_EPOCH:-0}" --owner=0 --group=0 --numeric-owner \
  --mode=0644 -C "$project" -cf - -- "${files[@]}" | gzip -n > "$output"
