# Ridgeline Quote Desk

## Repository

https://github.com/mlft27/fde_assessment

## How to Run

> **Status:** the pipeline and evaluation script are not written yet.

Copy `.env.example` to `.env` and fill in the values.

**TODO:** add the install, pipeline and evaluation commands.

## Approach

This is the planned design.

**Extraction.** Each RFQ (text, PDF, Excel, email chain or photo) is read and turned into line items with quantity, unit and the text as written. The photo may be a stub.

**Matching.** Each line is tried in order of how much it can be trusted:

1. Exact Ridgeline part number.
2. Competitor part number in `cross_reference.csv`.
3. Description match against `products.csv` using embeddings.
4. LLM choice among the closest candidates.

**Most important decision.** Flag, don't guess. A line that is ambiguous or below the confidence threshold gets `needs_review`, because a wrong part on a quote costs more than a manual check.

**Model provider and region.** OpenAI. A US data-residency endpoint can be set with `OPENAI_BASE_URL`. **TODO:** state the models and region actually used.

## Evaluation

Scored against the answer key for `rfq_01` to `rfq_03`. Only the evaluation script reads the key. Proposed definitions:

| Metric | Computation |
|---|---|
| `extraction_accuracy` | Expected lines extracted with the correct quantity and unit, divided by all expected lines |
| `match_precision` | Correct part numbers among lines matched without review, divided by all lines matched without review |
| `match_recall` | Correct part numbers among lines matched without review, divided by all expected lines that have a part number |

**Threshold.** The default is 0.8 (`MATCH_REVIEW_THRESHOLD`). It is a starting value that has not been tuned. **TODO:** record the chosen value and the results that justify it.

**Growing the set.** Add reviewers' corrections as labelled examples, and cover the hard cases: unknown competitor numbers, vague references such as "same as last order", unit mismatches and poor scans. Keep part of the set unseen while tuning the threshold.

## Production

Proposed design:

```mermaid
flowchart LR
    A[RFQ: email, PDF, Excel, photo] --> B[Ingest]
    B --> C[Extract line items]
    C --> D[Match]
    P[(Products and cross reference)] --> D
    D --> E{Confident?}
    E -- Yes --> F[Draft quote]
    E -- No --> G[Human review]
    G --> F
    G --> H[(Labelled examples)]
    H --> I[Evaluation]
```

**TODO:** add a few short bullets for each Part 4 point.
