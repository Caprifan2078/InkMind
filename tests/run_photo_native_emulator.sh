#!/usr/bin/env bash
set -euo pipefail
mkdir -p photo-native-output
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
# The model and samples are injected only into this disposable test installation.
adb shell run-as org.inkmind.app mkdir -p files/photo-smoke
adb exec-in "run-as org.inkmind.app sh -c 'cat > files/photo-medium-v1.onnx'" < "$RUNNER_TEMP/medium.onnx"
for input in "$RUNNER_TEMP/photo-crops/"*; do
  name="$(basename "$input")"
  [[ "$name" =~ ^([0-9]{2}\.png|manifest\.json)$ ]]
  adb exec-in "run-as org.inkmind.app sh -c 'cat > files/photo-smoke/$name'" < "$input"
done
adb shell svc wifi disable
adb shell svc data disable
adb shell am instrument -w -r -e class org.inkmind.app.PhotoLineAndroidTest org.inkmind.app.test/androidx.test.runner.AndroidJUnitRunner > "$RUNNER_TEMP/photo-instrumentation.txt"
grep -E 'INSTRUMENTATION_CODE:|OK \(' "$RUNNER_TEMP/photo-instrumentation.txt" || true
grep -q 'OK (1 test)' "$RUNNER_TEMP/photo-instrumentation.txt"
adb exec-out run-as org.inkmind.app cat files/photo-smoke/aggregate.json > photo-native-output/aggregate.json
python -m json.tool photo-native-output/aggregate.json
adb shell run-as org.inkmind.app rm -r files/photo-smoke files/photo-medium-v1.onnx
