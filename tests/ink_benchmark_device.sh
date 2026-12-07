#!/usr/bin/env bash
# Test-only APK identity and checked corpus transfer. No production app changes.
ink_resolve_apk_ids() {
  local aapt="$1" app_apk="$2" test_apk="$3" app test_app
  app=$("$aapt" dump badging "$app_apk" | sed -n "s/^package: name='\([^']*\)'.*/\1/p") || return 1
  test_app=$("$aapt" dump badging "$test_apk" | sed -n "s/^package: name='\([^']*\)'.*/\1/p") || return 1
  case "$app" in org.inkmind.app|org.inkmind.app.photoexperimental) ;; *) echo 'Unexpected InkMind application ID' >&2; return 1;; esac
  [[ "$test_app" == "$app.test" ]] || { echo 'Instrumentation package mismatch' >&2; return 1; }
  APP="$app"
  TEST_APP="$test_app"
}
ink_stage_corpus() (
  set -euo pipefail
  local source="$1" dest="$2" remote='' expected actual
  case "$APP" in org.inkmind.app|org.inkmind.app.photoexperimental) ;; *) return 1;; esac
  case "$dest" in russian-ink.jsonl|english-ink.jsonl) ;; *) return 1;; esac
  [[ -s "$source" ]] || return 1
  expected=$(sha256sum "$source" | cut -d' ' -f1) || return 1
  remote=$(adb shell mktemp /data/local/tmp/inkmind-bench.XXXXXX | tr -d '\r') || return 1
  [[ "$remote" =~ ^/data/local/tmp/inkmind-bench\.[a-zA-Z0-9]+$ ]] || return 1
  trap 'adb shell rm -f "$remote" >/dev/null 2>&1 || true; adb shell run-as "$APP" rm -f "files/$dest.part" >/dev/null 2>&1 || true' EXIT
  adb shell run-as "$APP" mkdir -p files || return 1
  adb push "$source" "$remote" >/dev/null || return 1
  adb shell "cat '$remote' | run-as '$APP' sh -c 'cat > files/$dest.part'" || return 1
  actual=$(adb shell run-as "$APP" sha256sum "files/$dest.part" | tr -d '\r' | cut -d' ' -f1) || return 1
  [[ "$actual" == "$expected" ]] || { echo 'Corpus transfer checksum mismatch' >&2; return 1; }
  adb shell run-as "$APP" mv "files/$dest.part" "files/$dest"
)
