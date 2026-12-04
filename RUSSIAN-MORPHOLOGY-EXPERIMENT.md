# Russian morphology candidate-ranking experiment

Research-only test of pymorphy3/OpenCorpora and wordfreq as a conservative ranker over candidates already returned by ML Kit geometry passes. It never generates new words, and never auto-corrects outside the existing candidate list.

- Holdout by writer and by unseen word.
- Rule selection occurs only on validation groups.
- Test metrics report fixes, harms, changed outputs and candidate-union coverage.
- No dictionary files or generated lexicons are committed or bundled.

pymorphy3 code is MIT; pymorphy3-dicts-ru dictionary data is CC BY-SA. wordfreq frequency data is CC BY-SA 4.0. These datasets are installed only in the CI research environment. Review upstream terms before redistributing derived dictionary data.
