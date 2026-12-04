# PARSeq cross-engine follow-up, 2026-12-05

Offline reanalysis of actual CI artifacts: PARSeq run 47376059800 (artifact 15863350198) and ML Kit predictions from run 47346231284 (artifact 15849466610).

318 unique real trajectories; 13 writers, 9 repeated words. Normalization matches ink_benchmark.prediction_words (NFC, lowercase, retain all alphabetic tokens and numbers). Reconstruct the same stable group partitions, verify baseline counts against original report. For each trace, take the most frequent prediction across six fixed PARSeq rendering variants. Candidate must differ from ML Kit top-1, equal h96_pen4 prediction, and be in ML Kit's original candidate list. Search threshold {.85,.9,.95,.97}, quorum {4,5,6}, optional original-candidate constraint on validation only. Maximize fixes minus harms, then minimize harms and changes. Both partitions selected threshold .85, quorum 5, require existing ML Kit candidate.

| Split | Validation fixes/harms | Held-out ML Kit | Held-out fusion | Held-out fixes/harms | Changed |
|---|---:|---:|---:|---:|---:|
| Writer groups (111/207) | 4/0 | 148/207 | 154/207 | 11/5 | 19 |
| Word groups (101/217) | 10/1 | 174/217 | 175/217 | 5/4 | 9 |

No automatic replacement: harm is unacceptable relative to the small gain, and the nine-word corpus is limited. The candidate already occurs in the ML Kit alternative list; six extra OCR passes are expensive and the checkpoint has share-alike licensing. Do not deploy this model or claim broad handwriting gains. Next evaluation should measure candidate-ranking improvements on a much broader real corpus.
