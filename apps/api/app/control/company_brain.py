"""Company Brain: tenant-isolated PDF, DOCX, and TXT knowledge ingestion & cited retrieval."""

import hashlib
import io
import re
from typing import Dict, List, Tuple

import fitz
from docx import Document as DocxDocument
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk, KnowledgeDocument

ALLOWED_EXTENSIONS = {"txt", "pdf", "docx"}


def extract_text_from_bytes(file_name: str, raw_bytes: bytes) -> Tuple[str, str]:
    """Extract plain text from uploaded TXT, PDF, or DOCX bytes."""
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: txt, pdf, docx.")

    if ext == "txt":
        return raw_bytes.decode("utf-8", errors="replace"), ext

    if ext == "pdf":
        with fitz.open(stream=raw_bytes, filetype="pdf") as pdf_doc:
            pages = [page.get_text() or "" for page in pdf_doc]
        return "\n\n".join(pages).strip(), ext

    doc = DocxDocument(io.BytesIO(raw_bytes))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n\n".join(paragraphs).strip(), ext


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 120) -> List[str]:
    """Split extracted document text into overlapping chunks for cited retrieval."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    chunks: List[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        chunks.append(cleaned[start:end].strip())
        if end == len(cleaned):
            break
        start = max(start + 1, end - overlap)
    return chunks


def ingest_knowledge_document(
    db: Session,
    tenant_id: str,
    title: str,
    category: str,
    file_name: str,
    raw_bytes: bytes,
    uploaded_by_user_id: str | None = None,
) -> KnowledgeDocument:
    """Parse, chunk, and persist a tenant-scoped Company Brain document with checksum."""
    extracted, file_type = extract_text_from_bytes(file_name, raw_bytes)
    if not extracted.strip():
        raise ValueError("Uploaded document contains no extractable text.")

    checksum = hashlib.sha256(raw_bytes).hexdigest()
    chunks = chunk_text(extracted)
    source_ref = f"company_brain://{tenant_id}/{file_name}"

    doc = KnowledgeDocument(
        tenant_id=tenant_id,
        title=title,
        category=category,
        file_name=file_name,
        file_type=file_type,
        source_reference=source_ref,
        checksum_sha256=checksum,
        chunk_count=len(chunks),
        uploaded_by_user_id=uploaded_by_user_id,
    )
    db.add(doc)
    db.flush()

    for idx, chunk_content in enumerate(chunks):
        db.add(
            KnowledgeChunk(
                tenant_id=tenant_id,
                document_id=doc.id,
                chunk_index=idx,
                content=chunk_content,
                source_reference=f"{source_ref}#chunk-{idx}",
                metadata_json={"title": title, "category": category, "chunk_index": idx},
            )
        )
    db.commit()
    db.refresh(doc)
    return doc


def retrieve_company_knowledge(
    db: Session,
    tenant_id: str,
    query: str,
    limit: int = 5,
) -> List[Dict[str, object]]:
    """Retrieve tenant-isolated knowledge snippets ranked by keyword overlap with citations."""
    terms = {t.lower() for t in re.findall(r"[a-zA-Z0-9]{2,}", query)}
    chunks = (
        db.query(KnowledgeChunk)
        .filter(KnowledgeChunk.tenant_id == tenant_id)
        .all()
    )
    scored: List[Tuple[int, KnowledgeChunk]] = []
    for chunk in chunks:
        lowered = chunk.content.lower()
        overlap = sum(1 for term in terms if term in lowered) if terms else 1
        if overlap > 0 or not terms:
            scored.append((overlap, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    results: List[Dict[str, object]] = []
    for score, chunk in scored[:limit]:
        results.append(
            {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "source_reference": chunk.source_reference,
                "relevance_score": score,
                "metadata": chunk.metadata_json,
            }
        )
    return results
