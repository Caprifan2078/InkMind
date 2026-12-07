#!/usr/bin/env bash
set -euo pipefail
mkdir -p photo-native-output
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
# The model and samples are injected only into this disposable test installation.
adb shell run-as org.inkmind.app.photoexperimental mkdir -p files/photo-smoke
adb exec-in "run-as org.inkmind.app.photoexperimental sh -c 'cat > files/photo-medium-v1.onnx'" < "$RUNNER_TEMP/medium.onnx"
for input in "$RUNNER_TEMP/photo-crops/"*; do
  name="$(basename "$input")"
  [[ "$name" =~ ^([0-9]{2}\.png|manifest\.json)$ ]]
  adb exec-in "run-as org.inkmind.app.photoexperimental sh -c 'cat > files/photo-smoke/$name'" < "$input"
done
# Verify the bytes actually delivered into private app storage.
adb shell "run-as org.inkmind.app.photoexperimental wc -c files/photo-medium-v1.onnx"
adb shell "run-as org.inkmind.app.photoexperimental sha256sum files/photo-medium-v1.onnx" | grep -q '^997e543cc73c2f99935fce99a79a74a5165602c816e15cf2b3e923e5a3420ac0'
adb shell "run-as org.inkmind.app.photoexperimental ls files/photo-smoke" | wc -l
adb shell svc wifi disable
adb shell svc data disable
adb shell am instrument -w -r -e class org.inkmind.app.PhotoLineAndroidTest org.inkmind.app.photoexperimental.test/androidx.test.runner.AndroidJUnitRunner > "$RUNNER_TEMP/photo-instrumentation.txt"
# The raw runner report contains only test names and aggregate assertions.
cat "$RUNNER_TEMP/photo-instrumentation.txt"
if grep -Eq 'FAILURES!!!|INSTRUMENTATION_FAILED|Process crashed|INSTRUMENTATION_STATUS_CODE: -[12]' "$RUNNER_TEMP/photo-instrumentation.txt"; then
  adb logcat -d -s AndroidRuntime:E InkMindPhotoQA:I || true
  exit 1
fi
grep -q 'INSTRUMENTATION_CODE: -1' "$RUNNER_TEMP/photo-instrumentation.txt"
adb exec-out run-as org.inkmind.app.photoexperimental cat files/photo-smoke/aggregate.json > photo-native-output/aggregate.json
python -m json.tool photo-native-output/aggregate.json
adb shell run-as org.inkmind.app.photoexperimental rm -r files/photo-smoke files/photo-medium-v1.onnx
