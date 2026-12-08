# Notebook handwriting intake and calligraphy controls

Research only, not a feature release. No app UI, default recognizer or trained weights changed.

## Evidence and sources
- Xournal++: https://github.com/xournalpp/xournalpp — gzip XML format.
- Xournal++ HTR benchmark: https://huggingface.co/datasets/PellelNitram/xournalpp_htr_benchmark — seven annotated electronic documents; the model card reports 406 words from seven writers. No explicit data license confirmed; do not download for training or redistribute. Stroke-index conventions are described at https://github.com/PellelNitram/xournalpp_htr/blob/master/docs/ADRs/004_ground_truth_schema.md. The converter is independently written, not copied from that project. It is a restricted subset, not a complete Xournal parser.
- https://huggingface.co/datasets/finnbusse/handwriting-v1 — 778 German stylus samples, publisher declares MIT. No Russian coverage or verified writer partition; do not count as Russian evaluation.
- https://github.com/GoodNotes/GNHK-dataset — CC BY 4.0 English photos, not digital pen trajectories.
- Marck Script, Bad Script and Caveat: https://github.com/google/fonts/tree/1179807583d55291a13604e30b6affd988d08bb4/ofl — individual SIL OFL 1.1 files and font blobs pinned. Rendered controls are synthetic; no private data or font files uploaded as artifacts.
- Meshk Cyrillic guides: https://trymeshk.com/ru/writing-systems/cyrillic — educational inspiration only, stroke asset license unconfirmed. No copying.

## Local collection protocol
Obtain explicit permission from each author; use anonymous writer IDs. Ask writers to complete original exercises in the five lesson groups at natural speed, repeat on another day and add genuinely free-form lecture notes. Keep the same writer ID across sessions. Preserve pen-up boundaries; Xournal++ does not preserve measured timing, so the generated t field is an ordinal only. Exclude these records from timing-sensitive training and validation. Split by writer, source document and text before any augmentation. Keep private records outside Git, do not upload them to Actions or train automatically.

The local converter expects a gzip XML .xopp/.xoj and a fully annotated .gt.json with source SHA-256, page/layer/stroke references and one-word labels. External backgrounds and images are not opened. Non-pen word references, duplicate/missing references, wrong hashes, oversized files and XML DTD/entities are rejected. Only Cyrillic or Latin monolingual word subsets are emitted. It requires the user to declare both human input and local-use authorization; that is an assertion, not an automatic authenticity check. Hard-link publication is atomic on a supporting same-volume filesystem; Windows and non-hardlink filesystems are not tested.

Example (paths outside the repository):
    python tests/import_xournal_words.py --document /private/notes.xopp --annotations /private/notes.gt.json --writer writer_01 --language ru --authorized-local-use --human-ink --output /private/words.jsonl

## Tests and next gate
Local: 500 valid fixture imports, 3000 malformed annotation refusals, private atomic output and bounded gzip/XML guards. 52 original prompts covering all 66 Cyrillic letter forms and ten digits, 104 geometry renders using the system font. Actual pinned font/ONNX execution is a separate CI check, not a measured result yet. Real authorized external notes and physical pen input have not been tested. Do not mix synthetic control CER with human accuracy. Do not promote any weights without a writer-disjoint human evaluation.

## 2026-12-08 measured checkpoints
- Fusion PR #133, b9360389, CI 47990205797: 318 retained samples, 13 writers, 9 word types. ML Kit 243/318, joint calibrated fusion 242/318 (one harmed, zero fixed); keep baseline. Image-only pen widths 2/4/6: 96/99/72 exact, 10 unsupported per width. Union oracle 284/318 includes existing candidates; marginal contribution is not established. No automatic promotion. Initial b5496f6 failed before inference because the model verification module was absent on this branch; standalone pinned verification fixed it.
- Curriculum 6f62bdab, CI 47990655923: all 312 synthetic font inputs processed. Marck Script 30/446 and 34/446 CER errors; Bad Script 33/446 and 38/446; Caveat 22/446 and 23/446. No empty outputs, unsupported cases or human accuracy claim. Importer synthetic fixtures also passed in CI.
- Added real-format-only audit of https://github.com/xournalpp/xournalpp-examples/blob/6aaf99756b0cc6a9d600b72490766330601daa67/appdata/note-taking.xopp, repository CC BY-SA 4.0, exact license and file blob checks. Aggregate counts only, no original file or extracted content uploaded. No ground truth; not an OCR benchmark. Actual parsing pending new CI.

## Paired letter model experiment
Previous dd0f3f92 CI 47991113081 passed all jobs, including actual licensed Xournal demo: one page with two layers, 169 pen strokes, 6937 points. Geometry only, no transcription accuracy. Both earlier research heads fully green (8 workflows total).
New parameter-matched trajectory-only (52,669), raster-only (52,511) and paired (52,577) CNN classifiers; one common 64-step arc-length sequence and 32px raster, inferred pen-up boundaries, no time features or source-label input. Actual recorded isolated letters from Russian Handwritings Tracked (pinned CC BY 4.0 source), case folded into 33 classes. Quarantine identical normalized geometry across writers or conflicting labels. Three rotating author-disjoint train/validation/test groups; validation alone selects epoch. Local exact Python selftest on synthetic fixtures: 500 scale/translation tests, three model gradient smoke tests, all 33 classes, split and malformed checks. Matching local blob 05c38b31cb38083c5b8747f197585c53077c90f2. Real CI training pending. This tests isolated letters, not connected words, and both inputs derive from one recording. No deployment or claim of improved recognition before evaluation.
