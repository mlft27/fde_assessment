"""Match lines to Ridgeline part numbers: part number, cross-reference, then a fallback.

The first two steps use no model. The fallback is the agent in agent.py, checked here;
without it, a keyword description match is used. Nothing uncertain is filled in silently.
"""

import csv
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .schema import LineItem, RfqResult

# Confidence by how the match was made. These are judgements, not measured probabilities.
EXACT, CROSS_REFERENCE = 0.99, 0.95
CAVEAT, DUPLICATE_CAVEAT, REPLACEMENT = 0.70, 0.60, 0.75
STALE_PENALTY, UNDATED_PENALTY, STALE_DAYS = 0.15, 0.05, 730
DESCRIPTION_CEILING, MIN_COVERAGE = 0.90, 0.6
AGENT_CEILING = 0.75  # a pick only the model supports always goes to review

INFORMATIONAL = {"unit_from_catalog"}  # flags that do not by themselves need a person

RIDGELINE = re.compile(r"\bRL\d{6}\b", re.IGNORECASE)
CHANGE = re.compile(r'Later change: "(.*?)"\.')

REWRITES = [(re.compile(pattern), replacement) for pattern, replacement in [
    (r'(\d)\s*"', r"\1 in "),
    (r"(\d)\s*#(?!\w)", r"\1lb "),
    (r"\b(\d+) (\d/\d+)\b", r"\1-\2"),              # 1 1/2 -> 1-1/2
    (r"\b(?:grade|gr)\.? ?(\d)\b", r"grade\1"),
    (r"\b(merv|aw|nlgi|iso) ?#?(\d+)\b", r"\1\2"),
    (r"\b([\d.]+) ?(hp|rpm|lb|micron|psi|vac)\b", r"\1\2"),
    (r"\b(\d) ?-? ?phase\b", r"\1phase"),
    (r"\b(\d{4}) ?- ?(2rs|zz)\b", r"\1 \2"),
    (r"\bas568-", ""),
    (r"\bv-?belts?\b", "vbelt"),
    (r"\bo-?rings?\b", "oring"),
    (r"\bbuna(-n)?\b", "buna"),
    (r"\bsize (xl|s|m|l)\b", r"size\1"),
    (r"\b(gloves?) (xl|s|m|l)\b", r"\1 size\2"),
    (r"\blarge\b", "sizel"),
    (r"(?<=[a-z]{2})-(?=[a-z]{2})", " "),             # food-grade -> food grade
]]
SYNONYMS = {"bolt": "screw", "hyd": "hydraulic", "fp": "full port", "ss": "stainless",
            "gal": "gallon", "thk": "thick", "sealed": "2rs", "shielded": "zz", "brg": "bearing"}
NOISE = set("a an and as at available for if in of on or our per the to we x with size spec".split())
SPEC_KINDS = ("hp", "rpm", "lb", "micron", "phase")


def tokens(text: str) -> list[str]:
    text = text.lower()
    for pattern, replacement in REWRITES:
        text = pattern.sub(replacement, text)
    words = []
    for word in re.findall(r"[a-z0-9]+(?:[./-][a-z0-9]+)*", text):
        if re.fullmatch(r"[a-z]{4,}s", word) and not word.endswith("ss"):
            word = word[:-1]
        words += SYNONYMS.get(word, word).split()
    return [w for w in words if w not in NOISE]


@dataclass
class Product:
    part_number: str
    description: str
    unit: str
    status: str
    replaced_by: str
    words: set[str]


class Catalog:
    def __init__(self, products_csv: Path, cross_reference_csv: Path):
        self.products = {}
        for row in _read(products_csv):
            words = set(tokens(row["description"]))
            words |= {w.split("-")[0] for w in words if re.fullmatch(r"\d+/\d+-\d+", w)}  # 3/8-16
            self.products[row["part_number"]] = Product(
                row["part_number"], row["description"], row["unit"], row["status"],
                row["replaced_by"], words)
        self.cross = {}
        for row in _read(cross_reference_csv):
            self.cross.setdefault(row["competitor_part_number"].upper(), []).append(row)
        self.prefixes = {re.match(r"[A-Z]+-?", number).group() for number in self.cross}
        counts = Counter(w for p in self.products.values() for w in p.words)
        self.weight = {w: math.log(1 + len(self.products) / n) for w, n in counts.items()}
        self.unknown_weight = math.log(1 + len(self.products))

    def competitor_numbers(self, text: str) -> list[str]:
        found = re.findall(r"[A-Z0-9]+(?:-[A-Z0-9]+)*", text.upper())
        return [t for t in found if t in self.cross
                or (t.startswith(tuple(self.prefixes)) and any(c.isdigit() for c in t))]

    def search(self, query: list[str], limit: int) -> list[Product]:
        """Keyword search for the agent: no filtering, best overlap first."""
        scores = {p.part_number: sum(self.weight[w] for w in set(query) & p.words)
                  for p in self.products.values()}
        best = sorted((n for n in scores if scores[n]), key=lambda n: (-scores[n], n))
        return [self.products[n] for n in best[:limit]]

    def by_description(self, query: list[str], unit: str | None) -> list[tuple[float, Product]]:
        """Best-scoring products. Every size or rating in the query must be on the product."""
        specs = {w for w in query if any(c.isdigit() for c in w)}
        total = sum(self.weight.get(w, self.unknown_weight) for w in set(query))
        scored = []
        for product in self.products.values():
            if not total or not specs <= product.words or product.status != "active":
                continue
            score = sum(self.weight[w] for w in set(query) & product.words) / total
            if score >= MIN_COVERAGE:
                scored.append((score, product))
        if not scored:
            return []
        top = max(score for score, _ in scored)
        best = [(s, p) for s, p in scored if s >= top - 0.05]
        same_unit = [(s, p) for s, p in best if p.unit == unit]
        return same_unit or best


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _query(catalog: Catalog, line: LineItem) -> list[str]:
    """The description only: part numbers, quantities and side remarks removed."""
    text = line.as_written
    if "|" in text:
        cells = [c.strip() for c in text.split("|")]
        text = " ".join(c for c in cells if c not in {str(line.quantity), line.unit})
    if line.quantity is not None and line.unit:  # "... 90 elbow  25  EA" in a PDF table
        text = re.sub(rf"\s{line.quantity}\s+{line.unit}\s*$", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"^\s*\d+\s+(?=[A-Z]{2,}-)", " ", text)  # table line number
    text = re.sub(r"\bline \d+\b", " ", text, flags=re.IGNORECASE)
    for number in catalog.competitor_numbers(text) + RIDGELINE.findall(text):
        text = re.sub(re.escape(number), " ", text, flags=re.IGNORECASE)
    unit_words = r"(?:ea|each|pcs?|box(?:es)?|cases?|pairs?|pails?)"
    for pattern in (r"\([^)]*\)", r"\bqty\.? *\d+", r"(?<=\s)x ?\d+\s*$", r"-\s*\d+\s*$",
                    rf"\b(?:a few|\d+) {unit_words}\b"):
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    if line.quantity is not None:
        text = re.sub(rf"^\s*{line.quantity}\s+(?=[A-Za-z])", " ", text)
    query = tokens(text)

    # a later message that names a new rating replaces the old one
    change = CHANGE.search(line.note or "")
    for new in tokens(change.group(1)) if change else []:
        for kind in SPEC_KINDS:
            if re.fullmatch(rf"[\d.]+{kind}", new):
                query = [new if re.fullmatch(rf"[\d.]+{kind}", w) else w for w in query]
    return query


@dataclass
class Match:
    part: str | None = None
    method: str | None = None
    confidence: float | None = None
    flags: tuple = ()
    note: str | None = None


def _from_cross_reference(rows: list[dict], today: date) -> Match:
    parts = sorted({r["ridgeline_part_number"] for r in rows})
    if len(parts) > 1:
        return Match(flags=("conflicting_cross_reference",),
                     note=f"The cross-reference lists {' and '.join(parts)} for this number.")
    row = rows[0]
    confidence, flags, notes = CROSS_REFERENCE, [], []
    caveat = (row["notes"] or "").strip()
    if caveat:
        confidence = DUPLICATE_CAVEAT if "dup" in caveat.lower() else CAVEAT
        flags.append("cross_reference_caveat")
        notes.append(f'Cross-reference note: "{caveat}".')
    if not row["last_verified"]:
        confidence -= UNDATED_PENALTY
    elif (today - date.fromisoformat(row["last_verified"])).days > STALE_DAYS:
        confidence -= STALE_PENALTY
        flags.append("cross_reference_stale")
        notes.append(f"Mapping last verified {row['last_verified']}.")
    return Match(parts[0], "cross_reference", round(confidence, 2), tuple(flags),
                 " ".join(notes) or None)


def _agent_request(line: LineItem, others: list[LineItem]) -> str:
    request = f"Line: {line.as_written}\nUnit: {line.unit or 'not stated'}"
    if line.note:
        request += f"\nReading notes (a later change overrides the line): {line.note}"
    if "unresolved_reference" in line.flags:
        earlier = [o.as_written for o in others if o.line < line.line]
        request += "\nEarlier lines of the same request:\n" + "\n".join(earlier)
    return request


def _from_agent(catalog: Catalog, answer, query: list[str], keyword, flags: tuple) -> Match:
    """Accept the agent's pick only if it was retrieved and has every size that was asked for."""
    specs = {w for w in query if any(c.isdigit() for c in w)}
    single = keyword[0] if len(keyword) == 1 else None
    choice = answer.choice
    note = f"Agent: {choice.reason}" if choice else "The agent did not finish."
    part = choice.part_number if choice else None
    if part and part.strip().lower() in {"", "null", "none"}:
        part = None  # "no part" written as a word
    if part and (part not in answer.retrieved or part not in catalog.products):
        flags, part = flags + ("agent_answer_rejected",), None
        note += " (rejected: not a part it retrieved)"
    elif part and not specs <= catalog.products[part].words:
        flags, part = flags + ("agent_answer_rejected",), None
        note += " (rejected: a requested size or rating is not on that part)"
    if not part:
        if single:
            note += f" Keyword search suggests {single[1].part_number}; not filled in."
        reason = "ambiguous" if len(keyword) > 1 else "no_catalog_match"
        return Match(flags=flags + (reason,), note=note)
    if single and single[1].part_number == part:
        confidence, method = DESCRIPTION_CEILING * single[0], "description"
    else:
        confidence, method = min(max(choice.confidence, 0), AGENT_CEILING), "llm"
        if single:
            flags += ("matchers_disagree",)
            note += f" Keyword search suggests {single[1].part_number}."
    if "unknown_competitor_number" in flags:
        confidence = min(confidence, CAVEAT)
    return Match(part, method, round(confidence, 2), flags, note)


def find_match(catalog: Catalog, line: LineItem, today: date, agent=None,
               others: list[LineItem] = ()) -> Match:
    ridgeline = sorted({n.upper() for n in RIDGELINE.findall(line.as_written)})
    if ridgeline:
        if len(ridgeline) == 1 and ridgeline[0] in catalog.products:
            return Match(ridgeline[0], "ridgeline_part_number", EXACT)
        return Match(flags=("unknown_part_number",), note="Ridgeline number not usable as written.")

    numbers = sorted(set(catalog.competitor_numbers(line.as_written)))
    known = [n for n in numbers if n in catalog.cross]
    query = _query(catalog, line)
    if len(numbers) == 1 and known:
        match = _from_cross_reference(catalog.cross[known[0]], today)
        product = catalog.products.get(match.part)
        specs = {w for w in query if any(c.isdigit() for c in w)}
        if product and not specs <= product.words:
            match.flags += ("description_conflicts",)
            match.confidence = min(match.confidence, DUPLICATE_CAVEAT)
        return match

    flags = ("unknown_competitor_number",) if numbers else ()
    # "as above" can be resolved from the request itself; "last order" cannot
    above = re.search(r"\b(above|same spec)\b", line.as_written, re.IGNORECASE)
    if "unresolved_reference" in line.flags and not (agent and above):
        return Match(flags=flags, note="Refers to something not on this line, so it is not matched.")
    best = catalog.by_description(query, line.unit)
    if agent:
        return _from_agent(catalog, agent(_agent_request(line, others)), query, best, flags)
    if len(best) == 1:
        score, product = best[0]
        confidence = round(DESCRIPTION_CEILING * score, 2)
        if numbers:
            confidence = min(confidence, CAVEAT)
        return Match(product.part_number, "description", confidence, flags)
    if best:
        options = ", ".join(sorted(p.part_number for _, p in best)[:5])
        return Match(flags=flags + ("ambiguous",), note=f"Could be any of: {options}.")
    return Match(flags=flags + ("no_catalog_match",))


def match_line(catalog: Catalog, line: LineItem, threshold: float, today: date, agent=None,
               others: list[LineItem] = ()) -> LineItem:
    match = find_match(catalog, line, today, agent, others)
    flags = [f for f in line.flags if f != "not_matched"] + list(match.flags)
    notes = [line.note, match.note]
    unit, part = line.unit, match.part
    confidence = match.confidence
    product = catalog.products.get(part)

    if product and product.status != "active":
        flags.append("discontinued")
        replacement = catalog.products.get(product.replaced_by)
        notes.append(f"{part} is discontinued; replaced by {product.replaced_by or 'nothing'}.")
        product = replacement if replacement and replacement.status == "active" else None
        part = product.part_number if product else None
        confidence = min(confidence, REPLACEMENT) if product else None

    if product:
        pail = unit == "PAIL" and "pail" in product.description.lower()
        if unit is None and "unit_unclear" not in flags:
            # "3" of a boxed item found by description could mean 3 pieces
            if match.method == "ridgeline_part_number" or product.unit == "EA":
                unit = product.unit
                flags.append("unit_from_catalog")
            else:
                flags.append("unit_unclear")
                notes.append(f"Sold by the {product.unit}; the customer gave no unit.")
        elif unit and unit != product.unit and not pail:
            flags.append("unit_mismatch")
            notes.append(f"Customer asked in {unit}; catalog sells by {product.unit}.")
    else:
        flags.append("not_matched")

    blocking = [f for f in flags if f not in INFORMATIONAL]
    return LineItem(
        line=line.line, as_written=line.as_written, quantity=line.quantity, unit=unit,
        ridgeline_part_number=part, match_method=match.method if part else None,
        confidence=confidence if part else None,
        needs_review=bool(blocking) or confidence is None or confidence < threshold,
        flags=flags, note=" ".join(n for n in notes if n) or None,
    )


def match_rfq(catalog: Catalog, result: RfqResult, threshold: float,
              today: date | None = None, agent=None) -> RfqResult:
    today = today or date.today()
    lines = [line if {"stub", "unreadable_file"} & set(line.flags)
             else match_line(catalog, line, threshold, today, agent, result.lines)
             for line in result.lines]
    return result.model_copy(update={"lines": lines})
