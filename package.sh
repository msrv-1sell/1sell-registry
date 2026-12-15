#!/usr/bin/env bash
set -euo pipefail

output="${1:?pass the path to the output archive}"
project="$(cd "$(dirname "$0")" && pwd)"
files=(README.md package.sh registry.json registry.schema.json requirements.txt validate.py
       fixtures/duplicate-id.json fixtures/unsafe-repository.json fixtures/valid.json tests/test_registry.py)
if [[ -f "$project/LICENSE" ]]; then files+=(LICENSE); fi

tar --sort=name --format=gnu --mtime="@${SOURCE_DATE_EPOCH:-0}" --owner=0 --group=0 --numeric-owner \
  --mode='u+rwX,go+rX,go-w' -C "$project" -cf - -- "${files[@]}" | gzip -n > "$output"
