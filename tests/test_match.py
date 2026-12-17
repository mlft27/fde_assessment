from datetime import date
from pathlib import Path

import pytest

from quote_desk.agent import Answer, Choice
from quote_desk.match import Catalog, match_line
from quote_desk.schema import LineItem

TODAY = date(2026, 10, 10)
PRODUCTS = """part_number,description,unit,status,replaced_by
RL000001,"Ball valve 1 in, brass, full port",EA,active,
RL000002,"Ball valve 1/2 in, brass, full port",EA,active,
RL000003,"Lithium grease, 14 oz cartridge",EA,active,
RL000004,"Food-grade grease, 14 oz cartridge",EA,active,
RL000005,"Old elbow fitting",EA,discontinued,RL000006
RL000006,"New elbow fitting",EA,active,
RL000007,"Hex cap screw 3/8-16 x 1-1/2 in, grade 5, box of 100",BX,active,
"""
CROSS = """competitor,competitor_part_number,ridgeline_part_number,notes,last_verified
A,AB-100,RL000001,,2026-01-01
A,AB-200,RL000002,close sub,2022-01-01
A,AB-300,RL000001,,2026-01-01
A,AB-300,RL000002,,2026-01-01
A,AB-400,RL000005,,2026-01-01
"""


@pytest.fixture
def match(tmp_path: Path):
    (tmp_path / "p.csv").write_text(PRODUCTS, encoding="utf-8")
    (tmp_path / "x.csv").write_text(CROSS, encoding="utf-8")
    catalog = Catalog(tmp_path / "p.csv", tmp_path / "x.csv")

    def run(text, quantity=2, unit="EA", agent=None):
        line = LineItem(line=1, as_written=text, quantity=quantity, unit=unit,
                        ridgeline_part_number=None, match_method=None, confidence=None,
                        needs_review=True, flags=["not_matched"])
        return match_line(catalog, line, 0.8, TODAY, agent)

    return run


def test_cross_reference_comes_before_description(match):
    line = match('AB-100 1" brass ball valve')
    assert (line.ridgeline_part_number, line.match_method) == ("RL000001", "cross_reference")
    assert line.confidence == 0.95 and not line.needs_review


def test_caveat_and_age_lower_confidence(match):
    line = match("AB-200")
    assert line.confidence == 0.55 and line.needs_review


def test_conflicting_mapping_is_not_guessed(match):
    line = match("AB-300")
    assert line.ridgeline_part_number is None and "conflicting_cross_reference" in line.flags


def test_description_match_has_a_confidence(match):
    line = match('1/2" brass ball valve FP')
    assert (line.ridgeline_part_number, line.match_method) == ("RL000002", "description")
    assert line.confidence == 0.9


def test_two_candidates_are_ambiguous(match):
    line = match("grease cartridge")
    assert line.ridgeline_part_number is None and line.confidence is None
    assert "ambiguous" in line.flags


def test_size_not_in_catalog_does_not_match(match):
    assert match('3" brass ball valve').ridgeline_part_number is None


def test_discontinued_part_points_to_replacement_for_review(match):
    line = match("AB-400")
    assert line.ridgeline_part_number == "RL000006" and line.needs_review


def test_pieces_of_a_boxed_item_are_not_read_as_boxes(match):
    line = match("bolts 3/8 x 1 1/2 gr5 - 300", quantity=300, unit=None)
    assert line.ridgeline_part_number == "RL000007"
    assert line.unit is None and "unit_unclear" in line.flags


def agent_says(part, retrieved=None):
    choice = Choice(part_number=part, confidence=0.99, reason="test")
    return lambda request: Answer(choice, {part} if retrieved is None else retrieved)


def test_agent_only_pick_goes_to_review(match):
    line = match("shutoff thing 1 in", agent=agent_says("RL000001"))
    assert (line.match_method, line.confidence, line.needs_review) == ("llm", 0.75, True)


def test_agent_pick_backed_by_keywords_keeps_confidence(match):
    line = match('1/2" brass ball valve FP', agent=agent_says("RL000002"))
    assert (line.match_method, line.confidence, line.needs_review) == ("description", 0.9, False)


@pytest.mark.parametrize("part, retrieved", [("RL000001", None), ("RL000002", set())])
def test_agent_pick_with_wrong_size_or_not_retrieved_is_rejected(match, part, retrieved):
    line = match('1/2" brass ball valve', agent=agent_says(part, retrieved))
    assert line.ridgeline_part_number is None and "agent_answer_rejected" in line.flags


def test_agent_is_not_asked_about_a_cross_referenced_part(match):
    assert match("AB-100", agent=None).match_method == "cross_reference"
    assert match("AB-100", agent=pytest.fail).match_method == "cross_reference"


def test_unlisted_competitor_number_is_not_read_as_a_size(match):
    line = match('AB-ZZ-X9 1/2" brass ball valve', agent=agent_says("RL000002"))
    assert line.ridgeline_part_number == "RL000002"
    assert "unknown_competitor_number" in line.flags and line.needs_review
