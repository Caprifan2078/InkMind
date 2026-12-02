# Russian digital ink benchmark

Use UTF-8 JSONL at tests/corpus/russian-ink.jsonl. Each record:
{"id":"unique","text":"эталон текста","kind":"human","style":"messy","writer_id":"anonymous-id","source":"dataset URL","license":"dataset license","width":400,"height":80,"strokes":[[[10,20,0],[20,25,30]]]}
Example is a format illustration, not a valid reference handwriting sample.
Each point is x,y,t in milliseconds. Timestamps must be nondecreasing across strokes. Coordinates and writing area must use consistent units. Do not pass reference text as pre_context; optional pre_context must only contain independently available preceding text.
Use a held-out corpus of real connected Russian handwriting, split by writer. Label derived samples augmented, invented samples synthetic. Never call repeated or augmented symbols independent real words. Report group sizes and error coverage separately.
Goal: 100000 reference words, with neat/ordinary/messy/fast strata 20000/30000/30000/20000. Exact allocation is a target, not enforced yet. Keep corpus outside public Git unless redistribution is licensed; local device testing is supported via bash tests/run_ink_benchmark.sh after placing the file at the expected path.
The ML Kit instrumentation measures the native recognizer, not end-to-end web segmentation or autocorrection. Without a corpus it only downloads the model and calls recognition once on an artificial stroke.
The Python self-test uses invented predictions solely to verify the scoring algorithm; it is not handwriting recognition.
Candidate sources: https://data.mendeley.com/datasets/3h6h5d7xg2/1 (character trajectories, not connected words); https://huggingface.co/datasets/AntiplagiatCompany/HWR200 (images, not trajectories). Verify licensing and format before use.
Long benchmarks may need sharding to fit CI runtime. Do not count unprocessed words as correct or claim full accuracy from a partial report.
