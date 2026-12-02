# Human handwriting benchmark (research only)

Russian: Dmitriy Yatsenko and Konstantin Smirnov, Russian Handwritings Tracked, DOI 10.17632/3h6h5d7xg2.1, CC BY 4.0. Pin c6629026b1fdef51fd08e3d2fddffd82f97e60a5. Whole pangram words written by people, not individual glyphs. Pen lifts inferred from time gaps and spatial jumps (scanner records no explicit lift). Do not label every word as verified cursive.

English: Atsunobu Kotani, Stefanie Tellex, James Tompkin, Generating Handwriting via Decoupled Style Descriptors, ECCV 2020, BRUSH. Noncommercial research only; test-run use, no raw corpus redistribution or production bundling. Original recordings, multiword lines, recorded end-of-stroke flags, timestamps approximated at 10 ms as documented. A failed download or format conversion is reported as unavailable. No synthetic replacement.

Only geometry, timing, language and writing area are given to ML Kit. Reference is used afterwards to calculate top-1 CER, WER, exact matching and failed requests. NFC/whitespace normalization; case and punctuation retained. Public artifact contains numeric metrics and anonymous sample identifiers, not source text or strokes. Sample counts and author diversity are shown separately. No claim of representative accuracy across all human handwriting. Neither corpus changes ML Kit model weights.

## Expanded paired run
All available Russian whole-word recordings; up to 500 original English lines from 100 seeded authors. Three paths per sample: direct, actual editor whole-page mode, and actual editor line segmentation via CorpusCore/nextRecognition. Top-candidate errors are primary; single-line oracle is diagnostic, not model accuracy. Results paired by anonymous ID, strict and case-folded CER, writer-macro CER and p95 latency. Both languages required. No sample-specific correction or mode choice.

## 0.26.5 single-line mode
The old line splitter falsely split 20/333 Russian word recordings and 123/500 English line recordings. A new explicit single-line mode preserves every stroke, normalizes input to a 100-unit height plus padding, preserves aspect ratio and relative time, and leaves original ink untouched. Old modes remain available; this is not a new default for full pages. The fourth paired mode tests the real editor path, not an oracle. The previous benchmark informed its design, so the repeated corpus is a regression set, not independent validation.

## 0.26.6 cautious line mode
Opt-in experimental whitespace-based grouping. Original pen strokes never split or modified. A new row needs clear vertical separation and horizontal overlap; punctuation-only bands attach to neighbors. Overlapping/ambiguous layouts may stay merged. BRUSH additional authors not in the original 100-writer sample are reported separately. Composed pages translate original human stroke lines into three rows; these are layout stress fixtures, not independently recorded paragraphs. They are excluded from original line CER and WER. Russian corpus remains nine words, not continuous lectures. No claim of independent Russian validation.

## 0.26.7
Linked-band grouping avoids repeated array splices and copying. Differential checks against the prior algorithm (5,000 randomized geometries), 20,000 isolated strokes and 100,000 normalized points run in Android CI. The handwriting report validates every expected sample/mode pair and metadata, then checks the validated single-line path on the original regression cohort against the same-run direct SDK baseline (maximum +0.5 percentage points CER, no extra failed requests). This gate detects regressions, not general model accuracy. Experimental smart remains opt-in.

## 0.26.8 selected recognition
The selected-ink button uses only selected live pen strokes in original order, ignores markers and objects, and uses the cautious line mode. It appends reviewed text without replacing the entire page. The review warns if original pen strokes changed while inference ran; a full render cancels any transient drawing gesture. The emulator test checks the real editor's batch construction and review commit with synthetic geometry and intercepted first inference dispatch; it is not a new ML Kit accuracy measurement.

## 0.26.9 review safety
Choosing an alternative updates only generated lines that are still unchanged, preserves unrelated hand edits and refuses ambiguous changes without discarding text. History can restore the previous transcript only when the current transcript exactly matches the last applied result; the handwriting and history stay intact. Pure JS checks plus a real WebView UI test are included. This is a correction workflow improvement, not a change in ML Kit accuracy.

## 0.27.0 explicit personal learning
The review can propose lowercase RU/EN exact word substitutions only when one token per aligned line changed, surrounding text including numbers is unchanged, and edit distance is at most two. Users must explicitly check each rule and apply the review. Candidates are revalidated on commit; existing rules are never overwritten, conflicting proposals are excluded, and size limits are enforced. The dictionary remains local and uses the existing exact-match correction pipeline; ML Kit weights are not trained. Tests cover refusal, cancellation, stale drafts, opt-in and persistence after process restart.

## 10k word scale test
Separate research workflow: at least 10,000 lexical word tokens in original English BRUSH multiword handwriting, balanced across authors, with no duplicated recording, no synthetic text or composed pages. Three paths per recording (direct, single and smart). The number of original reference words is counted once, not multiplied by modes; whitespace-token WER denominator is recorded separately. Russian digital-ink remains limited to the available whole words, and is explicitly marked below target. New recordings are distinguished from the earlier five-per-writer cohort; they are not independent writers. A report refuses to pass English coverage if the minimum is not reached. Research only; no dataset in the user APK.
