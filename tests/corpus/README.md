# InkMind: Russian and English handwriting quality

Both languages are release priorities. A successful build or synthetic smoke test is not a quality score.

Use UTF-8 JSONL at tests/corpus/russian-ink.jsonl (language ru) or tests/corpus/english-ink.jsonl (language en; model en-US). Each record:
{"id":"unique","text":"эталон текста","language":"ru","kind":"human","style":"messy","writer_id":"anonymous-id","source":"dataset URL","license":"dataset license","width":400,"height":80,"strokes":[[[10,20,0],[20,25,30]]]}
This is a format illustration, not a handwriting sample.
Each point is x,y,t in milliseconds. Timestamps must be nondecreasing. Never use the reference text as pre_context.
Use held-out writers; distinguish human, augmented and synthetic samples. Styles: neat, ordinary, messy, fast, unknown. Unknown does not demonstrate messy-handwriting accuracy.

Targets (not achieved): 100000 real reference words per language, with neat/ordinary/messy/fast quotas 20000/30000/30000/20000. Separate word and character error rates, unprocessed words and language/style coverage. Do not let an average hide poor performance in either language.

Russian pilot: Russian Handwritings Tracked, https://doi.org/10.17632/3h6h5d7xg2.1, published CC BY 4.0 dataset. Pinned repository revision and converter in tests/import_tracked_words.py. Pangram words only; pen-up boundaries inferred from time gaps; no reliable style labels.
English candidate datasets: IAM-OnDB (https://fki.tic.heia-fr.ch/databases/iam-on-line-handwriting-database) and BRUSH (https://dsd.cs.brown.edu/). Both require respecting their research-use terms; no English human corpus is bundled or downloaded yet. Image-only corpora cannot directly benchmark Digital Ink stroke input.
Run tests/run_ink_benchmark.sh on an available emulator. Each language and the real app bridge run in separate instrumentation processes. Report partial failures; synthetic model smoke measures latency only.
Keep real private handwriting out of public Git. Large evaluations may need sharding.
