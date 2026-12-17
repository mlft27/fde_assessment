from pathlib import Path

import pytest
from pydantic import ValidationError

from quote_desk.extract import ModelExtraction, ModelLine, extract_rfq
from quote_desk.schema import LineItem

CUSTOMERS = "customer_id,name\nC1,Acme Co.\n"


def run(tmp_path: Path, text: str, lines: list[ModelLine], non_item_rows: list[int]):
    rfq = tmp_path / "rfq.txt"
    rfq.write_text(text, encoding="utf-8")
    (tmp_path / "customers.csv").write_text(CUSTOMERS, encoding="utf-8")
    found = ModelExtraction(customer_name="Acme", lines=lines, non_item_rows=non_item_rows)
    return extract_rfq(rfq, lambda _: found, tmp_path / "customers.csv")


def model_line(**changes):
    fields = dict(source_rows=[2], text="widgets", quantity=4, unit="boxes", parse_problem=None,
                  correction=None)
    return ModelLine(**(fields | changes))


def test_supported_values_are_kept(tmp_path):
    result = run(tmp_path, "Acme\n4 boxes widgets", [model_line()], [1])
    line = result.lines[0]
    assert (line.quantity, line.unit, line.flags) == (4, "BX", ["not_matched"])
    assert result.customer_id == "C1"


def test_invented_quantity_and_unit_are_dropped(tmp_path):
    result = run(tmp_path, "Acme\nsome widgets", [model_line(quantity=10)], [1])
    line = result.lines[0]
    assert line.quantity is None and line.unit is None and line.needs_review
    assert {"quantity_not_in_source", "unit_not_in_source"} <= set(line.flags)


def test_rewritten_text_is_replaced_by_the_source(tmp_path):
    result = run(tmp_path, "Acme\n4 boxes widgets", [model_line(text="blue widgets")], [1])
    assert result.lines[0].as_written == "4 boxes widgets"
    assert "text_not_in_source" in result.lines[0].flags


def test_forgotten_row_is_flagged(tmp_path):
    result = run(tmp_path, "Acme\n4 boxes widgets\n2 gaskets", [model_line()], [1])
    assert result.lines[1].as_written == "2 gaskets"
    assert "unaccounted_row" in result.lines[1].flags


def test_photo_is_a_stub(tmp_path):
    photo = tmp_path / "photo.png"
    photo.write_bytes(b"x")
    line, = extract_rfq(photo, None, tmp_path / "customers.csv").lines
    assert "stub" in line.flags and line.needs_review and line.note


def test_unreadable_file_gives_a_flagged_line(tmp_path):
    rfq = tmp_path / "rfq.docx"
    rfq.write_bytes(b"x")
    result = extract_rfq(rfq, None, tmp_path / "customers.csv")
    assert "unreadable_file" in result.lines[0].flags


def test_schema_rejects_an_unflagged_gap():
    with pytest.raises(ValidationError):
        LineItem(line=1, as_written="x", quantity=None, unit=None, ridgeline_part_number=None,
                 match_method=None, confidence=None, needs_review=False, flags=[])


def test_later_change_records_old_and_new_wording(tmp_path):
    text = "Acme\nwidgets 3 HP - qty 2\nmake it 5HP"
    line = model_line(source_rows=[2, 3], text="widgets 3 HP", quantity=2, unit=None,
                      correction="make it 5HP")
    result = run(tmp_path, text, [line], [1]).lines[0]
    assert "changed_by_later_message" in result.flags
    assert result.note == 'Original: "widgets 3 HP - qty 2". Later change: "make it 5HP".'


@pytest.mark.parametrize("sender, expected", [("acme", "C1"), ("acmetools", None)])
def test_customer_from_sender_domain(tmp_path, sender, expected):
    text = f"From: jo@{sender}.example\n4 boxes widgets"
    rfq = tmp_path / "rfq.txt"
    rfq.write_text(text, encoding="utf-8")
    (tmp_path / "customers.csv").write_text(CUSTOMERS, encoding="utf-8")
    found = ModelExtraction(customer_name=None, lines=[model_line()], non_item_rows=[1])
    result = extract_rfq(rfq, lambda _: found, tmp_path / "customers.csv")
    assert result.customer_id == expected


def test_column_label_is_not_a_unit_and_mentioned_unit_is_flagged(tmp_path):
    text = "Acme\nbolts qty 300 (we usually get boxes)"
    line = model_line(text="bolts qty 300 (we usually get boxes)", quantity=300, unit="qty")
    result = run(tmp_path, text, [line], [1]).lines[0]
    assert result.unit is None and "unit_unclear" in result.flags


def test_words_from_the_same_row_are_not_a_later_change(tmp_path):
    line = model_line(text="widgets", correction="4 boxes")
    result = run(tmp_path, "Acme\n4 boxes widgets", [line], [1]).lines[0]
    assert "changed_by_later_message" not in result.flags and result.note is None


def test_change_written_above_the_original_is_recorded(tmp_path):
    line = model_line(source_rows=[2, 3], text="gaskets - qty 20", quantity=40, unit=None,
                      correction="bump gaskets to 40")
    result = run(tmp_path, "Acme\nbump gaskets to 40\ngaskets - qty 20", [line], [1]).lines[0]
    assert result.quantity == 40 and "changed_by_later_message" in result.flags
    assert result.note.startswith('Original: "gaskets - qty 20".')
