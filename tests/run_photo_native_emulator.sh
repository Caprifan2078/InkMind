#!/usr/bin/env bash
set -euo pipefail
mkdir -p photo-native-output
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
# adb exec-in may silently truncate large stdin streams. Stage with adb push,
# then copy through a pipe entirely on the emulator, and verify every file.
APP=org.inkmind.app.photoexperimental
REMOTE=/data/local/tmp/inkmind-photo-qa
adb shell pm path "$APP"
adb shell "mkdir -p $REMOTE"
adb shell run-as "$APP" mkdir -p files/photo-smoke
adb push "$RUNNER_TEMP/medium.onnx" "$REMOTE/medium.onnx"
adb shell "cat $REMOTE/medium.onnx | run-as $APP sh -c 'cat > files/photo-medium-v1.onnx'"
adb shell "run-as $APP wc -c files/photo-medium-v1.onnx"
adb shell "run-as $APP sha256sum files/photo-medium-v1.onnx" | grep -q '^997e543cc73c2f99935fce99a79a74a5165602c816e15cf2b3e923e5a3420ac0'
count=0
for input in "$RUNNER_TEMP/photo-crops/"*; do
  name="$(basename "$input")"
  [[ "$name" =~ ^([0-9]{2}\.png|manifest\.json)$ ]]
  adb push "$input" "$REMOTE/$name" >/dev/null
  adb shell "cat $REMOTE/$name | run-as $APP sh -c 'cat > files/photo-smoke/$name'"
  expected="$(sha256sum "$input" | cut -d' ' -f1)"
  actual="$(adb shell "run-as $APP sha256sum files/photo-smoke/$name" | tr -d '\r' | cut -d' ' -f1)"
  [[ "$expected" == "$actual" ]]
  count=$((count+1))
done
[[ "$count" == 25 ]]
# Detector fixtures are research-only and remain in CI's temporary app storage.
adb shell run-as "$APP" mkdir -p files/photo-detector-smoke
count=0
for input in "$RUNNER_TEMP/det.onnx" "$RUNNER_TEMP/photo-detector/"*; do
  name="$(basename "$input")"
  [[ "$name" =~ ^(det\.onnx|[0-9]{2}\.(png|bin))$ ]]
  adb push "$input" "$REMOTE/$name" >/dev/null
  adb shell "cat $REMOTE/$name | run-as $APP sh -c 'cat > files/photo-detector-smoke/$name'"
  expected="$(sha256sum "$input" | cut -d' ' -f1)"
  actual="$(adb shell "run-as $APP sha256sum files/photo-detector-smoke/$name" | tr -d '\r' | cut -d' ' -f1)"
  [[ "$expected" == "$actual" ]]
  count=$((count+1))
done
[[ "$count" == 9 ]]
adb shell "rm -r $REMOTE"
echo "Verified model and all 25 fixture files in isolated app storage"
adb shell svc wifi disable
adb shell svc data disable
timeout 360 adb shell am instrument -w -r -e class org.inkmind.app.PhotoLineAndroidTest,org.inkmind.app.PhotoDetectorAndroidTest org.inkmind.app.photoexperimental.test/androidx.test.runner.AndroidJUnitRunner > "$RUNNER_TEMP/photo-instrumentation.txt" || { cat "$RUNNER_TEMP/photo-instrumentation.txt"; adb logcat -d -s AndroidRuntime:E InkMindPhotoQA:I || true; exit 1; }
# The raw runner report contains only test names and aggregate assertions.
cat "$RUNNER_TEMP/photo-instrumentation.txt"
if grep -Eq 'FAILURES!!!|INSTRUMENTATION_FAILED|Process crashed|INSTRUMENTATION_STATUS_CODE: -[12]' "$RUNNER_TEMP/photo-instrumentation.txt"; then
  adb logcat -d -s AndroidRuntime:E InkMindPhotoQA:I || true
  exit 1
fi
grep -q 'INSTRUMENTATION_CODE: -1' "$RUNNER_TEMP/photo-instrumentation.txt"
adb exec-out run-as org.inkmind.app.photoexperimental cat files/photo-smoke/aggregate.json > photo-native-output/aggregate.json
python -m json.tool photo-native-output/aggregate.json
adb exec-out run-as "$APP" cat files/photo-detector-smoke/aggregate.json > photo-native-output/detector-aggregate.json
python -m json.tool photo-native-output/detector-aggregate.json
adb shell run-as org.inkmind.app.photoexperimental rm -r files/photo-smoke files/photo-medium-v1.onnx files/photo-detector-smoke
