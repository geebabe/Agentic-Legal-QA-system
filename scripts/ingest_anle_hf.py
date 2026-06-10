"""Ingest case law from Hugging Face anle dataset into chunk JSONL."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from schema.chunk import CaseLawChunk
from tools.chunking.case_law import parse_case_law_chunks

HF_DATASET_NAME = "tmquan/anle-toaan-gov-vn"


def load_filter_config(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _record_year(record: Dict[str, Any]) -> Optional[int]:
    year = record.get("year")
    if isinstance(year, int):
        return year
    doc_code = record.get("doc_code") or ""
    match = None
    if isinstance(doc_code, str):
        parts = doc_code.split("/")
        if len(parts) >= 2 and parts[1].isdigit():
            match = int(parts[1])
    return match


def matches_tier_2_filter(record: Dict[str, Any], tier_2_filter: Dict[str, Any]) -> bool:
    for key, expected in tier_2_filter.items():
        record_value = record.get(key)
        if key == "year_gte":
            year = _record_year(record)
            if year is None or year < expected:
                return False
        elif isinstance(expected, list):
            if record_value not in expected:
                return False
        elif record_value != expected:
            return False
    return True


def select_tier_1_records(
    hf_data: Any,
    tier_1_config: Dict[str, Any],
) -> List[Dict[str, Any]]:
    if tier_1_config.get("filter") == "precedent_number IS NOT NULL":
        return [record for record in hf_data if record.get("precedent_number") is not None]
    return []


def select_tier_2_records(
    hf_data: Any,
    tier_2_config: Dict[str, Any],
) -> List[Dict[str, Any]]:
    tier_2_filter = tier_2_config.get("filter", {})
    max_per_case_type = tier_2_config.get("max_per_case_type", 30)
    case_type_counts: Dict[str, int] = {}
    selected: List[Dict[str, Any]] = []

    for record in hf_data:
        if not matches_tier_2_filter(record, tier_2_filter):
            continue
        case_type = record.get("case_type") or "unknown"
        if case_type_counts.get(case_type, 0) >= max_per_case_type:
            continue
        case_type_counts[case_type] = case_type_counts.get(case_type, 0) + 1
        selected.append(record)

    return selected


def build_doc_meta(record: Dict[str, Any]) -> Dict[str, Any]:
    doc_code = record.get("doc_code") or record.get("doc_name")
    return {
        "doc_name": record.get("doc_name") or doc_code,
        "doc_code": doc_code,
        "doc_type": record.get("doc_type") or "unknown",
        "case_type": record.get("case_type") or "unknown",
        "doc_subtype": record.get("doc_subtype") or "unknown",
        "court_level": record.get("court_level") or "unknown",
        "year": _record_year(record),
        "precedent_number": record.get("precedent_number"),
        "issuing_authority": record.get("issuing_authority") or "",
        "jurisdiction": record.get("jurisdiction") or "",
        "detail_url": record.get("detail_url") or record.get("pdf_url") or "",
        "principle_text": record.get("principle_text"),
        "applied_article_code": record.get("applied_article_code"),
        "applied_article_number": record.get("applied_article_number"),
        "applied_article_clause": record.get("applied_article_clause"),
    }


def ingest_anle_hf_case_law(
    output_chunk_dir: str = "data/case_law/chunks",
    output_manifest_path: str = "data/case_law/manifest.jsonl",
    tier_1_config_path: str = "data/case_law/tier_1_filter.json",
    tier_2_config_path: str = "data/case_law/tier_2_filter.json",
    include_tier_2: bool = False,
) -> None:
    print("Starting Hugging Face case law ingestion...")

    from datasets import load_dataset

    tier_1_config = load_filter_config(tier_1_config_path)
    tier_2_config = load_filter_config(tier_2_config_path)

    # Default HF config is "documents" (one row per doc with markdown + structure_json).
    dataset = load_dataset(HF_DATASET_NAME, "documents", split="train")
    hf_data = dataset
    print(f"Loaded {len(hf_data)} records from {HF_DATASET_NAME} (documents/train).")

    tier_1_records = select_tier_1_records(hf_data, tier_1_config)
    tier_2_records = select_tier_2_records(hf_data, tier_2_config) if include_tier_2 else []
    print(f"Tier 1: {len(tier_1_records)} records. Tier 2: {len(tier_2_records)} records.")

    tier_1_sections = set(tier_1_config.get("chunk_sections", ["findings", "decision"]))
    tier_2_sections = set(tier_2_config.get("chunk_sections", ["findings", "decision"]))
    include_principle = "principle_text" in tier_1_config.get("extra_chunks", ["principle_text"])

    combined_records: List[Dict[str, Any]] = []
    seen_doc_codes: Set[str] = set()

    for record in tier_1_records + tier_2_records:
        doc_code = record.get("doc_code") or record.get("doc_name")
        if not doc_code or doc_code in seen_doc_codes:
            continue
        seen_doc_codes.add(doc_code)
        combined_records.append(record)

    print(f"Total unique records for chunking: {len(combined_records)}")

    all_chunks: List[CaseLawChunk] = []
    ingested_docs_info: List[Dict[str, Any]] = []

    for record in combined_records:
        doc_id = record.get("doc_name") or record.get("doc_code")
        if not doc_id:
            continue

        is_tier_1 = record.get("precedent_number") is not None
        chunk_sections = tier_1_sections if is_tier_1 else tier_2_sections
        doc_meta = build_doc_meta(record)

        try:
            chunks = parse_case_law_chunks(
                doc_id,
                doc_meta,
                record.get("structure_json", {}),
                record.get("extracted_json", {}),
                chunk_sections=chunk_sections,
                include_principle=include_principle and is_tier_1,
            )
            all_chunks.extend(chunks)
            ingested_docs_info.append(
                {
                    "doc_id": doc_id,
                    "doc_code": doc_meta["doc_code"],
                    "url": doc_meta["detail_url"],
                    "tier": 1 if is_tier_1 else 2,
                    "chunk_count": len(chunks),
                    "version": datetime.utcnow().isoformat(),
                }
            )
            print(f"Processed {doc_id}: {len(chunks)} chunks.")
        except Exception as exc:
            print(f"Error processing {doc_id}: {exc}")

    os.makedirs(output_chunk_dir, exist_ok=True)
    chunk_file_path = os.path.join(output_chunk_dir, "case_law_chunks.jsonl")

    if all_chunks:
        with open(chunk_file_path, "w", encoding="utf-8") as handle:
            for chunk in all_chunks:
                handle.write(chunk.model_dump_json() + "\n")
        print(f"Wrote {len(all_chunks)} chunks to {chunk_file_path}")
    else:
        print("No chunks generated.")

    if ingested_docs_info:
        os.makedirs(os.path.dirname(output_manifest_path), exist_ok=True)
        with open(output_manifest_path, "w", encoding="utf-8") as handle:
            for doc_info in ingested_docs_info:
                handle.write(json.dumps(doc_info, ensure_ascii=False) + "\n")
        print(f"Wrote manifest to {output_manifest_path}")

    print("Hugging Face case law ingestion finished.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Ingest case law from Hugging Face.")
    parser.add_argument(
        "--include-tier-2",
        action="store_true",
        help="Also ingest filtered bản án (Tier 2). Default: Tier 1 án lệ only.",
    )
    args = parser.parse_args()
    ingest_anle_hf_case_law(include_tier_2=args.include_tier_2)
