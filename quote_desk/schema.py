"""The validated shape of an outputs/*.json file."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MatchMethod = Literal["ridgeline_part_number", "cross_reference", "description", "llm"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LineItem(Strict):
    line: int = Field(ge=1)
    as_written: str = Field(min_length=1)
    quantity: int | float | None = Field(gt=0, allow_inf_nan=False)
    unit: str | None
    ridgeline_part_number: str | None
    match_method: MatchMethod | None
    confidence: float | None = Field(ge=0, le=1)
    needs_review: bool
    flags: list[str]
    note: str | None = None

    @model_validator(mode="after")
    def gaps_are_flagged(self):
        missing = self.quantity is None or self.ridgeline_part_number is None
        if missing and not (self.needs_review and self.flags):
            raise ValueError("a line with no quantity or part number must be flagged for review")
        return self


class RfqResult(Strict):
    rfq_id: str
    customer_id: str | None
    customer_name: str | None
    lines: list[LineItem] = Field(min_length=1)
    non_item_rows: list[str]
