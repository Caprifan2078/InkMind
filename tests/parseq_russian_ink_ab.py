"""Research-only PARSeq-S evaluation on real Russian digital-ink traces.

The model is not deployed. Checkpoint loading is restricted to torch.load(weights_only=True)
and the checkpoint is pinned by SHA-256. Evaluation separates writer and unseen-word holdouts.
"""
import argparse
import hashlib
import json
import math
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw

from ink_benchmark import align, load, prediction_words
from ink_training_integrity import deduplicate

WEIGHTS_SHA256 = "740c14f3eb61c97faa652a26a8c3f3521fcc9d8a8b202cd2be38aa838161799c"
CHARSET_SHA256 = "d1b9161ee94eecd37cd643f944e4eb8f02644751ee56a23acac90ad0453ff976"
MODEL_REVISION = "7ee349c4aa082a3ea6a694263b329ae613ce4dcd"
PARSEQ_REVISION = "1902db043c029a7e03a3818c616c06600af574be"
VARIANTS = (
    ("h96_pen2", 96, 2),
    ("h96_pen4", 96, 4),
    ("h128_pen2", 128, 2),
    ("h128_pen4", 128, 4),
    ("h160_pen3", 160, 3),
    ("h160_pen5", 160, 5),
)

def render(strokes, target_height, pen_width):
    points = [p for stroke in strokes for p in stroke]
    if not points or len(points) > 100000:
        raise ValueError("Invalid digital-ink trace")
    xs = [float(p[0]) for p in points]
    ys = [float(p[1]) for p in points]
    if not all(math.isfinite(x) for x in xs + ys):
        raise ValueError("Non-finite stroke coordinate")
    xmin, ymin = min(xs), min(ys)
    width, height = max(xs) - xmin, max(ys) - ymin
    scale = min(target_height / max(1.0, height), 1024 / max(1.0, width))
    margin, ss = 10, 2
    out_w = max(1, math.ceil(width * scale)) + 2 * margin
    out_h = max(1, math.ceil(height * scale)) + 2 * margin
    image = Image.new("RGB", (out_w * ss, out_h * ss), "white")
    draw = ImageDraw.Draw(image)
    pen = max(1, round(pen_width * ss))
    for stroke in strokes:
        coords = [((p[0] - xmin) * scale * ss + margin * ss,
                   (p[1] - ymin) * scale * ss + margin * ss) for p in stroke]
        if len(coords) > 1:
            draw.line(coords, fill="black", width=pen, joint="curve")
        radius = pen / 2
        for x, y in (coords[0], coords[-1]):
            draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill="black")
    return image.resize((out_w, out_h), Image.Resampling.LANCZOS)

def preprocess(image):
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    interpolation = cv2.INTER_AREA if image.width > 512 or image.height > 48 else cv2.INTER_LINEAR
    resized = cv2.resize(rgb, (512, 48), interpolation=interpolation)
    values = resized.astype(np.float32) / 255.0
    values = (values - 0.5) / 0.5
    return torch.from_numpy(values.transpose(2, 0, 1)[None, ...].copy())

def load_parseq(weights_path):
    digest = hashlib.sha256(Path(weights_path).read_bytes()).hexdigest()
    if digest != WEIGHTS_SHA256:
        raise ValueError("PARSeq checkpoint SHA-256 mismatch")
    sys.path.insert(0, str(Path("_parseq").resolve()))
    from strhub.data.utils import Tokenizer
    from strhub.models.parseq.model import PARSeq
    payload = torch.load(weights_path, map_location="cpu", weights_only=True)
    if not isinstance(payload, dict) or not {"model_state", "charset", "config"}.issubset(payload):
        raise ValueError("Unexpected safe checkpoint structure")
    charset = payload["charset"]
    charset_sha = hashlib.sha256(charset.encode("utf-8")).hexdigest()
    if charset_sha != CHARSET_SHA256:
        raise ValueError("PARSeq charset fingerprint mismatch")
    cfg = payload["config"]
    if cfg.get("img_height") != 48 or cfg.get("img_width") != 512:
        raise ValueError("Unexpected PARSeq image geometry")
    tokenizer = Tokenizer(charset)
    model = PARSeq(
        num_tokens=len(tokenizer),
        max_label_length=int(cfg["max_label_length"]),
        img_size=(int(cfg["img_height"]), int(cfg["img_width"])),
        patch_size=tuple(cfg["patch_size"]),
        embed_dim=int(cfg["embed_dim"]),
        enc_num_heads=int(cfg["enc_num_heads"]),
        enc_mlp_ratio=int(cfg["enc_mlp_ratio"]),
        enc_depth=int(cfg["enc_depth"]),
        dec_num_heads=int(cfg["dec_num_heads"]),
        dec_mlp_ratio=int(cfg["dec_mlp_ratio"]),
        dec_depth=int(cfg["dec_depth"]),
        decode_ar=bool(cfg["decode_ar"]),
        refine_iters=int(cfg["refine_iters"]),
        dropout=float(cfg["dropout"]),
    )
    model.load_state_dict(payload["model_state"], strict=True)
    model.eval()
    model.to("cpu")
    params = sum(p.numel() for p in model.parameters())
    if params != 24213353:
        raise ValueError(f"Unexpected parameter count: {params}")
    provenance = {
        "repository": "Hukyl/parseq-s-cyrillic-handwritten",
        "revision": MODEL_REVISION,
        "weights_sha256": digest,
        "license": "CC-BY-SA-4.0",
        "charset_sha256": charset_sha,
        "parameters": params,
        "config": cfg,
        "code_repository": "baudm/parseq",
        "code_revision": PARSEQ_REVISION,
        "code_license": "Apache-2.0",
    }
    return model, tokenizer, provenance

def predict(model, tokenizer, image):
    tensor = preprocess(image)
    with torch.inference_mode():
        logits = model(tokenizer, tensor)
        probs = logits.softmax(-1)
        labels, confidences = tokenizer.decode(probs)
    confidence = float(confidences[0].mean().item()) if confidences and len(confidences[0]) else 0.0
    return labels[0], confidence

def stable_split(rows, field):
    def group(row):
        if field == "writer_id":
            return row["writer_id"]
        return " ".join(prediction_words(row["text"]))
    groups = sorted({group(r) for r in rows},
                    key=lambda x: hashlib.sha256(("parseq-holdout-v1:" + field + ":" + x).encode()).hexdigest())
    if len(groups) < 5:
        raise ValueError(f"Not enough independent {field} groups")
    n_val = max(1, len(groups) // 3)
    val_groups = set(groups[:n_val])
    validation = [r for r in rows if group(r) in val_groups]
    test = [r for r in rows if group(r) not in val_groups]
    if not validation or not test:
        raise ValueError("Empty validation or test partition")
    return validation, test, len(val_groups), len(groups) - len(val_groups)

def score(rows, predictions):
    exact = word_errors = ref_words = char_errors = ref_chars = 0
    confidences, latencies = [], []
    for row in rows:
        truth = prediction_words(row["text"])
        rec = predictions.get(row["id"], {})
        pred = prediction_words(rec.get("prediction", "")) if isinstance(rec, dict) else []
        sub, delete, insert = align(truth, pred)
        word_errors += sub + delete + insert
        ref_words += len(truth)
        exact += pred == truth
        ref_text, pred_text = list(" ".join(truth)), list(" ".join(pred))
        cs, cd, ci = align(ref_text, pred_text)
        char_errors += cs + cd + ci
        ref_chars += len(ref_text)
        if isinstance(rec, dict):
            if isinstance(rec.get("confidence"), (int, float)):
                confidences.append(float(rec["confidence"]))
            if isinstance(rec.get("ms"), (int, float)):
                latencies.append(float(rec["ms"]))
    n = len(rows)
    return {
        "samples": n,
        "reference_words": ref_words,
        "exact_correct": exact,
        "exact_accuracy": exact / n if n else None,
        "wer": word_errors / ref_words if ref_words else None,
        "cer": char_errors / ref_chars if ref_chars else None,
        "mean_confidence": statistics.fmean(confidences) if confidences else None,
        "p95_ms": float(np.percentile(latencies, 95)) if latencies else None,
    }

def paired(rows, baseline, candidate):
    fixed = harmed = union = 0
    for row in rows:
        truth = prediction_words(row["text"])
        b = prediction_words(baseline.get(row["id"], {}).get("prediction", ""))
        c = prediction_words(candidate.get(row["id"], {}).get("prediction", ""))
        bc, cc = b == truth, c == truth
        fixed += (not bc) and cc
        harmed += bc and (not cc)
        union += bc or cc
    return {"fixed": fixed, "harmed": harmed, "candidate_union_correct": union,
            "candidate_union_rate": union / len(rows) if rows else None}

def evaluate_partition(rows, baseline, predictions, field):
    validation, test, val_groups, test_groups = stable_split(rows, field)
    validation_by_variant = {
        name: score(validation, predictions[name]) for name, _, _ in VARIANTS
    }
    best = sorted(
        validation_by_variant,
        key=lambda name: (
            -validation_by_variant[name]["exact_accuracy"],
            validation_by_variant[name]["wer"],
            validation_by_variant[name]["cer"],
            validation_by_variant[name]["p95_ms"] or float("inf"),
        ),
    )[0]
    baseline_test = score(test, baseline)
    candidate_test = score(test, predictions[best])
    return {
        "partition": field,
        "validation_groups": val_groups,
        "test_groups": test_groups,
        "validation_by_variant": validation_by_variant,
        "selected_variant": best,
        "selected_validation": validation_by_variant[best],
        "baseline_test": baseline_test,
        "selected_test": candidate_test,
        "paired_test": paired(test, baseline, predictions[best]),
    }

def selftest():
    strokes = [[[0, 0, 0], [30, 20, 5], [60, 2, 10]], [[70, 5, 15], [90, 22, 20]]]
    image = render(strokes, 128, 4)
    assert image.mode == "RGB" and image.width > 0 and image.height > 0
    tensor = preprocess(image)
    assert tuple(tensor.shape) == (1, 3, 48, 512)
    assert torch.isfinite(tensor).all() and float(tensor.min()) >= -1.0 and float(tensor.max()) <= 1.0
    rows = [{"id": str(i), "writer_id": f"w{i%5}", "text": f"слово{i%7}"} for i in range(35)]
    val, test, vg, tg = stable_split(rows, "writer_id")
    assert val and test and vg + tg == 5
    metrics = score(rows[:2], {"0": {"prediction": "слово0", "confidence": .9, "ms": 10}})
    assert metrics["samples"] == 2 and metrics["exact_correct"] == 1
    print("PASS: antialiased ink rendering, PARSeq input geometry, finite normalization, writer split and metric denominators")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--corpus")
    parser.add_argument("--baseline")
    parser.add_argument("--weights")
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return
    if not all((args.corpus, args.baseline, args.weights, args.output)):
        parser.error("corpus, baseline predictions, weights and output are required")
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    raw_rows = [r for r in load(args.corpus).values()
                if r.get("kind") == "human" and r.get("language", "ru") == "ru"]
    rows, integrity = deduplicate(raw_rows)
    baseline = load(args.baseline)
    if not rows or any(r["id"] not in baseline for r in rows):
        raise ValueError("Missing real Russian samples or ML Kit baseline records")
    model, tokenizer, provenance = load_parseq(args.weights)
    predictions = {name: {} for name, _, _ in VARIANTS}
    for row in rows:
        for name, height, pen in VARIANTS:
            image = render(row["strokes"], height, pen)
            start = time.perf_counter()
            text, confidence = predict(model, tokenizer, image)
            elapsed = (time.perf_counter() - start) * 1000
            predictions[name][row["id"]] = {
                "prediction": text,
                "confidence": confidence,
                "ms": elapsed,
            }
    report = {
        "scope": "Research only: unique real Russian digital-ink traces; inferred pen-up boundaries; no deployment.",
        "dataset": {
            "samples": len(rows),
            "writers": len({r["writer_id"] for r in rows}),
            "unique_word_types": len({" ".join(prediction_words(r["text"])) for r in rows}),
            "integrity": integrity,
        },
        "model": provenance,
        "writer_holdout": evaluate_partition(rows, baseline, predictions, "writer_id"),
        "word_holdout": evaluate_partition(rows, baseline, predictions, "text"),
        "predictions": predictions,
        "note": "The published PARSeq validation score is in-mix and is not used as a claim for this dataset. The checkpoint is CC BY-SA 4.0; this experiment does not ship or embed weights.",
    }
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PARSEQ_RUSSIAN_AB", json.dumps({
        "samples": len(rows),
        "writers": report["dataset"]["writers"],
        "word_types": report["dataset"]["unique_word_types"],
        "writer_holdout": report["writer_holdout"],
        "word_holdout": report["word_holdout"],
        "model": {k: provenance[k] for k in ("revision", "weights_sha256", "license", "parameters")},
    }, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
