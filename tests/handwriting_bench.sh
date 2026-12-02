#!/usr/bin/env bash
set -euo pipefail
mkdir -p handwriting-results
gradle :app:assembleDebug :app:assembleDebugAndroidTest --no-daemon
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell pm clear org.inkmind.app
run_test() {
  local method="$1"
  adb shell am instrument -w -e large "${INK_LARGE:-false}" -e class "org.inkmind.app.StorageSmokeTest#$method" org.inkmind.app.test/androidx.test.runner.AndroidJUnitRunner | tee "handwriting-results/$method.log"
  grep -F 'OK (1 test)' "handwriting-results/$method.log"
}
adb shell svc wifi enable
adb shell svc data enable
# Retry normal SDK download on transient service/DNS failures.
prepared=0
for attempt in 1 2 3; do
  if run_test prepareModels; then prepared=1; break; fi
  cp handwriting-results/prepareModels.log "handwriting-results/prepareModels-attempt-$attempt.log"
  adb shell am force-stop org.inkmind.app
  sleep 15
done
test "$prepared" -eq 1
adb shell am force-stop org.inkmind.app
adb shell svc wifi disable
adb shell svc data disable
adb logcat -G 32M
adb logcat -c
trap 'adb logcat -d -s InkMindHuman:I > handwriting-results/human-log.txt || true' EXIT
run_test humanCorpus
adb logcat -d -s InkMindHuman:I > handwriting-results/human-log.txt
python tests/handwriting_report.py handwriting-results
