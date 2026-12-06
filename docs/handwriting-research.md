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
