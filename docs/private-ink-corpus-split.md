# Local handwriting corpus partition

Use only handwriting you have permission to process. InkMind's verified JSONL export contains real manually transcribed lines and stroke coordinates, not automatic ground truth. Keep private records off Git and CI. The research tool is separate from the app and does not train a model.

Audit (no output data):
```bash
python tests/plan_private_ink_split.py /private/author01.jsonl /private/author02.jsonl --language ru --authorized-local-use
```

To create a new private split directory, add `--output /private/new-split`. Do not reuse the output path. Read only a complete output containing the COMPLETE marker. On POSIX, the directory/files use owner-only permissions; this is not encryption and Windows ACLs are unverified. Keep the same anonymous writer identifier across sessions and languages. Do not assign multiple people the same ID.

Author groups are stable by versioned hash. Text normalization deliberately collapses case, punctuation and ё/е for overlap screening only. Exact full references and identical five-token windows within a line are isolated, prioritizing test then validation. Scale/translation-normalized quantized stroke duplicates and conflicting labels are excluded. Word novelty is reported separately; common tokens may still cross splits. Adding data can remove lower-priority overlapping rows; freeze a complete snapshot before a training study. This does not certify near-duplicate exclusion, real writer identity, or enough diversity for a release. Small sets fail the research publication gate (train 3 authors/30 rows/20 unique references, validation and test each 2 authors/10 rows/8 unique references). Use private personal adaptation separately when only one author is available.
