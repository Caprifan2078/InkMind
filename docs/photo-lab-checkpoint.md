# Photo Lab checkpoint — 2026-12-07

Experimental draft PR #134 only. Do not merge to main or distribute as the normal InkMind app.

- Parent `3e7d241ad6fcde41c7161218018bdc591628b961`: cancellation at EOF was reproduced against original Git blob baf0f4207ca14c8f68c3dbbcc0f70b0f86cca639 and fixed. Exact post-fix Java blobs compiled and passed 200 replacements, 600 corrupt imports, 200 EOF cancellations, 2,000 tensor shape scenarios and pixel fixtures in local JDK. Android native corpus test has not yet been confirmed for this head.
- Build safety: Photo Lab now always has the separate application ID `org.inkmind.app.photoexperimental`, even without Gradle flags. Explicit non-true photoIsolated is rejected. Generic APK job checks actual manifest package before uploading under a distinct artifact name. Android build confirmation is still required.
- Normal Preview remains separate in PR #130; `0758eae85b08262722fe317a302e954c705c660c` rejects malformed UTF-8 and lone surrogates while preserving reviewed text; Chromium E2E run 47816231679 passed 12 scenarios including reload with original ink.
- OCR research PR #133: fixed 240-crop comparison Tiny 573/1315 character errors, Medium 215/1315. Median desktop CI latency 5.3 vs 56 ms. No new training or writer independence claim. Full-page grouping worsened CER on 36 pages from 25.49% to 48.17%; retain native order.

Next: actual isolated Android emulator 24-crop accuracy, latency and sampled PSS; verify APK manifest and artifact before sharing; then protect uncommitted Photo Lab text against Activity recreation and test process recreation. Physical-device pen/keyboard testing remains outstanding.

## Lifecycle follow-up

Photo Lab now retains the reviewed text in private Activity preferences, debounces writes by 500 ms, flushes on pause, and does not put the large text in Binder state. Explicit clear requires confirmation; no notebook content changes. Crash before debounce/Android persistence and physical device still unverified. Added instrumentation scenario for immediate recreation, close/reopen, cancel clearing and empty draft persistence. The native workflow now uses a branch-scoped push trigger with concurrency cancellation to avoid missing stacked-PR updates, and checks package identity/signature before upload. Results pending.
