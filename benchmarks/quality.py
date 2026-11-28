import json
from pathlib import Path
from statistics import mean


def evaluate(store, documents):
    cases = json.loads(Path("benchmarks/passages.json").read_text())
    rows = []
    for question, source, page, anchor in cases:

        def relevant(doc):
            cleaned = " ".join(doc.page_content.replace("•", " ").split()).casefold()
            return (
                doc.metadata["source"] == source
                and doc.metadata["page"] == page
                and anchor.casefold() in cleaned
            )

        gold = sum(map(relevant, documents))
        if not gold:
            raise ValueError(f"Missing labeled passage for {question}")
        for method, found in [
            ("similarity", store.similarity_search(question, k=4)),
            ("mmr", store.max_marginal_relevance_search(question, k=4, fetch_k=10)),
        ]:
            ranks = [i for i, doc in enumerate(found, 1) if relevant(doc)]
            rows.append(
                dict(
                    question=question,
                    method=method,
                    relevant_chunks=gold,
                    ranks=ranks,
                    hit=float(bool(ranks)),
                    precision=len(ranks) / 4,
                    recall=len(ranks) / gold,
                    reciprocal_rank=1 / ranks[0] if ranks else 0,
                    distinct_pages=len(
                        {(d.metadata["source"], d.metadata["page"]) for d in found}
                    ),
                )
            )
    return dict(
        rows=rows,
        means={
            method: {
                k: mean(r[k] for r in rows if r["method"] == method)
                for k in (
                    "hit",
                    "precision",
                    "recall",
                    "reciprocal_rank",
                    "distinct_pages",
                )
            }
            for method in ("similarity", "mmr")
        },
    )
