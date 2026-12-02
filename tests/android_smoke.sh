#!/usr/bin/env bash
set -euo pipefail
mkdir -p android-smoke
gradle :app:assembleDebug :app:assembleDebugAndroidTest --no-daemon
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell pm clear org.inkmind.app
# Host Gradle remains online; the emulator is offline.
adb shell svc wifi disable
adb shell svc data disable
run_test() {
  local method="$1"
  adb shell am instrument -w -e class "org.inkmind.app.StorageSmokeTest#$method" org.inkmind.app.test/androidx.test.runner.AndroidJUnitRunner | tee "android-smoke/$method.log"
  grep -F 'OK (1 test)' "android-smoke/$method.log"
}
run_test writeFixture
adb shell am force-stop org.inkmind.app
run_test readFixture
run_test exportBridge
run_test recognitionReview
run_test normalizedSingleLine
run_test smartLineSegmentation
run_test selectedRecognition
run_test reviewMergeSafety
run_test personalDictionaryReview
adb shell am force-stop org.inkmind.app
run_test personalDictionaryPersisted
run_test oversizedInkReview
adb shell am start -W -n org.inkmind.app/.MainActivity
sleep 3
adb exec-out screencap -p > android-smoke/after-restart.png
adb logcat -d -t 2000 > android-smoke/logcat.txt

bash tests/android_models.sh
