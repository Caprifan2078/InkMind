# Photo Lab checkpoint — 2026-12-07

Experimental draft PR #134 only. Do not merge to main or distribute as the normal InkMind app.

- Parent `3e7d241ad6fcde41c7161218018bdc591628b961`: cancellation at EOF was reproduced against original Git blob baf0f4207ca14c8f68c3dbbcc0f70b0f86cca639 and fixed. Exact post-fix Java blobs compiled and passed 200 replacements, 600 corrupt imports, 200 EOF cancellations, 2,000 tensor shape scenarios and pixel fixtures in local JDK. Android native corpus test has not yet been confirmed for this head.
- Build safety: Photo Lab now always has the separate application ID `org.inkmind.app.photoexperimental`, even without Gradle flags. Explicit non-true photoIsolated is rejected. Generic APK job checks actual manifest package before uploading under a distinct artifact name. Android build confirmation is still required.
- Normal Preview remains separate in PR #130; `0758eae85b08262722fe317a302e954c705c660c` rejects malformed UTF-8 and lone surrogates while preserving reviewed text; Chromium E2E run 47816231679 passed 12 scenarios including reload with original ink.
- OCR research PR #133: fixed 240-crop comparison Tiny 573/1315 character errors, Medium 215/1315. Median desktop CI latency 5.3 vs 56 ms. No new training or writer independence claim. Full-page grouping worsened CER on 36 pages from 25.49% to 48.17%; retain native order.

Next: actual isolated Android emulator 24-crop accuracy, latency and sampled PSS; verify APK manifest and artifact before sharing; then protect uncommitted Photo Lab text against Activity recreation and test process recreation. Physical-device pen/keyboard testing remains outstanding.

## Lifecycle follow-up

Photo Lab now retains the reviewed text in private Activity preferences, debounces writes by 500 ms, flushes on pause, and does not put the large text in Binder state. Explicit clear requires confirmation; no notebook content changes. Crash before debounce/Android persistence and physical device still unverified. Added instrumentation scenario for immediate recreation, close/reopen, cancel clearing and empty draft persistence. The native workflow now uses a branch-scoped push trigger with concurrency cancellation to avoid missing stacked-PR updates, and checks package identity/signature before upload. Results pending.

## Validated baseline and bounded batching

Run 47819629050 (0b0ac9ad2acc448ffc4ceae548ec758aa14814f8) passed APK identity/signature, lint, core tests, and two actual API 34 x86_64 emulator tests with network disabled. 24/24 predictions agree with Python, CER 16/172 = 9.30%, 13/24 exact, no empty outputs, median 911 ms, P95 1372 ms; sampled post-inference PSS 87026 KiB (not peak). Artifact 16058683662 (expires Dec 14). New bounded batch operation selects 1–8 distinct content URIs in picker order and reuses a single verified ONNX session only within the request. Each image is released before the next, result replacement is all-or-nothing, progress and draft persistence are explicit. Added paired same-crop batch benchmark and URI limits test; do not claim speedup until new CI completes. Primary app remains unchanged. No physical device or new training.

## Integration and performance evidence — 2026-12-07

Verified native run 47821335444 at 5e310449a173945e427394aa78215df657a2f671: 24 identical normalized outputs in cold/batch modes, 16/172 CER errors, 13 exact; total 23355 ms cold vs 8923 ms batched (2.62x, 61.8% reduction), batch includes decoding while cold excludes it. Post-inference sampled PSS 85581 vs 85843 KiB, not peak. Artifact 16060363815. Main Preview c6b259cc2e1915f1d7ca2e0a109442004d34cc9b: all four checks green, including 27 browser scenarios and APK/signature/lint. Merged only the five changed primary paths into this isolated draft, retaining the exact three experimental HTML edits and adding a branch-scoped browser CI. No main changes. Next verify both workflows on merged head. No physical device or general full-page accuracy claim.

## Page layout research — local verification

Added conservative, non-user-facing `PhotoPageLayout`: proposals only for upright high-contrast single-column pages, max 4M pixels / 24 lines. Rejects detected ambiguous layouts; cannot guarantee real-world coverage. Actual local JDK test passed 240 rasterized RU/EN text pages with dark-pixel coverage, and 8 rejected invalid/ambiguous images in 2.231 s. These are synthetic typography fixtures, not a handwriting OCR benchmark. Exact local source/test blob SHA verified before commit. No Android SDK or adb in local environment. Main f5aa3c1 CI startup_failure (empty jobs); no rerun or paid resources. Full-page UI remains gated pending real labeled data evaluation.

Adversarial follow-up: the initial layout algorithm silently omitted a faint third line on 240/240 rendered fixtures. Added weak contrast check outside proposed crops; all 240 now explicitly reject instead of returning partial text. Original 240 rendered pages + 8 invalid/ambiguous tests still pass, plus one transparent 4M-pixel page (58.4 ms in local JDK, not Android). Very low contrast remains unguaranteed; not yet enabled in UI. Exact Git blobs match locally executed source and test. Added regression to native workflow.

Added cooperative user cancellation for photo OCR (not model import). The button remains disabled while the active operation drains, stale progress is suppressed and cancelled result never replaces the draft. Native inference/provider IO may not interrupt immediately; UI does not claim completion until the worker returns. Pure Java cancellation token tested locally across 1,500 actual single-thread executor scenarios (before, during and after work); Git hashes match. Android UI wiring not compiled or run yet due unavailable CI/SDK. Do not publish as verified APK.

Added desktop geometry audit and reused the same four pinned validation pages already downloaded for native crop CI, without extra dataset transfer. Audit uses all eligible Russian word annotation boxes on those pages, counts rejected pages in the denominator and separately counts accepted-but-partial pages; no source text or IDs exported. Locally verified exact Java audit source: threshold/split-word/accounting selftest and actual synthetic PNG/TSV fixtures produced 2/4 covered boxes, 1 rejected page, 1 accepted-partial page. Real corpus run and modified Python fixture integration are still pending; no page OCR promotion.

## Android E2E and benchmark harness recovery

Native CI 47908234775 on PR head 98b19e6: all four instrumentation tests passed, including actual MediaStore URI, cancellation and retry; 24/24 output parity, 16/172 CER, cold 22732 ms vs batched 8282 ms (2.74x). Isolated artifact 16099529889. Browser 47908234758 and APK 47908234792 passed. Independent ML Kit benchmark 47908235140 failed before recognition because run-as was hardcoded to the normal package. Resolve both package names from built APK badging and use correct run-as/instrumentation. Replace stdin corpus copy with staging + SHA-256 + atomic rename. Locally executed mock-device Bash tests: normal and isolated IDs, invalid/mismatch refusal, 2 MiB transfer, corruption rollback, cleanup, missing source. Actual adb not available locally; next CI must verify real transfer. Full-page projection remains rejected (0/4 real pages); contrast validation 47908476004 found small mixed gains and raw default retained.

## Direct reviewed draft transfer

Added explicitly requested draft import through the existing local WebView bridge; no clipboard, no automatic import, no model claim. Reuses prior private preferences file and existing PhotoReport append/identity/limit/duplicate guard; invalid input preserves reviewed text. Pure JS core executed locally on 509 cases and dialog syntax checked. Browser tests use a bridge stub, native persistence tests assert shared draft access after recreation/clear. Real Android bridge invocation remains to verify. No production branch change.
