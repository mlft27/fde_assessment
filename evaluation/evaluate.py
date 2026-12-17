"""python evaluation/evaluate.py: score outputs/ against the answer keys for rfq_01 to rfq_03.

This script is the only code that reads the answer key. It does not run the pipeline.
"""

import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quote_desk.config import load_settings  # noqa: E402
from quote_desk.match import INFORMATIONAL  # noqa: E402

KEYS = ROOT / "ridgeline-quote-desk-data-pack" / "answer_key"
RFQS = ["rfq_01_email", "rfq_02_clearwater", "rfq_03_tricounty"]
SWEEP = [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def align(expected: list, actual: list) -> list:
    """Pair lines by their text, so one missing or extra line does not shift the rest."""
    def similarity(a, b):
        x, y = a["as_written"].lower(), b["as_written"].lower()
        if x in y or y in x:  # the key may quote only the part number of a table row
            return 1 + min(len(x), len(y)) / max(len(x), len(y))
        return SequenceMatcher(None, x, y).ratio()

    ranked = sorted(((similarity(e, a), i, j) for i, e in enumerate(expected)
                     for j, a in enumerate(actual)), reverse=True)
    pairs, used = {}, set()
    for score, i, j in ranked:
        if score >= 0.4 and i not in pairs and j not in used:
            pairs[i] = j
            used.add(j)
    extras = [(None, a) for j, a in enumerate(actual) if j not in used]
    return [(e, actual[pairs[i]] if i in pairs else None) for i, e in enumerate(expected)] + extras


def ratio(top: int, bottom: int) -> float:
    return round(top / bottom, 4) if bottom else 0.0


def matching(pairs: list, accepted) -> dict:
    """Precision and recall over the lines that `accepted` says need no person."""
    taken = [(e, a) for e, a in pairs if a and a["ridgeline_part_number"] and accepted(a)]
    correct = sum(bool(e) and e["expected_part_number"] == a["ridgeline_part_number"]
                  for e, a in taken)
    matchable = sum(bool(e and e["expected_part_number"]) for e, _ in pairs)
    return {"precision": ratio(correct, len(taken)), "recall": ratio(correct, matchable),
            "correct": correct, "matched": len(taken), "matchable": matchable}


def main() -> None:
    threshold = load_settings(str(ROOT / ".env")).review_threshold
    pairs, per_rfq, errors = [], {}, []
    for rfq in RFQS:
        these = align(load(KEYS / f"{rfq}.json")["lines"],
                      load(ROOT / "outputs" / f"{rfq}.json")["lines"])
        pairs += these
        auto = matching(these, lambda a: not a["needs_review"])
        per_rfq[rfq] = {"match_precision": auto["precision"], "match_recall": auto["recall"]}
        for e, a in these:
            if not (e and a):
                errors.append(f"{rfq}: {'missing' if e else 'extra'} line "
                              f"'{(e or a)['as_written']}'")
                continue
            for field, want in (("quantity", e["quantity"]), ("unit", e["unit"]),
                                ("ridgeline_part_number", e["expected_part_number"])):
                if a[field] != want:
                    errors.append(f"{rfq} line {e['line']}: {field} expected {want}, got {a[field]}")

    expected = [(e, a) for e, a in pairs if e]
    extracted = sum(bool(a) and (a["quantity"], a["unit"]) == (e["quantity"], e["unit"])
                    for e, a in expected)
    auto = matching(pairs, lambda a: not a["needs_review"])
    proposed = matching(pairs, lambda a: True)
    unmatchable = [a for e, a in expected if e["expected_part_number"] is None]

    def auto_at(limit):
        blocked = lambda a: any(f not in INFORMATIONAL for f in a["flags"])
        return matching(pairs, lambda a: not blocked(a) and a["confidence"] >= limit)

    results = {
        "threshold": threshold,
        "extraction_accuracy": ratio(extracted, len(expected)),
        "match_precision": auto["precision"],
        "match_recall": auto["recall"],
        "additional_metrics": {
            "lines_expected": len(expected),
            "lines_correctly_extracted": extracted,
            "extra_lines": sum(e is None for e, _ in pairs),
            "auto_matched": auto,
            "all_proposed_matches_including_review": proposed,
            "unmatchable_lines_sent_to_review": ratio(
                sum(bool(a) and a["needs_review"] and not a["ridgeline_part_number"]
                    for a in unmatchable), len(unmatchable)),
            "per_rfq": per_rfq,
            "threshold_sweep": {str(t): auto_at(t) for t in SWEEP},
            "errors": errors,
        },
    }
    target = ROOT / "evaluation" / "results.json"
    target.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    for name in ("threshold", "extraction_accuracy", "match_precision", "match_recall"):
        print(f"{name}: {results[name]}")
    print(f"auto-matched: {auto['correct']}/{auto['matched']} correct, {auto['matchable']} matchable")
    print(f"including review lines: precision {proposed['precision']}, recall {proposed['recall']}")
    print("threshold sweep (precision/recall):",
          ", ".join(f"{t}: {m['precision']}/{m['recall']}"
                    for t, m in results["additional_metrics"]["threshold_sweep"].items()))
    print("differences from the key:", *errors, sep="\n  ")
    print(f"written: {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
