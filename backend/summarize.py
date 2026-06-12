"""Print a comparison table of every result JSON in the results/ folder."""
import json
from pathlib import Path

RESULTS = Path("results")
rows = []
for f in sorted(RESULTS.glob("*.json")):
    try:
        with open(f) as fp:
            d = json.load(fp)
    except Exception:
        continue
    if "accuracy" not in d:
        continue
    rows.append({
        "file":    f.name,
        "model":   d.get("model", "?"),
        "style":   d.get("style", "?"),
        "n":       d.get("n_samples", 1),
        "T":       d.get("temperature", 0),
        "sc":      d.get("self_correct", False),
        "fs":      d.get("few_shot_k", 0),
        "sl":      d.get("schema_link_model", None),
        "total":   d.get("total", 0),
        "acc":     d.get("accuracy", 0),
        "errors":  d.get("errors", 0),
        "avg_t":   d.get("avg_time_s", 0),
        "diff":    d.get("difficulty_breakdown", {}),
    })

# Header
print(f"{'MODEL':<45} {'STYLE':<13} {'N':>2} {'T':>4} {'SC':>3} {'FS':>3} {'SL':>3} {'QS':>4} {'ACC':>6} {'ERR':>4} {'TIME':>6}")
print("-" * 120)
for r in sorted(rows, key=lambda x: (x["total"], -x["acc"])):
    name = r["model"]
    if len(name) > 44:
        name = "..." + name[-41:]
    sc = "Y" if r["sc"] else "-"
    fs = str(r["fs"]) if r["fs"] else "-"
    sl = "Y" if r["sl"] else "-"
    print(f"{name:<45} {r['style']:<13} {r['n']:>2} {r['T']:>4.1f} {sc:>3} {fs:>3} {sl:>3} {r['total']:>4} {r['acc']:>5.1f}% {r['errors']:>4} {r['avg_t']:>5.1f}s")

print()
print("Difficulty breakdown for FULL runs (89 questions):")
for r in [r for r in rows if r["total"] >= 50]:
    print(f"\n  {r['file']}")
    print(f"    Total: {r['total']} | Accuracy: {r['acc']}%")
    for diff, vals in sorted(r["diff"].items()):
        if isinstance(vals, dict):
            pct = vals.get("pct", 0)
            corr = vals.get("correct", 0)
            tot = vals.get("total", 0)
            print(f"      {diff:12s}: {pct:5.1f}%  ({corr}/{tot})")
