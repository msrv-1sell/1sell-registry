#!/usr/bin/env bash
# Package the independent validation kit. No customer data or author code belongs here.
set -euo pipefail
set -o noclobber
output="${1:?pass a new source archive path}"
project="$(cd "$(dirname "$0")" && pwd)"
python="${PYTHON:-python3}"
files=(LICENSE NOTICE.md STOREFRONTS.md STOREFRONT-POLICIES.md STOREFRONT-MANIFEST.md package-storefronts.sh requirements.txt
       storefronts.json storefronts.schema.json storefront-policies.json storefront-policies.schema.json
       storefront-manifest.schema.json validate_storefronts.py validate_storefront_policies.py validate_storefront_manifest.py
       sync_storefront_policy.py reviews/forma-tech.json
       examples/atelier-paper/card.json examples/nordic-grid/card.json examples/external-storefront/policy.json
       examples/external-storefront/1sell.storefront.json tests/test_storefronts.py tests/test_storefront_policies.py
       tests/test_storefront_manifest.py tests/test_storefront_sync.py)
for name in "${files[@]}"; do
  [[ -f "$project/$name" && -s "$project/$name" ]] || exit 1
  while [[ "$name" != "." ]]; do
    [[ ! -L "$project/$name" ]] || exit 1
    name="$(dirname "$name")"
  done
done
[[ ! -e "$output" && ! -L "$output" ]] || exit 1

"$python" -B "$project/validate_storefronts.py"
"$python" -B "$project/validate_storefronts.py" --card "$project/examples/atelier-paper/card.json"
"$python" -B "$project/validate_storefronts.py" --card "$project/examples/nordic-grid/card.json"
"$python" -B "$project/validate_storefront_policies.py"
"$python" -B "$project/validate_storefront_policies.py" --submission example-external 1.0.0 \
  "$project/examples/external-storefront/policy.json"
"$python" -B "$project/validate_storefront_manifest.py" "$project/examples/external-storefront/1sell.storefront.json"
tar --format=gnu --mtime="@${SOURCE_DATE_EPOCH:-0}" --owner=0 --group=0 --numeric-owner \
  --mode=0644 -C "$project" -cf - -- "${files[@]}" | gzip -n > "$output"
