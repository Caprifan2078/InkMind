#!/usr/bin/env bash
set -euo pipefail
mkdir -p benchmark-output
printf 'case\tattempt\toutcome\n' > benchmark-output/test-status.tsv
trap 'rc=$?; echo "$rc" > benchmark-output/exit-code.txt; adb logcat -d -t 1500 > benchmark-output/logcat.txt 2>&1 || true; exit "$rc"' EXIT
EXPECTED_WORDS="${INK_EXPECTED_WORDS:-100000}"
if [[ "${INK_REAL_TRACKED:-0}" == 1 ]]; then
  python3 tests/import_tracked_words.py _tracked_words tests/corpus/russian-ink.jsonl | tee benchmark-output/corpus-source.json
  EXPECTED_WORDS=$(wc -l < tests/corpus/russian-ink.jsonl)
  node tests/ink_column_real.test.cjs tests/corpus/russian-ink.jsonl | tee benchmark-output/column-layout.json
fi
EN_EXPECTED_WORDS="${INK_EXPECTED_EN_WORDS:-100000}"
if [[ "${INK_ENGLISH_GW:-0}" == 1 ]]; then
  python3 tests/import_gw_english.py --source _gw_english --output tests/corpus/english-ink.jsonl --research-only | tee benchmark-output/english-source.json
  EN_EXPECTED_WORDS=$(python3 -c 'import json; print(json.load(open("benchmark-output/english-source.json"))["real_words"])')
fi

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
adb shell run-as org.inkmind.app rm -f files/russian-ink-results.jsonl files/russian-ink-performance.json files/russian-ink-bridge.json files/english-ink-results.jsonl files/english-ink-performance.json files/ink-review-ui.png files/ink-review-ui.json files/ink-review-ui-blank.png files/ink-editor-ui.png
status=0
run_case() {
  local name="$1" method="$2" attempt log command_ok
  for attempt in 1 2; do
    log="benchmark-output/$name-attempt-$attempt"
    printf '%s\t%s\tstarted\n' "$name" "$attempt" >> benchmark-output/test-status.tsv
    adb shell am force-stop org.inkmind.app || true
    adb logcat -b all -c || true
    command_ok=0
    if adb shell am instrument -w -r -e class "org.inkmind.app.RussianInkBenchmark#$method" org.inkmind.app.test/androidx.test.runner.AndroidJUnitRunner | tee "$log-instrumentation.txt"; then command_ok=1; fi
    adb logcat -b all -d > "$log-logcat.txt" 2>&1 || true
    if [[ "$command_ok" == 1 ]] && grep -q 'OK (1 test)' "$log-instrumentation.txt"; then
      cp "$log-instrumentation.txt" "benchmark-output/$name-instrumentation.txt"
      printf '%s\t%s\tpass\n' "$name" "$attempt" >> benchmark-output/test-status.tsv
      return 0
    fi
    # Retry only the known external process death, never assertion failures.
    if [[ "$attempt" == 1 ]] && grep -q 'Process crashed' "$log-instrumentation.txt" && grep -E 'Killing .*org\.inkmind\.app.*depends on provider com\.google\.android\.gms.*dying proc' "$log-logcat.txt"; then
      printf '%s\t%s\texternal-dependency-retry\n' "$name" "$attempt" >> benchmark-output/test-status.tsv
      echo "$name: Google Play Services dependency restarted; one isolated retry"
      # Delete possibly incomplete results before retrying the same case.
      case "$name" in
        russian) adb shell run-as org.inkmind.app rm -f files/russian-ink-results.jsonl files/russian-ink-performance.json ;;
        english) adb shell run-as org.inkmind.app rm -f files/english-ink-results.jsonl files/english-ink-performance.json ;;
        bridge) adb shell run-as org.inkmind.app rm -f files/russian-ink-bridge.json ;;
        review) adb shell run-as org.inkmind.app rm -f files/ink-review-ui.png files/ink-review-ui.json files/ink-review-ui-blank.png files/ink-editor-ui.png ;;
      esac
      sleep 15
    else
      printf '%s\t%s\tfail\n' "$name" "$attempt" >> benchmark-output/test-status.tsv
      status=1
      return 0
    fi
  done
  status=1
  return 0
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
run_case export testVerifiedExportOnContentProvider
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
  python3 tests/ink_benchmark.py --corpus tests/corpus/english-ink.jsonl --expected "$EN_EXPECTED_WORDS"
  adb shell -T 'run-as org.inkmind.app sh -c "cat > files/english-ink.jsonl"' < tests/corpus/english-ink.jsonl
else
  adb shell run-as org.inkmind.app rm -f files/english-ink.jsonl
fi
run_case english testEnglishRecognition
if [[ -f tests/corpus/english-ink.jsonl ]]; then
  if pull_result english-ink-results.jsonl english-predictions.jsonl; then
    python3 tests/ink_benchmark.py --corpus tests/corpus/english-ink.jsonl --expected "$EN_EXPECTED_WORDS" --predictions benchmark-output/english-predictions.jsonl > benchmark-output/english-report.json || status=1
  else status=1; fi
else
  pull_result english-ink-performance.json english-performance.json || status=1
  echo 'English smoke/performance only: no real corpus. No accuracy measured.' > benchmark-output/english-status.txt
fi
run_case bridge testNativeBridgeAndWarmClient
pull_result russian-ink-bridge.json bridge.json || status=1
run_case review testReviewUiPreservesEdits
pull_result ink-review-ui.png review-ui.png || status=1
pull_result ink-review-ui.json review-ui.json || status=1
pull_result ink-review-ui-blank.png review-ui-blank.png || true
pull_result ink-editor-ui.png editor-ui.png || true
# Report actual vocabulary coverage independently from overall recognition accuracy.
for lang in russian english; do
  corpus="tests/corpus/$lang-ink.jsonl"
  if [[ "$lang" == russian ]]; then preds="benchmark-output/predictions.jsonl"; else preds="benchmark-output/english-predictions.jsonl"; fi
  if [[ -s "$corpus" && -s "$preds" ]]; then
    python3 tests/ink_diversity.py --corpus "$corpus" --predictions "$preds" > "benchmark-output/$lang-diversity.json" || status=1
    cat "benchmark-output/$lang-diversity.json"
    python3 tests/ink_meaning_audit.py --corpus "$corpus" --predictions "$preds" > "benchmark-output/$lang-critical-tokens.json" || status=1
    cat "benchmark-output/$lang-critical-tokens.json"
  fi
done
for report in report.json english-report.json; do
  if [[ -s "benchmark-output/$report" ]]; then
    python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["all"],ensure_ascii=False))' "benchmark-output/$report"
  fi
done
if [[ "${INK_ENGLISH_GW:-0}" == 1 ]]; then
  # The dataset has research-only terms: publish aggregates, not rows or per-word labels.
  if [[ -s benchmark-output/english-report.json ]]; then
    python3 -c 'import json; p="benchmark-output/english-report.json"; d=json.load(open(p)); d={k:v for k,v in d.items() if not k.startswith(("word/","writer/"))}; open(p,"w").write(json.dumps(d,ensure_ascii=False,indent=2))' || status=1
  fi
  rm -f benchmark-output/english-predictions.jsonl benchmark-output/english-attempt-*-logcat.txt
fi
exit "$status"
