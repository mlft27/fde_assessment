# Ridgeline Quote Desk

## Repository

https://github.com/mlft27/fde_assessment

## How to Run

Python 3.12. Copy `.env.example` to `.env`, fill in the values, then:

```
python -m venv .venv
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m quote_desk            # pipeline: all six RFQs -> outputs/
python evaluation/evaluate.py   # metrics -> evaluation/results.json
python -m pytest -q             # tests, no API calls
```

## Approach

**Extraction.** Text, PDF and Excel are read into numbered rows, and a model returns line items through LangChain structured output. Code then checks each value against the source; anything unsupported is left empty and flagged. The photo is a stub.

**Matching.** Each line is tried in this order:

1. Exact Ridgeline part number.
2. Competitor part number in `cross_reference.csv`, with lower confidence for noted or old mappings.
3. Agentic RAG: a LangChain agent searches `products.csv` (embeddings plus keywords), as often as it needs, and proposes a part.

The agent's proposal is accepted only if it retrieved that part and the part has every size and rating asked for. A keyword matcher checks it independently: when the two do not agree, the line goes to review.

**Confidence.** Every matched line has a score from 0 to 1. Scores are set by rule from how the match was made; they are not measured probabilities yet.

**Most important decision.** Flag, don't guess. A wrong part on a quote costs more than a manual check.

**Model provider and region.** OpenAI `gpt-4o` and `text-embedding-3-small`, through the US endpoint (`https://us.api.openai.com/v1`). LangSmith tracing is switched off.

## Evaluation

Scored against the answer keys for `rfq_01` to `rfq_03` (19 lines). Only `evaluation/evaluate.py` reads them.

| Metric | Computation | Result |
|---|---|---|
| `extraction_accuracy` | Expected lines extracted with the correct quantity and unit / expected lines | 0.95 (18/19) |
| `match_precision` | Correct part numbers among lines matched without review / lines matched without review | 1.00 (9/9) |
| `match_recall` | Correct part numbers among lines matched without review / expected lines with a part number | 0.53 (9/17) |

Counting the proposals that go to review too, precision and recall are both 1.00. The one extraction miss is a unit: `PAIL` as the customer wrote it, `EA` in the key.

**These results are optimistic.** The matching rules were developed while looking at these same three RFQs, and 19 lines is very few.

**Threshold.** 0.8 (`MATCH_REVIEW_THRESHOLD`). Precision and recall are the same from 0.5 to 0.9 on this data, so the results do not justify one value over another; flags, not the score, decide what goes to review. 0.8 keeps agent-only picks (at most 0.75) with a person.

**Growing the set.** Add reviewers' corrections as labelled examples, and cover the hard cases: unknown competitor numbers, vague references such as "same as last order", unit mismatches and poor scans. Keep part of the set unseen while tuning.

## Production

Solid lines are built. Dashed lines are proposed.

```mermaid
flowchart TD
    M[Quotes mailbox] -.-> A[RFQ: email, PDF, Excel, photo]
    A --> B[Read rows]
    A -- photo or unreadable --> S[Whole RFQ flagged]
    B --> C[LLM line extraction]
    C --> K[Checks against the source]
    K --> N{Ridgeline number?}
    N -- Yes --> Q[Score and flag]
    N -- No --> X{In cross-reference?}
    X -- Yes --> Q
    X -- No --> G[Agentic RAG over catalog]
    G --> V[Catalog and size guards]
    V --> Q
    Q --> D[Draft JSON]
    S --> D
    D -.-> R[Specialist reviews and approves every quote]
    R -.-> E[Pricing and stock systems]
    R -.-> L[(Corrections)]
    L -.-> T[Evaluation set and cross-reference updates]
```

Price and stock come from the existing systems; the model never produces them.

**When extraction fails or a new format appears**
- Built: unsupported file types and PDF pages with no text flag the whole RFQ. Values not found in the source are left empty, and rows the model skips become flagged lines.
- Gap: a failed model call stops the run. Next: retry, then flag the whole RFQ so it lands in the specialist's queue.
- There are no per-customer templates, so a new layout in text, PDF or Excel needs no new code, though accuracy on it is unproven. A new file type needs a new reader and is flagged until then.
- Add each failed or heavily corrected RFQ to the evaluation set.

**Monitoring and alerts** (proposed; the limits are starting guesses to reset after two weeks of data)

| Monitor | Alert when |
|---|---|
| Share of lines needing review | 15 points above the previous week |
| Specialist changes to lines marked OK | above 2% in a week |
| Unmatched lines, per customer | doubles week on week |
| Whole-RFQ failures and model errors | above 2% of RFQs in a day |
| Time from email to draft | above 5 minutes |
| Tokens per RFQ | twice the usual level |

**Rough cost and latency per RFQ**
- About 6 seconds and 3,200 `gpt-4o` tokens (2,800 in, 430 out), averaged over one run of the six samples.
- About 1 US cent at a list price of $2.50 / $10 per million input / output tokens (third-party listing; confirm, including any US data-residency surcharge). Embeddings are not counted.
- At 400 RFQs a week: about $5 a week. Real RFQs may be much longer than the samples.

**How reviewer corrections improve the system** (not built)
- Store the proposed line, the corrected line, the reason and the reviewer.
- A confirmed competitor number goes to a queue for the cross-reference sheet; after approval it matches without the agent.
- Confirmed lines become evaluation examples, and abbreviations reviewers resolve become matching synonyms.
- With enough corrections, set confidence scores and the threshold from measured precision instead of rules.

**With two more weeks**
1. Retries and whole-RFQ flagging on model errors.
2. A simple review screen that shows each line beside its source and captures corrections.
3. A labelled set of 50 or more real RFQs, with some kept unseen.
4. Photo and scanned-PDF reading, always sent to review.
5. Customer order history, to resolve "same as last order".
6. Mailbox intake and a US-hosted deployment, run alongside the current process.
