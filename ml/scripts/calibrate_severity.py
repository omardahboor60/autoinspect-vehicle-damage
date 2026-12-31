"""Compare the severity ratings of the team and test whether limits on the ratio reproduce them.

    python ml/scripts/calibrate_severity.py D:/datasets/severity-rating/cases.json ratings_*.json

A case counts when at least two raters gave it the same category. Every method is tested by leaving
out one case, fitting on the others and predicting the one left out. Limits are only worth using
when they beat the two simple rules: always the most common category, and the damage type alone.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np

LEVELS = ["minor", "moderate", "severe"]
OUT = Path(__file__).resolve().parents[1] / "reports/severity/calibration.json"


def kappa(a: list[int], b: list[int]) -> float | None:
    """Cohen's kappa with squared weights; 0 is chance, 1 is full agreement."""
    table = np.zeros((3, 3))
    for i, j in zip(a, b, strict=True):
        table[i, j] += 1
    weight = (np.arange(3)[:, None] - np.arange(3)) ** 2
    expected = np.outer(table.sum(1), table.sum(0)) / len(a)
    chance = (weight * expected).sum()
    return None if chance == 0 else round(1 - float((weight * table).sum() / chance), 3)


def balanced(guess: np.ndarray, truth: np.ndarray) -> float:
    return float(np.mean([(guess[truth == k] == k).mean() for k in np.unique(truth)]))


def fit(ratio: np.ndarray, truth: np.ndarray) -> tuple[float, float]:
    values = np.unique(ratio)
    middles = (values[1:] + values[:-1]) / 2
    pairs = [(a, b) for i, a in enumerate(middles) for b in middles[i + 1 :]]
    return max(pairs, key=lambda p: balanced((ratio >= p[0]) + (ratio >= p[1]) * 1, truth))


def leave_one_out(ratio: np.ndarray, kinds: np.ndarray, truth: np.ndarray) -> dict:
    n = len(truth)
    guess = {m: np.zeros(n, int) for m in ("most_common", "damage_type", "ratio_limits")}
    limits = []
    for i in range(n):
        rest = np.arange(n) != i
        same = rest & (kinds == kinds[i])
        guess["most_common"][i] = np.bincount(truth[rest], minlength=3).argmax()
        votes = truth[same] if same.any() else truth[rest]
        guess["damage_type"][i] = np.bincount(votes, minlength=3).argmax()
        low, high = fit(ratio[rest], truth[rest])
        limits.append((low, high))
        guess["ratio_limits"][i] = int(ratio[i] >= low) + int(ratio[i] >= high)
    result = {
        name: {
            "right": int((g == truth).sum()),
            "of": n,
            "balanced_accuracy": round(balanced(g, truth), 3),
            "minor_severe_mixed_up": int((abs(g - truth) == 2).sum()),
        }
        for name, g in guess.items()
    }
    spread = np.array(limits)
    result["limits_range"] = {
        "moderate_from": [round(float(v), 3) for v in (spread[:, 0].min(), spread[:, 0].max())],
        "severe_from": [round(float(v), 3) for v in (spread[:, 1].min(), spread[:, 1].max())],
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", type=Path)
    parser.add_argument("ratings", type=Path, nargs="+")
    parser.add_argument("--experience", default="none", help="repair experience of the raters")
    args = parser.parse_args()
    study = json.loads(args.cases.read_text(encoding="utf-8"))
    first: dict[str, dict[str, str]] = {}
    raters = {}
    for path in args.ratings:
        file = json.loads(path.read_text(encoding="utf-8"))
        name = file["rater"]
        if file["study"] != study["study"] or name in first:
            parser.error(f"{path.name} belongs to another study or repeats a rater")
        answers = {(r["key"], r["showing"]): r["rating"] for r in file["ratings"]}
        first[name] = {key: answers[key, 1] for key in (c["key"] for c in study["cases"])}
        raters[name] = {
            "answers": dict(Counter(first[name].values())),
            "repeats_same": sum(answers[k, 1] == answers[k, 2] for k in study["repeats"]),
            "repeats": len(study["repeats"]),
        }
    pairs = {}
    for a, b in combinations(sorted(first), 2):
        both = [k for k in first[a] if first[a][k] in LEVELS and first[b][k] in LEVELS]
        x, y = ([LEVELS.index(first[r][k]) for k in both] for r in (a, b))
        pairs[a + b] = {
            "same_answer": sum(first[a][k] == first[b][k] for k in first[a]),
            "both_gave_category": len(both),
            "same_category": sum(i == j for i, j in zip(x, y, strict=True)),
            "minor_against_severe": sum(abs(i - j) == 2 for i, j in zip(x, y, strict=True)),
            "weighted_kappa": kappa(x, y),
        }
    rows, usable = [], []
    for case in study["cases"]:
        votes = {r: first[r][case["key"]] for r in sorted(first)}
        answer, count = Counter(votes.values()).most_common(1)[0]
        agreed = answer if count >= 2 else None
        rows.append(
            {k: case[k] for k in ("key", "photo", "damage", "part")}
            | {"ratio": round(case["ratio"], 4), "votes": votes, "agreed": agreed}
        )
        if agreed in LEVELS:
            usable.append((case["ratio"], case["damage"], LEVELS.index(agreed)))
    ratio, kinds, truth = (np.array(v) for v in zip(*usable, strict=True))
    result = {
        "study": study["study"],
        "versions": study["versions"],
        "repair_experience_of_raters": args.experience,
        "cases": len(rows),
        "raters": raters,
        "pairs": pairs,
        "all_raters_same": sum(len(set(r["votes"].values())) == 1 for r in rows),
        "agreed": dict(Counter(str(r["agreed"]) for r in rows)),
        "leave_one_out": leave_one_out(ratio, kinds, truth),
        "limits_on_all_cases": [round(float(v), 3) for v in fit(ratio, truth)],
        "examples": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in result.items() if k != "examples"}, indent=1))
    for r in rows:
        print(r["key"], r["damage"], r["part"], r["ratio"], *r["votes"].values(), "->", r["agreed"])


if __name__ == "__main__":
    main()
