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
