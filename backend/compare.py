"""Quick summary of all model results in results/."""
import json
from pathlib import Path

RESULTS = Path("results")

summaries = []
for f in sorted(RESULTS.glob("*.json")):
    try:
        with open(f) as fp:
            d = json.load(fp)
        if "accuracy" in d:
            summaries.append({
                "file": f.name,
                "model": d.get("model", "?"),
                "style": d.get("style", "?"),
                "n": d.get("n_samples", 1),
                "total": d.get("total", 0),
                "acc": d.get("accuracy", 0),
                "avg_t": d.get("avg_time_s", 0),
                "breakdown": d.get("difficulty_breakdown", {}),
            })
    except Exception as e:
        pass

print(f"{'MODEL':<50} {'STYLE':<14} {'N':>2} {'QS':>3} {'ACC':>6} {'TIME':>7}")
print("-" * 92)
for s in sorted(summaries, key=lambda x: -x["acc"]):
    name = s["model"]
    if len(name) > 49:
        name = "..." + name[-46:]
    print(f"{name:<50} {s['style']:<14} {s['n']:>2} {s['total']:>3} {s['acc']:>5.1f}% {s['avg_t']:>6.1f}s")

print()
print("Difficulty breakdown:")
for s in sorted(summaries, key=lambda x: -x["acc"]):
    name = s["model"][-40:]
    print(f"\n{name}")
    for k, v in sorted(s["breakdown"].items()):
        print(f"  {k:12s}: {v['pct']:5.1f}%  ({v['correct']}/{v['total']})")
