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
# Run each test in a fresh instrumentation process, retain evidence even if one crashes.
adb shell run-as org.inkmind.app rm -f files/russian-ink-results.jsonl files/russian-ink-performance.json files/russian-ink-bridge.json files/english-ink-results.jsonl files/english-ink-performance.json
status=0
run_case() {
  local name="$1" method="$2"
  adb shell am force-stop org.inkmind.app || true
  adb logcat -c || true
  if ! adb shell am instrument -w -r -e class "org.inkmind.app.RussianInkBenchmark#$method" org.inkmind.app.test/androidx.test.runner.AndroidJUnitRunner | tee "benchmark-output/$name-instrumentation.txt"; then status=1; fi
  if ! grep -q 'OK (1 test)' "benchmark-output/$name-instrumentation.txt"; then status=1; fi
  adb logcat -d > "benchmark-output/$name-logcat.txt" 2>&1 || true
}
pull_result() {
  local source="$1" target="$2"
  if adb exec-out run-as org.inkmind.app cat "files/$source" > "benchmark-output/$target.tmp" && [[ -s "benchmark-output/$target.tmp" ]]; then
    mv "benchmark-output/$target.tmp" "benchmark-output/$target"
    return 0
  fi
  rm -f "benchmark-output/$target.tmp"
  return 1
}
run_case russian testRecognition
if [[ -f tests/corpus/russian-ink.jsonl ]]; then
  if pull_result russian-ink-results.jsonl predictions.jsonl; then
    python3 tests/ink_benchmark.py --corpus tests/corpus/russian-ink.jsonl --expected "$EXPECTED_WORDS" --predictions benchmark-output/predictions.jsonl > benchmark-output/report.json || status=1
  else status=1; fi
else
  pull_result russian-ink-performance.json performance.json || status=1
fi
# An optional independently sourced English corpus follows the same contract.
if [[ -f tests/corpus/english-ink.jsonl ]]; then
  python3 tests/ink_benchmark.py --corpus tests/corpus/english-ink.jsonl --expected "${INK_EXPECTED_EN_WORDS:-100000}"
  adb shell -T 'run-as org.inkmind.app sh -c "cat > files/english-ink.jsonl"' < tests/corpus/english-ink.jsonl
else
  adb shell run-as org.inkmind.app rm -f files/english-ink.jsonl
fi
run_case english testEnglishRecognition
if [[ -f tests/corpus/english-ink.jsonl ]]; then
  if pull_result english-ink-results.jsonl english-predictions.jsonl; then
    python3 tests/ink_benchmark.py --corpus tests/corpus/english-ink.jsonl --expected "${INK_EXPECTED_EN_WORDS:-100000}" --predictions benchmark-output/english-predictions.jsonl > benchmark-output/english-report.json || status=1
  else status=1; fi
else
  pull_result english-ink-performance.json english-performance.json || status=1
  echo 'English smoke/performance only: no real corpus. No accuracy measured.' > benchmark-output/english-status.txt
fi
run_case bridge testNativeBridgeAndWarmClient
pull_result russian-ink-bridge.json bridge.json || status=1
exit "$status"
