import json
import re

from src.rag import generate_text, GenerationError
from src.vector_store import get_retriever


def study_items(topic, context, instruction, schema, count, unique_field):
    if context is None:
        retriever = get_retriever()
        if not retriever:
            raise ValueError("Upload a PDF before generating study material.")
        context = "\n\n".join(d.page_content for d in retriever.invoke(topic))
    raw = generate_text(
        instruction + " Return only a JSON array.",
        f"Topic: {topic}\n\nExcerpts:\n{context}",
    )
    raw = re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$", "", raw, flags=re.I)
    try:
        data = json.loads(raw)
        if not isinstance(data, list) or len(data) != count:
            raise ValueError("Unexpected item count")
        items = [schema.model_validate(item).model_dump() for item in data]
        if len({item[unique_field].casefold() for item in items}) != count:
            raise ValueError("Repeated item")
        return items
    except ValueError:
        raise GenerationError("Provider returned invalid study material.") from None
