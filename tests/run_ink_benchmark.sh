#!/usr/bin/env bash
set -euo pipefail
mkdir -p benchmark-output
EXPECTED_WORDS="${INK_EXPECTED_WORDS:-100000}"
if [[ "${INK_REAL_TRACKED:-0}" == 1 ]]; then
  python3 tests/import_tracked_words.py _tracked_words tests/corpus/russian-ink.jsonl | tee benchmark-output/corpus-source.json
  EXPECTED_WORDS=$(wc -l < tests/corpus/russian-ink.jsonl)
fi
trap 'rc=$?; echo "$rc" > benchmark-output/exit-code.txt; adb logcat -d -t 1500 > benchmark-output/logcat.txt 2>&1 || true; exit "$rc"' EXIT
gradle :app:assembleDebug :app:assembleDebugAndroidTest --no-daemon 2>&1 | tee benchmark-output/build.txt
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
if [[ -f tests/corpus/russian-ink.jsonl ]]; then
  python3 tests/ink_benchmark.py --corpus tests/corpus/russian-ink.jsonl --expected "$EXPECTED_WORDS"
  adb shell run-as org.inkmind.app mkdir -p files
  adb shell -T 'run-as org.inkmind.app sh -c "cat > files/russian-ink.jsonl"' < tests/corpus/russian-ink.jsonl
else
  adb shell run-as org.inkmind.app rm -f files/russian-ink.jsonl
fi
adb shell run-as org.inkmind.app rm -f files/russian-ink-results.jsonl files/russian-ink-performance.json files/russian-ink-bridge.json
adb shell am instrument -w -r -e class org.inkmind.app.RussianInkBenchmark org.inkmind.app.test/androidx.test.runner.AndroidJUnitRunner | tee benchmark-output/instrumentation.txt
grep -q 'OK (2 tests)' benchmark-output/instrumentation.txt
adb exec-out run-as org.inkmind.app cat files/russian-ink-bridge.json > benchmark-output/bridge.json
python3 -m json.tool benchmark-output/bridge.json
if [[ -f tests/corpus/russian-ink.jsonl ]]; then
  adb exec-out run-as org.inkmind.app cat files/russian-ink-results.jsonl > benchmark-output/predictions.jsonl
  python3 tests/ink_benchmark.py --corpus tests/corpus/russian-ink.jsonl --expected "$EXPECTED_WORDS" --predictions benchmark-output/predictions.jsonl > benchmark-output/report.json
else
  adb exec-out run-as org.inkmind.app cat files/russian-ink-performance.json > benchmark-output/performance.json
  python3 -m json.tool benchmark-output/performance.json
  echo 'Smoke/performance only: no handwriting corpus. No accuracy measured.' > benchmark-output/status.txt
fi
