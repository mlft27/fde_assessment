"""python -m quote_desk [RFQ files]  ->  outputs/<rfq_id>.json"""

import sys
from pathlib import Path

from .config import load_settings
from .agent import AgentMatcher
from .extract import extract_rfq, langchain_extractor
from .llm import chat_model, embedding_model
from .match import Catalog, match_rfq

DATA = Path("ridgeline-quote-desk-data-pack")
DEFAULT_RFQS = [
    "rfq_01_email.txt", "rfq_02_clearwater.pdf", "rfq_03_tricounty.xlsx",
    "rfq_04_handwritten.png", "rfq_05_forwarded_chain.txt", "rfq_06_messy.txt",
]


def main(argv: list[str]) -> None:
    paths = [Path(a) for a in argv] or [DATA / "rfqs" / name for name in DEFAULT_RFQS]
    settings = load_settings()
    chat = chat_model(settings)
    extractor = langchain_extractor(chat)
    catalog = Catalog(DATA / "products.csv", DATA / "cross_reference.csv")
    agent = AgentMatcher(catalog, chat, embedding_model(settings))
    out = Path("outputs")
    out.mkdir(exist_ok=True)
    for path in paths:
        result = extract_rfq(path, extractor, DATA / "customers.csv")
        result = match_rfq(catalog, result, settings.review_threshold, agent=agent)
        target = out / f"{result.rfq_id}.json"
        target.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
        review = sum(line.needs_review for line in result.lines)
        print(f"{target}: {len(result.lines)} lines, {review} need review")


if __name__ == "__main__":
    main(sys.argv[1:])
