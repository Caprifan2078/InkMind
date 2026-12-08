#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/ink_benchmark_device.sh"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/aapt" <<'MOCK'
#!/usr/bin/env bash
case "$3" in app.apk) printf "package: name='%s' versionCode='87'\n" "$MOCK_APP";; test.apk) printf "package: name='%s'\n" "$MOCK_TEST";; *) exit 1;; esac
MOCK
chmod +x "$tmp/aapt"
for app in org.inkmind.app org.inkmind.app.photoexperimental; do
  export MOCK_APP="$app" MOCK_TEST="$app.test"
  ink_resolve_apk_ids "$tmp/aapt" app.apk test.apk
  [[ "$APP" == "$app" && "$TEST_APP" == "$app.test" ]]
  export MOCK_TEST=org.inkmind.app.invalid.test
  if ink_resolve_apk_ids "$tmp/aapt" app.apk test.apk; then exit 1; fi
  [[ "$APP" == "$app" && "$TEST_APP" == "$app.test" ]]
done
for bad in '' org.other.app 'org.inkmind.app;false' $'org.inkmind.app\norg.inkmind.app'; do
  export MOCK_APP="$bad" MOCK_TEST="$bad.test"
  if ink_resolve_apk_ids "$tmp/aapt" app.apk test.apk; then exit 1; fi
done
if ink_resolve_apk_ids "$tmp/aapt" missing.apk test.apk; then exit 1; fi
# Fake adb backed by local files: verify exact copy, checksum rejection and cleanup.
export QA_ROOT="$tmp" QA_APP=org.inkmind.app.photoexperimental QA_CORRUPT=0
mkdir -p "$tmp/bin" "$tmp/files"
cat > "$tmp/bin/adb" <<'MOCK'
#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" == push ]]; then cp "$2" "$QA_ROOT/remote"; exit; fi
[[ "$1" == shell ]]; shift
if [[ "$1" == mktemp ]]; then echo /data/local/tmp/inkmind-bench.Ab12xy; exit; fi
if [[ "$1" == rm ]]; then rm -f "$QA_ROOT/remote"; exit; fi
if [[ "$1" == run-as ]]; then
  [[ "$2" == "$QA_APP" ]]; shift 2
  cd "$QA_ROOT"
  "$@"; exit
fi
[[ "$1" == "cat '/data/local/tmp/inkmind-bench.Ab12xy' | run-as '$QA_APP' sh -c 'cat > files/russian-ink.jsonl.part'" ]]
cp "$QA_ROOT/remote" "$QA_ROOT/files/russian-ink.jsonl.part"
if [[ "$QA_CORRUPT" == 1 ]]; then printf X >> "$QA_ROOT/files/russian-ink.jsonl.part"; fi
MOCK
chmod +x "$tmp/bin/adb"
export PATH="$tmp/bin:$PATH"
APP="$QA_APP"
python3 -c 'import sys;sys.stdout.buffer.write(bytes(range(256))*8192)' > "$tmp/corpus.jsonl"
ink_stage_corpus "$tmp/corpus.jsonl" russian-ink.jsonl
cmp "$tmp/corpus.jsonl" "$tmp/files/russian-ink.jsonl"
[[ ! -e "$tmp/remote" && ! -e "$tmp/files/russian-ink.jsonl.part" ]]
export QA_CORRUPT=1
printf changed > "$tmp/corpus.jsonl"
if ink_stage_corpus "$tmp/corpus.jsonl" russian-ink.jsonl; then exit 1; fi
[[ $(wc -c < "$tmp/files/russian-ink.jsonl") == 2097152 ]]
[[ ! -e "$tmp/remote" && ! -e "$tmp/files/russian-ink.jsonl.part" ]]
if ink_stage_corpus "$tmp/corpus.jsonl" '../unsafe'; then exit 1; fi
if ink_stage_corpus "$tmp/missing" russian-ink.jsonl; then exit 1; fi
printf 'PASS: two APK identities, seven invalid/mismatch checks, 2 MiB staged transfer, corruption rollback and cleanup\n'
