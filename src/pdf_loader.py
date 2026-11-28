from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:
    import fitz

from src.config import settings
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def load_and_split_pdf(file_path: str, source: str | None = None) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks = []
    with fitz.open(file_path) as pdf:
        if not pdf.is_pdf or pdf.needs_pass:
            raise ValueError("A readable, unencrypted PDF is required.")
        if len(pdf) > settings.max_pdf_pages:
            raise ValueError("PDF exceeds the page limit.")
        characters = 0
        for number, page in enumerate(pdf, 1):
            text = page.get_text().replace("\x00", "").strip()
            characters += len(text)
            if characters > settings.max_text_chars:
                raise ValueError("PDF exceeds the extracted text limit.")
            metadata = {"source": source or Path(file_path).name, "page": number}
            chunks.extend(splitter.create_documents([text], metadatas=[metadata]))
    return chunks
