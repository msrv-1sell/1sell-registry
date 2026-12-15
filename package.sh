#!/usr/bin/env bash
set -euo pipefail
set -o noclobber

output="${1:?pass the path to the output archive}"
project="$(cd "$(dirname "$0")" && pwd)"
files=(LICENSE NOTICE.md README.md README.ru.md package.sh registry.json registry.schema.json requirements.txt validate.py
       fixtures/duplicate-id.json fixtures/unsafe-repository.json fixtures/valid.json tests/test_registry.py)

for name in "${files[@]}"; do
  [[ -f "$project/$name" && -s "$project/$name" ]] || exit 1
  while [[ "$name" != "." ]]; do
    [[ ! -L "$project/$name" ]] || exit 1
    name="$(dirname "$name")"
  done
done
[[ ! -e "$output" && ! -L "$output" ]] || exit 1

tar --sort=name --format=gnu --mtime="@${SOURCE_DATE_EPOCH:-0}" --owner=0 --group=0 --numeric-owner \
  --mode=0644 -C "$project" -cf - -- "${files[@]}" | gzip -n > "$output"
