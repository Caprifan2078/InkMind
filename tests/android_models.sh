#!/usr/bin/env bash
set -euo pipefail
mkdir -p android-smoke
# The storage smoke has already installed the APK and instrumentation package.
# Download models online once; then test inference with Wi-Fi/data disabled.
adb shell svc wifi enable
adb shell svc data enable
sleep 5
run_test() {
  local method="$1"
  adb shell am instrument -w -e class "org.inkmind.app.StorageSmokeTest#$method" org.inkmind.app.test/androidx.test.runner.AndroidJUnitRunner | tee "android-smoke/$method.log"
  grep -F 'OK (1 test)' "android-smoke/$method.log"
}
trap 'adb logcat -d -s InkMindQA:I > android-smoke/mlkit-timings.txt || true' EXIT
run_test prepareModels
adb shell am force-stop org.inkmind.app
adb shell svc wifi disable
adb shell svc data disable
run_test recognizeOffline
