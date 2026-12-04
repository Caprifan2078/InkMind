# InkMind PARSeq Russian handwriting experiment

Research-only benchmark of a pinned 24.2M-parameter PARSeq-S Cyrillic handwriting recognizer against the existing ML Kit baseline on the same real digital-ink samples.

Model checkpoint: Hukyl/parseq-s-cyrillic-handwritten, pinned revision 7ee349c4aa082a3ea6a694263b329ae613ce4dcd, SHA-256 740c14f3eb61c97faa652a26a8c3f3521fcc9d8a8b202cd2be38aa838161799c. The published model card reports 92.6% exact match on its own in-mix validation split; that figure is not a result on InkMind data.

The benchmark:
- Loads weights with torch.load(weights_only=True) only; unsafe pickle fallback is prohibited.
- Verifies checkpoint SHA-256, charset fingerprint and strict model state loading.
- Uses the pinned Apache-2.0 PARSeq reference code and the checkpoint's 48x512 RGB preprocessing.
- Tests six antialiased pen-rendering variants.
- Selects a variant only on validation groups, then reports writer-held-out and unseen-word-held-out test results against ML Kit.
- Does not deploy or package the model.

License: checkpoint weights CC BY-SA 4.0, requiring attribution and share-alike for redistribution or adaptations. Attribution: Hukyl, PARSeq-S Cyrillic Handwritten; training sources include UkrHandwritten (CC BY-SA 4.0), Cyrillic Handwriting Dataset (CC0), school_notebooks_RU (MIT), pumb-ai/synthetic-cyrillic-large (Apache-2.0), and nastyboget/synthetic_cyrillic_large (MIT). PARSeq reference code by Darwin Bautista and Rowel Atienza is Apache-2.0. Review the upstream model card and each source dataset's terms before any distribution.
