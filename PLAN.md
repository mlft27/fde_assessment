# Ridgeline Quote Desk: Project Plan

Source: REQUIREMENTS.md, plus the data pack's README, checker and answer key. Items are ticked only when done and verified.

## Phase 0: Setup
- [x] Interaction log rules (CLAUDE.md), .env.example, .gitignore
- [x] REQUIREMENTS.md and README draft
- [x] Python project skeleton (`quote_desk/`, `tests/`, requirements.txt), check_submission.py copied to root
- [x] Need from you: challenge description (Part 4 points, photo stub format); it is not in the folder

## Phase 1: Ingest and extract
- [x] Read text, email chains, PDF and Excel; photo becomes a flagged stub
- [x] LLM extraction with a strict schema: quantity, unit, text as written, customer, non-item rows
- [x] Apply later corrections in forwarded chains

## Phase 2: Match and validate
- [x] Exact Ridgeline part number, then cross_reference.csv
- [x] Agentic RAG fallback with LangChain (embedding and keyword retrieval), checked against the catalog
- [x] Confidence on every match; flag unknown, ambiguous, discontinued, unit-mismatch and "same as last order" lines

## Phase 3: Outputs and evaluation
- [x] Write all six outputs/*.json in the checker's format
- [x] Score rfq_01 to 03: extraction accuracy, match precision and recall (only the evaluator reads the answer key)
- [x] Pick the review threshold from results; write evaluation/results.json

## Phase 4: Hardening and submission
- [x] Unit tests with no API calls; confirm US endpoint and models
- [x] Finish README (run commands, approach, metrics, Part 4 bullets)
- [ ] Run check_submission.py with no FAIL lines; commit and push when you ask
