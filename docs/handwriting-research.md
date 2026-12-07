# Handwriting recognition research

## Current evidence and limitations

The current Russian digital-ink pilot is exploratory, not a general handwriting benchmark:

- 333 source records; 12 exact-geometry duplicates and 3 ambiguous records excluded.
- 318 retained samples, 13 writers, only 9 distinct word types.
- All style labels are unknown; the top 10 words account for 100% of samples.
- This Russian pilot establishes no independent English handwriting validation.
- Candidate-oracle coverage must never be reported as achieved automatic accuracy.

Do not train or release a model on this corpus alone. Require writer-disjoint and text-disjoint evaluation, report per-writer and per-word metrics, and keep a fixed untouched holdout.

## HWR200: next independent Russian image corpus

Source: https://huggingface.co/datasets/AntiplagiatCompany/HWR200

- Dataset card declares Apache-2.0.
- 30,030 Russian handwritten text images, 200 writers, three capture conditions (scanned, poor light, good light).
- The full image corpus is approximately 44 GB.
- Annotation archive is approximately 10.7 MB and pinned at revision 2b12364c6be2a298396f7bdecf6fbf8e0d979837; expected SHA-256 f0de0bdbaf6fc2676a61fbbf4203743bf28c17941e814b8f3ef663a191ce29e7.

The CI probe downloads only the small annotation archive, verifies its checksum and emits schema/count aggregates. It never writes text, filenames, writer IDs, or images into artifacts. The 44 GB image shards are not downloaded automatically. Before using images, construct a writer- and source-text-disjoint split; the card documents reused sentences across different documents, so random image-level splitting would leak text.

Dataset card describes original and reused passages with sentences, full_text, words_count, and reuse_* groups. The importer must preserve the reuse/source relation for leakage control. The pinned metadata probe found 2,723 annotation documents, 82,433 sentence entries and 3,889 reuse groups; it records counts and schema only.

## PP-OCRv6 Cyrillic Tiny research baseline

Source: https://huggingface.co/metrika-labs/PP-OCRv6_tiny_rec_cyrillic_onnx

- Apache-2.0 model, pinned revision 97605e1c5693397348c36071659e3ff30adb276f.
- ONNX file SHA-256: d804d23767efd82e188f591d77589d213d102a759785436c89ae6afb88721d05.
- Evaluated as a recognition-only CPU model on already-cropped word traces; it is not a page detector.
- No automatic model download inside InkMind; the CI fetch is explicit, checksum-pinned and research-only.
- No automatic replacement of ML Kit or promotion to the app. Results must be compared on the same IDs and references.

The model card reports 7.5 million varied printed/handwritten training examples (80% Russian); it supports clear Russian handwriting but may struggle with cursive. The adapter follows the model author's recommended RapidOCR resize profile. Do not infer general handwriting quality from the nine-word digital-ink pilot.


## Full-page Russian handwriting stress benchmark

Source: https://huggingface.co/datasets/Omar-2002/ru_benchmark_data

- Handwritten-only subset pinned at revision 6cc8ed1c3345db0874e27944c8d3d034fd342bd0.
- 199 pages from 30 writers: 75 scans, 68 poor-light photographs and 56 good-light photographs (about 237 MB).
- Benchmark annotations are CC BY 4.0; the handwritten images originate from HWR200 (Apache-2.0). The non-handwritten web-image subset is deliberately excluded.
- CI uses the PP-OCRv6 Tiny Cyrillic recognizer plus the pinned PP-OCRv6 Tiny detector. It stores only aggregate CER/WER, per-condition and writer-range metrics, latency and error counts. It does not store transcripts, filenames, page images or writer IDs.
- This is a stress test, not a clean independent validation: the PP-OCRv6 model's possible overlap with HWR200 training data is unknown. Do not treat its score as an unbiased generalization estimate.
- Scoring uses NFC, casefold and collapsed whitespace while retaining punctuation. It reports corpus CER/WER and page-mean rates capped at 100%, with runaway pages counted separately.


## Agreement is not confidence: observed review-queue tradeoff

Evidence: Android handwriting benchmark run [47656127418](https://github.com/Caprifan2078/InkMind/actions/runs/47656127418), agreement audit on 318 deduplicated Russian human samples. Baseline normalized exact matches: 243/318 (76.4%). Both geometry alternatives agreed with the baseline on 288 samples, of which 236 were correct. Mixed agreement: 25 samples, 5 correct. Total disagreement: 5 samples, 2 correct.

A hypothetical policy flagging everything except agreement of both variants would send 30/318 samples (9.4%) for review, catch 23/75 baseline errors (30.7% recall), and leave 52 errors unflagged (52/288 = 18.1% residual risk). These are retrospective descriptive counts, not calibrated confidence or generalization. The weaker rule accepting agreement with any available variant has identical counts in this run because no rows had only one variant available.

The separate paired raster-vs-digital evaluation reports 238/318 exact digital matches under its own scoring contract; do not merge these scores. The new review-policy audit records flagged and unflagged errors, review fraction, and error recall, including null denominators. No automatic acceptance or candidate replacement is enabled. Prioritize a wider independent Russian corpus, including varied words, unseen writers and line-length handwriting, before tuning the review rules.


## Full-page baseline result and dataset integrity gate

The completed run [47668762935](https://github.com/Caprifan2078/InkMind/actions/runs/47668762935) measured the pinned PP-OCRv6 pipeline on all 199 pages: 101,548 character edits / 185,260 reference characters (CER 54.81%), 23,991 word edits / 26,751 reference words (WER 89.68%), and 0 exact pages. Scan CER 38.34%, dark-photo CER 60.11%, light-photo CER 66.77%. These are aggregate edit rates, not percentages of wholly correct words or pages. The visual recognizer is not ready to replace the digital-ink recognizer.

The page benchmark now hashes actual image bytes and groups NFC/casefold/whitespace-normalized full references. It reports duplicate copies, groups across writers and capture conditions, conflicting labels for identical images, and the number and size of connected writer groups. Any later split must keep linked writers together. This detects exact full-page overlap, not shared passages, near-duplicate images or unknown overlap with model pretraining. It does not create or certify a train/test split, download new training data, or retrain a model. Only aggregate counts are exported.


## Paired CLAHE result and scoring performance

Completed run [47695398493](https://github.com/Caprifan2078/InkMind/actions/runs/47695398493): on the same 199 pages, baseline CER 54.8138%, CLAHE CER 55.0545%, baseline WER 89.6826%, CLAHE WER 89.9518%. CLAHE added 446 character edits and 72 word edits; 86 pages improved, 108 worsened, 5 unchanged by character errors. Do not promote this preprocessing profile. The separate passage-audit run [47696071436](https://github.com/Caprifan2078/InkMind/actions/runs/47696071436) exceeded its 12-minute page OCR step budget despite overall CI success; no real passage-audit result from that run.

The research evaluator now uses exact unit-cost bit-parallel Levenshtein with the previous implementation retained for selftests. Local isolated Python validation: 4,969 exhaustive/randomized pairs and 20 boundary assertions matched. Synthetic 20 pairs (1,000 vs 800 Cyrillic characters), same process and inputs: old p50 119.94 ms, p95 125.64 ms; new p50 1.44 ms, p95 2.19 ms. This measures scoring only, not OCR inference or Android performance. Full CI remains required. No weights or user-facing recognizer changed.


## Shared passage audit: independent split blocker

Completed run [47698783401](https://github.com/Caprifan2078/InkMind/actions/runs/47698783401) retained identical baseline and CLAHE edit counts to run 47695398493. All 199 pages were evaluated, and the 4,969 distance pairs plus 20 boundary assertions passed in CI. The 12-token audit found 6,124 distinct shared windows, 239 cross-writer page pairs, 148 affected pages and 29 affected writers. The 24-token audit found 5,294 shared windows, 207 pairs and 140 affected pages. Both thresholds leave two writer components (29 and 1 writers). Do not use a naive writer split to claim independent text generalization. Keep this corpus as an exploratory stress test until a new independently sourced, sufficiently diverse holdout is established. No assertion about overlap with pretrained model data is made.


## Candidate notebook corpus: metadata-only admission

Source: https://huggingface.co/datasets/ai-forever/school_notebooks_RU (MIT as declared in dataset card). Raster notebook pages, not pen trajectories. Pinned test annotation revision a10cd26104f054dc116a9dbc4a29c34b494eb9ae, 14,388,781 bytes, SHA-256 5f79f099af410328ce563a424faac3c69170fcd42f89d9d0c65f02a3ffc46018 (publisher's file pointer). Full dataset is about 3.06 GB. Do not execute the upstream loader or download images automatically. The local metadata probe validates size/hash, COCO IDs and cross-page exact normalized text repeats, and emits aggregate counts only. Run `python tests/probe_school_notebooks.py --selftest` or provide the pinned file via `--annotations ... --output ...`. Local Python selftest passed 200 scale scenarios and fixed malformed-ID/privacy cases. Real file download unavailable in current environment; parser compatibility with actual translation schema, writer identity, image overlap and pretraining overlap remain unverified. No new accuracy claim or training.

Other candidates: HKR (https://github.com/abdoelsayed2016/HKR_Dataset) is raster data and lists CC BY-NC-ND 4.0; do not assume commercial redistribution or derivative-model rights. Russian Handwritings Tracked (https://data.mendeley.com/datasets/3h6h5d7xg2/1) is the existing narrow digital-ink source, not a new independent corpus. The public Cyrillic Handwriting Dataset (https://zackpashkin.github.io/Cyrillic-Handwriting-Dataset/) contains word/phrase images, not stroke sequences; writer grouping requires verification. The Limerencii russian-handwriting-ocr dataset card lacks an explicit license and reports many repeated texts, so exclude it from the training pipeline pending provenance and license verification.


### Verified school notebook metadata

Run [47703729576](https://github.com/Caprifan2078/InkMind/actions/runs/47703729576) verified the pinned file and passed 400 synthetic loop scenarios. Actual counts: 150 pages, 34,670 annotation rows, all missing optional polygon IDs, 26,864 Russian-text annotations (146,089 normalized characters), 11,251 unique normalized texts, 2,892 texts repeated across pages, no exact annotation of five or more words repeated across pages. This last result is not a passage-level audit; separate word/line polygons can hide shared passages. Writer identity and model training overlap remain unknown. Next admission gate records geometry status per Russian-text category, with unknown image dimensions explicitly separate. Polygon validity alone cannot establish correct segmentation or OCR accuracy. No image download or model promotion.


### Verified two-split annotation audit

Run [47704563545](https://github.com/Caprifan2078/InkMind/actions/runs/47704563545) passed all four groups of 200 synthetic scenarios. Test: 150 pages, 34,670 annotations, 26,864 Russian-text polygons, all geometrically valid by the limited checker. Validation: 150 pages, 34,623 annotations, 26,731 Russian-text polygons, all geometrically valid. Across splits: 0 shared exact normalized filenames, 3,282 shared normalized annotation texts, 1 multiword text, 0 texts of five or more words. Neither image-byte uniqueness nor writer independence is established. Geometry checks do not certify segmentation correctness.

The opt-in remote ZIP index probe is bounded to 64 MiB of requested range bytes, requires exact HTTP 206 responses and consistent total size, and never writes images or names into reports. Local rerun of committed script passed 500 random seek/read scenarios plus extraction and invalid-response guards; synthetic archive index required 533 requested bytes of 1,049,108 total. The local remote attempt failed at DNS resolution. A separate short CI tests server behavior; no full-archive hash, image extraction, or OCR result from the actual archive has been verified yet.


### OCR decision record: Medium and native reading order

The frozen Medium recognizer (revision 4f35024ef590b24c12101abfa5184c7fbb5f7299, SHA-256 997e543cc73c2f99935fce99a79a74a5165602c816e15cf2b3e923e5a3420ac0, 62,764,959 bytes) improved exact crop recognition from 37/240 to 137/240 on validation ([47740484433](https://github.com/Caprifan2078/InkMind/actions/runs/47740484433)) and from 22/240 to 117/240 on test ([47740767001](https://github.com/Caprifan2078/InkMind/actions/runs/47740767001)). Test Tiny baseline was previously observed. Masking worsened validation CER from 37.62% to 52.71%; do not enable. Six-page isolated Linux measurements ([47741814321](https://github.com/Caprifan2078/InkMind/actions/runs/47741814321)): Tiny/Medium peak RSS 686652/767316 KiB; subsequent five-page median 498.24/3825.33 ms. Not Android measurements.

Reading order confirmation ([47742670439](https://github.com/Caprifan2078/InkMind/actions/runs/47742670439)): 36 pages, 28 writers, excludes 18 discovery pages. Native versus geometric grouping: 10,167 versus 19,211 character edits over 39,879 reference characters (CER 25.49% vs 48.17%); 3,328 versus 4,317 word edits over 5,760 reference words (WER 57.78% vs 74.95%). Identical word multiset on all 36 pages. Native order had lower WER on 25 pages, equal on 8, higher on 3. Native is the default in the research preview only; geometric alternative is explicit and suppressed if it drops/adds tokens or repeats the same order. No claim of independent writers or pretraining, no production engine change. Earlier ZIP-index CI [47705097195](https://github.com/Caprifan2078/InkMind/actions/runs/47705097195) confirmed actual range support, 3,714 images, 550,483 requested bytes to inspect a 2,877,174,569-byte archive. Subsequent crop runs extracted real images with bounded access; no complete ZIP hash verified.

Experimental local command (requires existing pinned detector and recognizer weights and the previously pinned Python dependencies): `python tests/photo_ocr_preview.py --image local.jpg --det det.onnx --rec medium.onnx --output new-result.json`. Script accepts local inputs, checks model hashes, limits image size, returns native OCR text and optional token-preserving alternative, and refuses to overwrite an existing report. This is a research CLI, not an APK feature. CI fixtures are pending; no mobile validation or new model training.

## Detector geometry pilot — 2026-12-07

The conservative horizontal projection rejected all four real validation pages (582 eligible word boxes). Added detector-only PP-OCRv6 Tiny evaluation on exactly those four pages followed by eight additional deterministic validation pages. Bounding-box and stricter quadrilateral coverage are reported separately; 95% coverage requires one detector region, not the union of split fragments. Uses existing pinned detector and recognition package only for engine construction; no recognition inference, training, reading-order or deployment claim. Local 500 randomized geometry cases plus rotated, split, duplicate, invalid, empty and twelve-page fake-engine adapter passed on OpenCV 4.13.0 / NumPy 2.3.5. CI uses pinned 4.11 / 1.26 and actual detector. Reference: https://rapidai.github.io/RapidOCRDocs/main/en/install_usage/rapidocr/usage/ (detector-only TextDetOutput.boxes). Previous contrast result 47908476004: raw 170, color 165, gray 168 errors / 1385; mixed individual regressions, retain raw. Real detector results pending; no automatic promotion.

Detector pilot 47916383833 succeeded: same four pages (582 boxes) AABB95 403/582, polygon95 294/582; all twelve pages (2051 boxes) AABB95 1237/2051, polygon50 1727/2051, polygon80 1441/2051, polygon95 926/2051; no empty pages, no fully covered page, median detector-only 572 ms all pages. This is geometry, not OCR accuracy. Added two fixed oriented padding candidates (long/short gains 1.04/1.12 and 1.08/1.24), one detector inference per page, report collision pairs (intersection >=20% smaller region), outside-page area, duplicate coverage, paired pages, expansion timing; fallback counted. Local 500 rotated quads x2 and 500 geometry cases + 12-page fake-adapter integration passed, exact local blobs verified. No candidate promoted before real recognition/geometry evidence.

## Paired padding OCR experiment

Geometry CI 47917136784 showed strict word-box coverage 45.15% raw, 58.41% pad12, 68.31% pad24 on 2051 boxes; collision pairs 201/298/355. Added a nine-page exploratory HWR200 OCR comparison with fixed detector regions and Medium weights; raw and padded paths share the same perspective warp and recognition adapter, no ground-truth ordering; native pipeline baseline and adapter parity separately measured. Uses previously observed pages, no blind evaluation, no automatic promotion. Local runtime not yet tested with real model; CI runs synthetic adapter selftest then pinned inference. Reuses the existing page workflow rather than adding another duplicate model download.

Native settings follow-up: padding OCR regressed (37.05% native, 38.35% raw adapter, 41.80% pad12, 47.83% pad24). Evaluate tighter DB unclip=1.2 and no dilation separately on the same nine previously observed pages, through the unchanged native recognition/crop pipeline. RapidOCR parameter reference: https://rapidai.github.io/RapidOCRDocs/main/install_usage/rapidocr/parameters/ . Local synthetic scoring/rotation/no-evidence tests passed; pinned real inference pending. No promotion.

## Detector profile confirmation

Exploratory nine-page results: native CER37.05%, tight35.67%, no dilation35.86%. Frozen two candidates and baseline. Confirmation selects 18 pages (six per scan/dark/light) excluding the explicit 18 discovery and 36 order-confirmation pages. Deterministic filename hash, prefer distinct writers per condition; no ground-truth selection. Report per-condition CER/WER and writer-paired error changes as well as overall. Same corpus, not writer/passage-independent, possible prior broad benchmark exposure. No automatic promotion. Synthetic selection/scoring test wired to CI. Native settings experiment 47928798164 remains prior reference.
