"""Summarize preserved historical and bounded development observations without network access."""
import csv
import json
import math
import statistics
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/implementation/evaluation_revalidation"
CLASSES = ("APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED", "UNRELATED", "SUPERFICIAL")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def primary(document):
    return [row for row in document["observations"] if row.get("variant") == "primary"]


def summarize(rows):
    valid = [row for row in rows if "result" in row]
    pairs = [(row["reference"]["score"], row["result"]["score"]) for row in valid
             if row["reference"].get("score") is not None and row["result"].get("score") is not None]
    errors = [pred - ref for ref, pred in pairs]
    matrix = {actual: {predicted: 0 for predicted in CLASSES} for actual in CLASSES}
    for row in valid:
        actual, predicted = row["reference"]["outcome"], row["result"]["outcome"]
        if actual not in matrix or predicted not in matrix[actual]:
            raise ValueError("Unknown outcome in completed case")
        matrix[actual][predicted] += 1
    per_class = {}
    for label in CLASSES:
        tp = matrix[label][label]
        predicted = sum(matrix[actual][label] for actual in CLASSES)
        actual = sum(matrix[label].values())
        precision = tp / predicted if predicted else None
        recall = tp / actual if actual else None
        # F1 is zero for a missed supported class; exclude only classes absent
        # from both reference and predictions.
        f1 = 2 * tp / (actual + predicted) if actual + predicted else None
        per_class[label] = {"support": actual, "precision": precision, "recall": recall, "f1": f1}
    mandatory = [(r["reference"]["criteria"]["mandatory"], r["result"]["criteria"].get("mandatory"))
                 for r in valid if r["reference"].get("criteria", {}).get("mandatory") is not None]
    improvement = [(r["reference"]["criteria"]["improvement"], r["result"]["criteria"].get("improvement"))
                   for r in valid if r["reference"].get("criteria", {}).get("improvement") is not None]
    f1_values = [item["f1"] for item in per_class.values() if item["f1"] is not None]
    return {"planned": len(rows), "completed": len(valid), "failed_or_not_run": len(rows) - len(valid),
            "agreement": sum(r["reference"]["outcome"] == r["result"]["outcome"] for r in valid),
            "scored_pairs": len(pairs), "excluded_score_pairs": len(rows) - len(pairs),
            "mae": statistics.mean(abs(x) for x in errors) if errors else None,
            "rmse": math.sqrt(statistics.mean(x * x for x in errors)) if errors else None,
            "mean_signed_error": statistics.mean(errors) if errors else None,
            "mandatory_agreement": sum(a == b for a, b in mandatory), "mandatory_count": len(mandatory),
            "improvement_agreement": sum(a == b for a, b in improvement), "improvement_count": len(improvement),
            "incorrect_full_approvals": sum(r["reference"]["outcome"] != "APPROVED" and r["result"]["outcome"] == "APPROVED" for r in valid),
            "incorrect_full_rejections": sum(r["reference"]["outcome"] == "APPROVED" and r["result"]["outcome"] != "APPROVED" for r in valid),
            "confusion_matrix": matrix, "per_class": per_class,
            "macro_f1_defined_classes": statistics.mean(f1_values) if f1_values else None}


def render_bars(path, title, values, maximum, unit):
    image = Image.new("RGB", (1200, 700), "white")
    draw = ImageDraw.Draw(image)
    draw.text((65, 30), title, fill="black", font_size=29)
    x0, x1, y0, y1 = 180, 1100, 100, 570
    for tick in range(0, 101, 25):
        y = y1 - round((y1-y0) * tick / 100)
        draw.line((x0, y, x1, y), fill="#dddddd", width=1)
        draw.text((x0-55, y-10), str(tick), fill="black", font_size=18)
    draw.line((x0, y1, x1, y1), fill="black", width=2)
    draw.line((x0, y0, x0, y1), fill="black", width=2)
    for i, (label, value, color) in enumerate(values):
        x = x0 + 160 + i * 380
        height = int((y1-y0) * value / maximum)
        draw.rectangle((x, y1-height, x+230, y1), fill=color)
        draw.text((x, y1-height-28), f"{value:.1f}{unit}", fill="black", font_size=20)
        draw.text((x, y1+20), label, fill="black", font_size=20)
    draw.text((55, 645), "Matched development cases only; provisional labels; not held-out.", fill="black", font_size=18)
    image.save(path)


def render_confusion(path, before, after):
    image = Image.new("RGB", (1600, 850), "white")
    draw = ImageDraw.Draw(image)
    draw.text((60, 25), "Development outcome confusion matrices, n=5 each", fill="black", font_size=28)
    labels = ["Approved", "Conditional", "Changes", "Unrelated", "Superficial"]
    for panel, (title, matrix) in enumerate((("Before", before), ("After", after))):
        x0, y0, cell = 220 + panel * 760, 145, 100
        draw.text((x0 + 180, 90), title, fill="black", font_size=23)
        for i, label in enumerate(labels):
            draw.text((x0 - 150, y0 + i*cell + 38), label, fill="black", font_size=17)
            draw.text((x0 + i*cell + 5, y0 + 5*cell + 10), label[:8], fill="black", font_size=15)
        for i, actual in enumerate(CLASSES):
            for j, predicted in enumerate(CLASSES):
                count = matrix[actual][predicted]
                draw.rectangle((x0+j*cell, y0+i*cell, x0+(j+1)*cell, y0+(i+1)*cell),
                               fill=("#a9cbd9" if count else "#f3f5f6"), outline="white", width=3)
                draw.text((x0+j*cell+42, y0+i*cell+35), str(count), fill="black", font_size=24)
    draw.text((60, 790), "Rows: provisional reference; columns: prediction. Development sample, not held-out.", fill="black", font_size=19)
    image.save(path)


def render_repeats(path, document):
    image = Image.new("RGB", (1400, 740), "white")
    draw = ImageDraw.Draw(image)
    draw.text((60, 30), "Development-case repeat scores (100-point scale)", fill="black", font_size=28)
    x0, y0, y1 = 180, 130, 570
    for tick in range(0, 101, 25):
        y = y1-round((y1-y0)*tick/100)
        draw.line((x0, y, 1320, y), fill="#dddddd")
        draw.text((x0-55, y-10), str(tick), fill="black", font_size=18)
    for index, case in enumerate(("FE-01", "BE-01", "FS-01", "DA-01", "MO-01", "BE-02")):
        x = x0 + 100 + 185*index
        scores = [r["result"]["score"] for r in document["observations"]
                  if r["case"] == case and "result" in r and r["result"]["score"] is not None]
        for offset, score in enumerate(scores):
            y = y1-round((y1-y0)*score/100)
            draw.ellipse((x+offset*17-6, y-6, x+offset*17+6, y+6), fill="#285f7a")
        draw.text((x-12, y1+15), case, fill="black", font_size=17)
        draw.text((x-12, y1+42), f"n={len(scores)}", fill="black", font_size=17)
    draw.text((60, 670), "MO-01 is unscored; BE-02 had no completed repeats after HTTP 429.", fill="black", font_size=19)
    image.save(path)


def render_score_errors(path, before, after):
    image = Image.new("RGB", (1400, 780), "white")
    draw = ImageDraw.Draw(image)
    draw.text((60, 30), "Score error, matched development cases (n=4)", fill="black", font_size=28)
    x0, y0, y1 = 150, 120, 590
    for tick in range(0, 101, 25):
        y = y1 - round((y1-y0)*tick/100)
        draw.line((x0, y, 1330, y), fill="#dddddd")
        draw.text((x0-55, y-10), str(tick), fill="black", font_size=18)
    for group, (label, key) in enumerate((("MAE", "mae"), ("RMSE", "rmse"), ("Signed error", "mean_signed_error"))):
        for series, (value, color) in enumerate(((before[key], "#477b9b"), (after[key], "#b36247"))):
            x = 240 + group*350 + series*110
            y = y1-round((y1-y0)*value/100)
            draw.rectangle((x, y, x+90, y1), fill=color)
            draw.text((x, y-26), f"{value:.1f}", fill="black", font_size=17)
        draw.text((240+group*350, y1+20), label, fill="black", font_size=19)
    draw.text((60, 705), "Blue: historical; rust: rerun. Points on 0–100 score scale; provisional references.", fill="black", font_size=18)
    image.save(path)


def render_scatter(path, before, after):
    image = Image.new("RGB", (1100, 900), "white")
    draw = ImageDraw.Draw(image)
    draw.text((70, 35), "Reference versus predicted score, n=4 matched cases", fill="black", font_size=26)
    x0, x1, y0, y1 = 140, 850, 110, 750
    for tick in range(0, 101, 25):
        x, y = x0 + round((x1-x0)*tick/100), y1-round((y1-y0)*tick/100)
        draw.line((x, y0, x, y1), fill="#e0e0e0")
        draw.line((x0, y, x1, y), fill="#e0e0e0")
        draw.text((x-12, y1+14), str(tick), fill="black", font_size=18)
        draw.text((x0-50, y-10), str(tick), fill="black", font_size=18)
    draw.line((x0, y1, x1, y0), fill="#999999", width=2)
    for rows, color in ((before, "#477b9b"), (after, "#b36247")):
        for row in rows:
            reference, result = row["reference"].get("score"), row.get("result", {}).get("score")
            if reference is None or result is None:
                continue
            x, y = x0+round((x1-x0)*reference/100), y1-round((y1-y0)*result/100)
            draw.ellipse((x-8, y-8, x+8, y+8), fill=color)
    draw.text((340, 810), "Reference score", fill="black", font_size=20)
    draw.text((870, 200), "Blue: before", fill="#477b9b", font_size=19)
    draw.text((870, 240), "Rust: after", fill="#b36247", font_size=19)
    draw.text((870, 300), "Y: predicted", fill="black", font_size=19)
    image.save(path)


def render_request_latency(path, requests):
    image = Image.new("RGB", (1400, 740), "white")
    draw = ImageDraw.Draw(image)
    draw.text((60, 30), "Development request latency, n=8 HTTP attempts", fill="black", font_size=28)
    x0, y0, y1, max_ms = 180, 130, 570, 5000
    for tick in (0, 1000, 2000, 3000, 4000, 5000):
        y = y1-round((y1-y0)*tick/max_ms)
        draw.line((x0, y, 1320, y), fill="#dddddd")
        draw.text((x0-80, y-10), str(tick), fill="black", font_size=17)
    for index, row in enumerate(requests):
        x = 230 + 125*index
        y = y1-round((y1-y0)*row["latency_ms"]/max_ms)
        draw.rectangle((x, y, x+70, y1), fill="#477b9b" if row.get("http_status") == 200 else "#b36247")
        draw.text((x, y1+15), str(row.get("http_status", "?")), fill="black", font_size=18)
    draw.text((60, 670), "Y-axis: milliseconds. Bar labels show HTTP status; includes retries and corrections.", fill="black", font_size=18)
    image.save(path)


def main():
    old = load(ROOT / "backend/tests/phase8_observations.json")
    holdout = load(ROOT / "backend/tests/phase81_holdout_observations.json")
    revision = load(ROOT / "backend/tests/phase81_revision_observations.json")
    new = load(OUT / "development_live.json")
    historical = primary(old) + primary(holdout) + primary(revision)
    new_rows = primary(new)
    valid_ids = {row["case"] for row in new_rows if "result" in row}
    before = [row for row in primary(old) if row["case"] in valid_ids]
    after = [row for row in new_rows if row["case"] in valid_ids]
    requests = new["requests"]
    latencies = sorted(row["latency_ms"] for row in requests if row.get("http_status") is not None and "latency_ms" in row)
    result = {"historical_12_provisional": summarize(historical), "development_before_matched": summarize(before),
              "development_after_matched": summarize(after), "development_all_planned": summarize(new_rows),
              "http": {"attempts": len(requests), "http_200": sum(r.get("http_status") == 200 for r in requests),
                       "http_503": sum(r.get("http_status") == 503 for r in requests),
                       "median_ms": statistics.median(latencies) if latencies else None,
                       "p95_ms_nearest_rank": latencies[math.ceil(.95*len(latencies))-1] if latencies else None,
                       "prompt_tokens": sum((r.get("tokens") or {}).get("promptTokenCount") or 0 for r in requests),
                       "output_tokens": sum((r.get("tokens") or {}).get("candidatesTokenCount") or 0 for r in requests),
                       "retries_or_corrections": len(requests) - len({(r['case'], r['variant']) for r in requests})}}
    (OUT / "metrics.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    with (OUT / "development_cases.csv").open("w", newline="", encoding="utf-8") as stream:
        fields = ["case", "role", "reference_outcome", "reference_score", "before_outcome", "before_score", "after_outcome", "after_score", "after_failure"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        old_by_id = {row["case"]: row for row in primary(old)}
        for row in new_rows:
            previous = old_by_id[row["case"]]
            writer.writerow({"case": row["case"], "role": row["role"], "reference_outcome": row["reference"]["outcome"],
                             "reference_score": row["reference"]["score"], "before_outcome": previous.get("result", {}).get("outcome"),
                             "before_score": previous.get("result", {}).get("score"), "after_outcome": row.get("result", {}).get("outcome"),
                             "after_score": row.get("result", {}).get("score"), "after_failure": row.get("failure")})
    b, a = result["development_before_matched"], result["development_after_matched"]
    render_bars(OUT / "development_outcome_agreement.png", "Outcome agreement, n=5 completed cases",
                [("Before", 100*b["agreement"]/b["completed"], "#477b9b"),
                 ("After", 100*a["agreement"]/a["completed"], "#b36247")], 100, "%")
    render_bars(OUT / "development_score_mae.png", "Score mean absolute error, n=4 comparable pairs",
                [("Before", b["mae"], "#477b9b"), ("After", a["mae"], "#b36247")], 100, " points")
    render_confusion(OUT / "development_confusion.png", b["confusion_matrix"], a["confusion_matrix"])
    render_score_errors(OUT / "development_score_errors.png", b, a)
    render_scatter(OUT / "development_score_scatter.png", before, after)
    render_request_latency(OUT / "development_request_latency.png", requests)
    repeats = OUT / "development_repeatability.json"
    if repeats.exists():
        render_repeats(OUT / "development_repeatability.png", load(repeats))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
