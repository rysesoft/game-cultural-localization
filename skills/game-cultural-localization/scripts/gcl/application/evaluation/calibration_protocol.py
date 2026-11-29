"""Blind calibration payloads and agreement statistics."""

import random
from collections.abc import Sequence
from itertools import combinations
from typing import Any

__layer__ = "application"
__pattern__ = "Statistical Functions"
__owns__ = "opaque calibration identifiers, paired order checks and agreement diagnostics"

PROTOCOL = "blind-calibration-v2"


def opaque_items(items: Sequence[dict], field: str, prefix: str) -> tuple[list[dict], dict[str, str]]:
    """Assign identifiers in presentation order and keep the reverse lookup local."""
    wire, mapping = [], {}
    for i, item in enumerate(items):
        alias = f"{prefix}{i:05d}"
        mapping[alias] = item[field]
        wire.append({**item, field: alias})
    return wire, mapping


def reverse_sample(pairs: Sequence[dict], count: int, seed: int) -> tuple[list[dict], dict[str, str]]:
    selected = random.Random(seed).sample(list(pairs), min(count, len(pairs)))
    return opaque_items([{**p, "a": p["b"], "b": p["a"]} for p in selected], "id", "r")


def order_diagnostic(primary: dict, reversed_choices: dict, native_side: dict) -> dict:
    """Track preference changes and directional switches on exactly the same pairs."""
    n = len(reversed_choices)
    return {
        "pairs": n,
        "consistent": sum(primary[k] != choice for k, choice in reversed_choices.items()),
        "primary_correct": sum(primary[k] == native_side[k] for k in reversed_choices),
        "reversed_correct": sum(choice != native_side[k] for k, choice in reversed_choices.items()),
        "always_a": sum(primary[k] == choice == "a" for k, choice in reversed_choices.items()),
        "always_b": sum(primary[k] == choice == "b" for k, choice in reversed_choices.items()),
    }


def weighted_kappa(a: Sequence[int], b: Sequence[int], k: int = 5) -> float | None:
    """Quadratic weighted Cohen's kappa. Zero expected disagreement is undefined."""
    n = len(a)
    if not n or n != len(b):
        return None
    if k < 2 or any(not 1 <= score <= k for ratings in (a, b) for score in ratings):
        raise ValueError("ratings must be within the ordinal scale")
    observed = sum((x - y) ** 2 for x, y in zip(a, b))
    # Under independent marginals, n times the expected total squared difference.
    expected = n * sum(x * x + y * y for x, y in zip(a, b)) - 2 * sum(a) * sum(b)
    return round(1 - n * observed / expected, 4) if expected else None


def agreement_summary(members: Sequence[dict], cache: dict, keys: Sequence[str]) -> dict[str, Any]:
    groups = {"inter_family": [], "intra_family": []}
    for x, y in combinations(members, 2):
        if x["model"] == y["model"]:
            continue
        if x["family"] == y["family"]:
            group = groups["intra_family"]
        elif x["tier"] == y["tier"]:
            group = groups["inter_family"]
        else:
            continue
        if keys:
            a, b = ([cache[m["model"]]["scores"][key] for key in keys] for m in (x, y))
            group.append((weighted_kappa(a, b), sum(i == j for i, j in zip(a, b)) / len(keys)))
    report = {}
    for name, values in groups.items():
        defined = [k for k, exact in values if k is not None]
        report[name + "_kappa"] = round(sum(defined) / len(defined), 4) if defined else None
        report[name + "_agreement"] = {
            "exact": round(sum(raw for k, raw in values) / len(values), 4) if values else None,
            "model_pairs": len(values), "defined_kappas": len(defined),
        }
    return report
