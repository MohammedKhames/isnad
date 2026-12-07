"""PDF -> structured chunks with page numbers (the heart of "Isnad").

Pipeline:
  1. Docling parses the PDF into a structured document (paragraphs, headings,
     tables) in reading order, remembering the page of every element.
  2. Docling's HybridChunker splits it into chunks that:
       * follow the document structure (never mixes two sections if avoidable),
       * stay under a token limit measured with OUR embedding model's tokenizer
         (BGE-M3), so no chunk gets cut off when we embed it.
  3. If the PDF is mirrored (visual order), numbers and brackets are fixed.
  4. Each chunk is normalized and saved with its metadata:
     source file, pages, headings, language.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from docling.chunking import HybridChunker
from docling.document_converter import DocumentConverter
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from pydantic import BaseModel

from app.ingestion.arabic import fix_visual_order, has_reversed_digits, normalize_arabic

EMBEDDING_MODEL = "BAAI/bge-m3"   # the tokenizer must match the embedding model
MAX_TOKENS = 512                  # chunk size limit (in BGE-M3 tokens)


class Chunk(BaseModel):
    chunk_id: str              # stable id: same file + same position -> same id
    source_file: str           # e.g. "eg_labor_law_ar.pdf"
    chunk_index: int           # order inside the document
    page_start: int            # first page this chunk comes from (1-based)
    page_end: int              # last page (a chunk can cross a page break)
    headings: list[str]        # section path, e.g. ["المادة السابعة"]
    language: str              # "ar" | "en" | "mixed"
    text: str                  # clean text shown to the user / cited
    text_for_embedding: str    # headings + text: gives the embedding more context
    token_count: int


def detect_language(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en"
    arabic_ratio = sum("؀" <= c <= "ۿ" for c in letters) / len(letters)
    if arabic_ratio > 0.7:
        return "ar"
    if arabic_ratio < 0.3:
        return "en"
    return "mixed"


def _pages_of(chunk) -> list[int]:
    """Collect every page number Docling recorded for the items in this chunk."""
    pages = {prov.page_no for item in chunk.meta.doc_items for prov in item.prov}
    return sorted(pages) or [0]


def chunk_pdf(pdf_path: Path, page_range: tuple[int, int] | None = None,
              source_name: str | None = None) -> list[Chunk]:
    """source_name = the name shown in citations (defaults to the file name on disk)."""
    source_name = source_name or pdf_path.name
    converter = DocumentConverter()
    kwargs = {"page_range": page_range} if page_range else {}
    document = converter.convert(pdf_path, **kwargs).document

    # Is this a mirrored (visual-order) PDF? Decide once for the whole document.
    mirrored = has_reversed_digits(normalize_arabic(document.export_to_text()))

    def clean(text: str) -> str:
        text = normalize_arabic(text)
        return fix_visual_order(text) if mirrored else text

    tokenizer = HuggingFaceTokenizer.from_pretrained(EMBEDDING_MODEL, max_tokens=MAX_TOKENS)
    chunker = HybridChunker(tokenizer=tokenizer, merge_peers=True)

    chunks: list[Chunk] = []
    for index, raw in enumerate(chunker.chunk(document)):
        text = clean(raw.text)
        if not text:
            continue
        embed_text = clean(chunker.contextualize(raw))
        pages = _pages_of(raw)
        chunk_id = hashlib.sha256(f"{source_name}:{index}".encode()).hexdigest()[:16]
        chunks.append(Chunk(
            chunk_id=chunk_id,
            source_file=source_name,
            chunk_index=index,
            page_start=pages[0],
            page_end=pages[-1],
            headings=[clean(h) for h in (raw.meta.headings or [])],
            language=detect_language(text),
            text=text,
            text_for_embedding=embed_text,
            token_count=tokenizer.count_tokens(embed_text),
        ))
    return chunks
