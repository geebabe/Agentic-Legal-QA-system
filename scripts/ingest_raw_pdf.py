#!/usr/bin/env python3
"""Ingest raw PDFs from data/raw_pdf into legislation chunks."""

import io
import json
import os
import sys
from pathlib import Path

import pdfplumber
import yaml

ROOT = Path(__file__).parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from schema.chunk import LegislationChunk
from tools.chunking.legislation import parse_legislation_chunks, slug_doc_id


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract all text from a PDF file."""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            pages = []
            for page in pdf.pages:
                text = page.extract_text() or ""
                if text.strip():
                    pages.append(text)
            return "\n\n".join(pages)
    except Exception as e:
        print(f"Error extracting text from {pdf_path}: {e}")
        return ""


def ingest_raw_pdfs(
    raw_pdf_dir: str = "data/raw_pdf",
    metadata_file: str = "data/raw_pdf/metadata.yaml",
    output_chunk_file: str = "data/legislation/chunks/legislation_chunks.jsonl",
    output_manifest_file: str = "data/legislation/manifest.jsonl",
) -> None:
    """Ingest PDFs from raw_pdf_dir using metadata."""

    print(f"Loading metadata from {metadata_file}...")
    with open(metadata_file, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    documents = config.get("documents", [])
    if not documents:
        print("No documents found in metadata.")
        return

    all_chunks: list[LegislationChunk] = []
    manifest_entries = []

    for doc_config in documents:
        filename = doc_config.get("filename")
        if not filename:
            print("Skipping entry without filename")
            continue

        pdf_path = os.path.join(raw_pdf_dir, filename)
        if not os.path.exists(pdf_path):
            print(f"Warning: PDF not found: {pdf_path}")
            continue

        so_hieu = doc_config.get("so_hieu", "UNKNOWN")
        print(f"\nProcessing {filename} ({so_hieu})...")

        # Extract text
        text = extract_text_from_pdf(pdf_path)
        if not text.strip():
            print(f"  Warning: No text extracted from {filename}")
            continue

        print(f"  Extracted {len(text)} characters")

        # Create metadata
        doc_meta = {
            "so_hieu": so_hieu,
            "ten": doc_config.get("ten", filename),
            "loai": doc_config.get("loai", ""),
            "linh_vuc": doc_config.get("linh_vuc", []),
            "co_quan_ban_hanh": doc_config.get("co_quan_ban_hanh", ""),
            "tinh_trang": "con_hieu_luc",
            "nguon": "raw_pdf",
            "url": "",
            "is_hop_nhat": False,
        }

        # Parse chunks
        doc_id = slug_doc_id(so_hieu)
        chunks = parse_legislation_chunks(doc_id, doc_meta, text)
        all_chunks.extend(chunks)

        print(f"  Generated {len(chunks)} chunks")

        manifest_entries.append({
            "doc_id": doc_id,
            "so_hieu": so_hieu,
            "filename": filename,
            "chunk_count": len(chunks),
        })

    # Write chunks
    os.makedirs(os.path.dirname(output_chunk_file), exist_ok=True)
    with open(output_chunk_file, "w", encoding="utf-8") as f:
        for chunk in all_chunks:
            f.write(chunk.model_dump_json() + "\n")
    print(f"\nWrote {len(all_chunks)} chunks to {output_chunk_file}")

    # Write manifest
    os.makedirs(os.path.dirname(output_manifest_file), exist_ok=True)
    with open(output_manifest_file, "w", encoding="utf-8") as f:
        for entry in manifest_entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"Wrote manifest to {output_manifest_file}")


if __name__ == "__main__":
    ingest_raw_pdfs()
