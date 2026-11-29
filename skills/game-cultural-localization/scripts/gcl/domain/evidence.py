"""Eligibility of reference evidence and uncertainty for bounded paired observations."""

import math
import re
from collections import Counter

__layer__ = "domain"
__pattern__ = "Specification"
__owns__ = "reference provenance, measured pack eligibility and clustered uncertainty"

REFERENCE_KINDS = ("studio_approved", "community", "model_generated", "unverified")
PAIRWISE_MIN = 0.85


def approved_reference(provenance) -> bool:
    return (isinstance(provenance, dict) and provenance.get("kind") == "studio_approved"
            and provenance.get("simulated") is False
            and re.fullmatch(r"[0-9a-f]{64}", str(provenance.get("source_sha256", ""))) is not None)


def measured(cal, locale, version) -> bool:
    if not isinstance(cal, dict) or not version or cal.get("langpack_version") != version or cal.get("locale") != locale:
        return False
    if cal.get("dry_run") is not False or not approved_reference(cal.get("reference")) or not cal.get("context_map"):
        return False
    members, gate, pairs = cal.get("members"), cal.get("gate"), cal.get("pairs")
    if not isinstance(members, list) or not isinstance(gate, dict) or type(pairs) is not int or pairs < 1:
        return False
    if cal.get("context_lines") != pairs:
        return False
    if not all(isinstance(m, dict) and all(isinstance(m.get(k), str) and m[k] for k in ("model", "family")) for m in members):
        return False
    tiers = {t: [m["family"] for m in members if m.get("tier") == t] for t in ("J1", "J2", "J3")}
    families = {m["family"] for m in members}
    if len(members) != 9 or len(families) != 3 or any(set(group) != families for group in tiers.values()):
        return False
    if len({(m["model"], m["family"]) for m in members}) != len({m["model"] for m in members}):
        return False
    n = pairs * len({m["model"] for m in members})
    hits = gate.get("correct")
    return (gate.get("passed") is True and gate.get("pairwise_min") == PAIRWISE_MIN and gate.get("comparisons") == n
            and type(hits) is int and 0 <= hits <= n and 100 * hits >= 85 * n)


def approved_examples(data, locale) -> list:
    if isinstance(data, dict) and data.get("locale") == locale and approved_reference(data.get("reference")):
        return data.get("pairs", [])
    return []


def bounded_interval(mean: float, groups: list[str], unit: str, low: float = 0, high: float = 1) -> dict:
    """Two sided weighted Hoeffding bound, conditional on independent sampled clusters."""
    counts = Counter(groups)
    weights_squared = sum((count / len(groups)) ** 2 for count in counts.values())
    result = {"method": "weighted_hoeffding", "confidence": 0.95, "unit": unit, "clusters": len(counts),
              "effective_clusters": 1 / weights_squared if counts else 0, "lower": None, "upper": None}
    if len(counts) >= 2:
        radius = (high - low) * math.sqrt(math.log(40) * weights_squared / 2)
        result.update(lower=max(low, mean - radius), upper=min(high, mean + radius))
    return result
