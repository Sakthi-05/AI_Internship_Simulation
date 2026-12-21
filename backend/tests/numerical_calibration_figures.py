"""Render provisional, development-only scoring sensitivity charts."""
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/implementation/evaluation_revalidation"


def grouped(path, title, items, keys, scale, unit):
    img = Image.new("RGB", (1500, 840), "white")
    draw = ImageDraw.Draw(img)
    draw.text((50, 30), title, fill="black", font_size=28)
    x0, x1, y0, y1 = 150, 1420, 115, 650
    for i in range(5):
        value = i * scale / 4
        y = y1 - round((y1-y0)*i/4)
        draw.line((x0, y, x1, y), fill="#dddddd")
        draw.text((x0-100, y-10), f"{value:g}", fill="black", font_size=17)
    colors = ("#477b9b", "#b36247", "#70945e")
    for group, key in enumerate(keys):
        for index, (name, values) in enumerate(items):
            value = values[key]
            x = x0 + 150 + group*570 + index*110
            y = y1 - round((y1-y0)*value/scale)
            draw.rectangle((x, y, x+85, y1), fill=colors[index])
            draw.text((x, y-25), f"{value:.2f}", fill="black", font_size=16)
        draw.text((x0 + 150 + group*570, y1+20), key.upper(), fill="black", font_size=20)
    for i, (name, _) in enumerate(items):
        draw.text((60 + i*460, 740), name, fill=colors[i], font_size=17)
    draw.text((60, 795), f"n=4 provisional development pairs; {unit}. Binary is imputed, not partial-credit evaluation.", fill="black", font_size=17)
    img.save(path)


def signed_errors(path, cases):
    img = Image.new("RGB", (1400, 820), "white")
    draw = ImageDraw.Draw(img)
    draw.text((60, 30), "Signed score errors by development case (n=4)", fill="black", font_size=27)
    zero_y, unit, base_x = 390, 4, 190
    for value in (-75, -50, -25, 0, 25, 50, 75):
        y = zero_y - value*unit
        draw.line((130, y, 1340, y), fill="#bbbbbb" if value == 0 else "#eeeeee")
        draw.text((70, y-10), str(value), fill="black", font_size=17)
    scored = [c for c in cases if c["reference_score"] is not None]
    for i, case in enumerate(scored):
        for j, key in enumerate(("baseline_holistic", "anchored_holistic", "binary_sensitivity_not_partial_credit")):
            error = case[key] - case["reference_score"]
            x, y = base_x + i*285 + j*65, zero_y-error*unit
            draw.rectangle((x, min(y, zero_y), x+50, max(y, zero_y)), fill=("#477b9b", "#b36247", "#70945e")[j])
            draw.text((x, y-22 if error >= 0 else y+3), str(error), fill="black", font_size=15)
        draw.text((base_x+i*285, 720), case["case"], fill="black", font_size=18)
    draw.text((60, 780), "Blue: historical; rust: anchored; green: binary imputation. Provisional labels.", fill="black", font_size=16)
    img.save(path)


def main():
    data = json.loads((OUT / "numerical_offline_sensitivity.json").read_text(encoding="utf-8"))
    overall = data["overall"]
    items = [("Historical holistic", overall["baseline_holistic"]),
             ("Anchored holistic", overall["anchored_holistic"]),
             ("Binary sensitivity", overall["binary_sensitivity_not_partial_credit"])]
    grouped(OUT / "numerical_mae_rmse.png", "Numerical error: provisional matched development cases", items, ("mae", "rmse"), 100, "score points")
    grouped(OUT / "numerical_mse.png", "Mean squared error: provisional matched development cases", items, ("mse",), 10000, "squared score points")
    signed_errors(OUT / "numerical_signed_error.png", data["cases"])
    print("Generated three provisional figures")


if __name__ == "__main__":
    main()
