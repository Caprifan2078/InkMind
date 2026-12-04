"""Research-only morphological re-ranking of existing ML Kit candidates.

No words are generated. Never auto-deploy a rule based on test labels. Uses
OpenCorpora-derived dictionary and wordfreq data only inside the CI runner.
"""
import argparse
import collections
import hashlib
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from pymorphy3 import MorphAnalyzer
from wordfreq import zipf_frequency

from ink_benchmark import load, prediction_words
from ink_training_integrity import deduplicate

VARIANTS = ("denseGeometry", "localWritingArea")
RULES = (
    ("baseline", 0.0, 0.0, 0.0, 0.0, 1),
    ("known_025", 0.25, 0.0, 0.0, 0.10, 1),
    ("known_050", 0.50, 0.0, 0.0, 0.15, 1),
    ("parse_025", 0.0, 0.25, 0.0, 0.10, 1),
    ("frequency_025", 0.0, 0.0, 0.25, 0.10, 1),
    ("combined_025", 0.25, 0.25, 0.25, 0.15, 1),
    ("combined_050", 0.50, 0.50, 0.50, 0.25, 1),
    ("consensus_known", 0.35, 0.20, 0.20, 0.10, 2),
)

def single_word(value):
    text = unicodedata.normalize("NFC", str(value)).strip().casefold()
    return text if re.fullmatch(r"[а-яё]{2,40}", text) else None

def build_features(record, morph, frequency):
    base = single_word(record.get("prediction", ""))
    if not base or "error" in record:
        return {"base": base, "candidates": {}, "union": set()}
    passes = [record]
    variants = record.get("variants", {})
    if isinstance(variants, dict):
        passes.extend(variants.get(name, {}) for name in VARIANTS)
    votes = collections.Counter()
    support = collections.Counter()
    rank = collections.Counter()
    raw = {}
    union = set()
    for items in passes:
        if not isinstance(items, dict) or "error" in items:
            continue
        values = items.get("candidates", [])
        if not isinstance(values, list):
            values = []
        ordered = []
        seen = set()
        for value in [items.get("prediction", ""), *values[:5]]:
            key = single_word(value)
            if not key or key in seen:
                continue
            seen.add(key)
            ordered.append((key, value))
            union.add(key)
            raw.setdefault(key, value)
            support[key] += 1
            rank[key] += 1.0 / len(ordered)
            if len(ordered) == 1:
                votes[key] += 1
            if len(ordered) == 5:
                break
    features = {}
    for key in union:
        known = bool(morph.word_is_known(key))
        parses = morph.parse(key)
        parse_score = max((float(p.score) for p in parses), default=0.0)
        zipf = max(0.0, min(1.0, (float(frequency(key)) - 2.0) / 4.0))
        features[key] = {
            "text": raw[key],
            "top_votes": int(votes[key]),
            "support": int(support[key]),
            "rank": float(rank[key]),
            "known": known,
            "parse_score": parse_score,
            "frequency": zipf,
        }
    return {"base": base, "candidates": features, "union": union}

def propose(record, rule, features):
    name, known_weight, parse_weight, freq_weight, margin, min_support = rule
    base = features["base"]
    if name == "baseline" or not base or base not in features["candidates"]:
        return record.get("prediction", "")
    values = features["candidates"]
    def score(key):
        item = values[key]
        return (
            0.8 * item["top_votes"] +
            0.15 * item["support"] +
            0.05 * item["rank"] +
            known_weight * float(item["known"]) +
            parse_weight * item["parse_score"] +
            freq_weight * item["frequency"]
        )
    choices = [key for key, item in values.items()
               if key != base and item["support"] >= min_support]
    if not choices:
        return record.get("prediction", "")
    best = max(choices, key=lambda key: (
        score(key), values[key]["top_votes"], values[key]["support"], key
    ))
    if score(best) <= score(base) + margin:
        return record.get("prediction", "")
    return values[best]["text"]

def measure(rows, predictions, features, rule):
    c = collections.Counter()
    for row in rows:
        rec = predictions.get(row["id"], {})
        base = rec.get("prediction", "") if isinstance(rec, dict) and "error" not in rec else ""
        out = propose(rec, rule, features[row["id"]])
        truth = prediction_words(row["text"])
        a = prediction_words(base) == truth
        b = prediction_words(out) == truth
        c["samples"] += 1
        c["baseline_correct"] += a
        c["correct"] += b
        c["fixed"] += (not a) and b
        c["harmed"] += a and (not b)
        c["changed"] += out != base
        c["candidate_union_oracle"] += len(truth) == 1 and truth[0] in features[row["id"]]["union"]
    n = c["samples"]
    if not n:
        raise ValueError("Empty split")
    return dict(c, accuracy=c["correct"] / n,
                baseline_accuracy=c["baseline_correct"] / n,
                oracle_rate=c["candidate_union_oracle"] / n)

def experiment(rows, predictions, features, field):
    def group(row):
        return row["writer_id"] if field == "writer_id" else " ".join(prediction_words(row["text"]))
    groups = sorted({group(r) for r in rows},
                    key=lambda key: hashlib.sha256(("morph-prior-v1:" + field + ":" + key).encode()).hexdigest())
    if len(groups) < 5:
        raise ValueError("Not enough independent holdout groups")
    n_val = max(1, len(groups) // 3)
    validation_groups = set(groups[:n_val])
    validation = [r for r in rows if group(r) in validation_groups]
    test = [r for r in rows if group(r) not in validation_groups]
    results = [{"rule": rule[0], "metrics": measure(validation, predictions, features, rule)}
               for rule in RULES]
    qualified = [i for i, result in enumerate(results)
                 if result["metrics"]["fixed"] > 0 and result["metrics"]["harmed"] == 0]
    best = max(qualified, key=lambda i: (
        results[i]["metrics"]["correct"],
        -results[i]["metrics"]["changed"],
        -i,
    )) if qualified else 0
    selected = RULES[best]
    return {
        "partition": field,
        "validation_groups": len(validation_groups),
        "test_groups": len(groups) - len(validation_groups),
        "validation": results,
        "selected_rule": selected[0],
        "test": measure(test, predictions, features, selected),
        "baseline": measure(test, predictions, features, RULES[0]),
    }

def selftest():
    morph = MorphAnalyzer(lang="ru")
    assert morph.word_is_known("съешь")
    assert morph.word_is_known("слово")
    assert not morph.word_is_known("абвгджз")
    rows = [{"id": str(i), "writer_id": "w" + str(i % 5), "text": "слово" + str(i % 7)}
            for i in range(35)]
    val = sorted({r["writer_id"] for r in rows})
    assert len(val) == 5
    print("PASS: Russian morphology dictionary, known/unknown words and split fixtures")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--corpus")
    parser.add_argument("--predictions")
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return
    if not args.corpus or not args.predictions or not args.output:
        parser.error("corpus, predictions and output are required")
    morph = MorphAnalyzer(lang="ru")
    @lru_cache(maxsize=16384)
    def frequency(word):
        return zipf_frequency(word, "ru")
    rows, integrity = deduplicate([
        row for row in load(args.corpus).values()
        if row.get("kind") == "human" and row.get("language", "ru") == "ru"
    ])
    predictions = load(args.predictions)
    if not rows or any(row["id"] not in predictions for row in rows):
        raise ValueError("Missing benchmark records")
    features = {row["id"]: build_features(predictions[row["id"]], morph, frequency) for row in rows}
    report = {
        "scope": "Exploratory candidate-only morphology prior; no word generation and no deployment.",
        "dataset": {"samples": len(rows), "writers": len({r["writer_id"] for r in rows}),
                    "unique_words": len({single_word(r["text"]) for r in rows}), "integrity": integrity},
        "dictionary": {"engine": "pymorphy3 2.0.6", "data": "pymorphy3-dicts-ru 2.4.417150.4580142",
                       "code_license": "MIT", "dictionary_license": "CC BY-SA; research environment only"},
        "word_frequency": {"package": "wordfreq 3.1.1", "data_license": "CC BY-SA 4.0"},
        "writer_holdout": experiment(rows, predictions, features, "writer_id"),
        "word_holdout": experiment(rows, predictions, features, "text"),
        "note": "The dictionary is used only to rank candidates already returned by ML Kit geometry passes. Proper names and unknown words are not generated or silently corrected.",
    }
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("INK_MORPHOLOGY_AB", json.dumps({
        "samples": report["dataset"]["samples"],
        "writer_holdout": report["writer_holdout"],
        "word_holdout": report["word_holdout"],
    }, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
