"""Ingest Tier A legislation from VietLex into chunk JSONL."""

from __future__ import annotations

import io
import json
import os
import sys
from datetime import date, datetime
from typing import Any, Dict, Iterator, List, Optional

import requests
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from schema.chunk import LegislationChunk
from tools.chunking.legislation import parse_legislation_chunks, slug_doc_id

VIETLEX_API_BASE = "https://vietlex.vn/api/v1"
LEGISLATION_DUMP_URL = f"{VIETLEX_API_BASE}/dump"
DOCUMENT_API_URL = f"{VIETLEX_API_BASE}/document/{{doc_id}}"


def load_tier_a_manifest(path: str) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, list):
        raise ValueError(f"Expected a YAML list in {path}")
    return data


def _parse_date(value: Any) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    text = str(value)[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def normalize_dump_row(row: Dict[str, Any]) -> Dict[str, Any]:
    tinh_trang = row.get("tinhTrang") or row.get("tinh_trang") or "con_hieu_luc"
    linh_vuc = row.get("linhVuc") or row.get("linh_vuc") or []
    if isinstance(linh_vuc, str):
        linh_vuc = [linh_vuc]

    return {
        "id": row.get("id"),
        "so_hieu": row.get("soHieu") or row.get("so_hieu"),
        "ten": row.get("title") or row.get("ten"),
        "loai": row.get("loai") or row.get("kind") or "",
        "linh_vuc": linh_vuc,
        "co_quan_ban_hanh": row.get("coQuanBanHanh") or row.get("co_quan_ban_hanh") or "",
        "ngay_ban_hanh": _parse_date(row.get("ngayBanHanh") or row.get("ngay_ban_hanh")),
        "ngay_hieu_luc": _parse_date(row.get("ngayHieuLuc") or row.get("ngay_hieu_luc")),
        "tinh_trang": tinh_trang,
        "dia_phuong": row.get("diaPhuong") or row.get("dia_phuong"),
        "nguon": "vietlex",
        "url": row.get("url") or "",
        "is_hop_nhat": bool(row.get("isHopNhat") or row.get("is_hop_nhat")),
        "replaces": row.get("replaces"),
    }


def iter_vietlex_dump(url: str = LEGISLATION_DUMP_URL) -> Iterator[Dict[str, Any]]:
    with requests.get(url, stream=True, timeout=180) as response:
        response.raise_for_status()
        for line in response.iter_lines(decode_unicode=True):
            if not line:
                continue
            row = json.loads(line)
            if row.get("_type"):
                continue
            yield row


def extract_text_from_pdf(pdf_url: str) -> str:
    import pdfplumber

    response = requests.get(pdf_url, timeout=120)
    response.raise_for_status()
    parts: List[str] = []
    with pdfplumber.open(io.BytesIO(response.content)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                parts.append(page_text)
    return "\n".join(parts)


def _first_present(data: Dict[str, Any], *keys: str) -> Optional[str]:
    for key in keys:
        value = data.get(key)
        if value:
            return str(value)
    return None


def fetch_document_text(doc_data: Dict[str, Any]) -> str:
    for key in ("fullText", "full_text", "text_content", "text", "content", "markdown"):
        value = doc_data.get(key)
        if isinstance(value, str) and value.strip():
            return value

    pdf_url = _first_present(
        doc_data,
        "pdfUrl",
        "pdf_url",
        "downloadUrl",
        "download_url",
        "fileUrl",
        "file_url",
    )
    if pdf_url:
        if pdf_url.startswith("/"):
            pdf_url = f"https://vietlex.vn{pdf_url}"
        return extract_text_from_pdf(pdf_url)

    pdf_path = _first_present(doc_data, "pdfPath", "pdf_path", "filePath", "file_path")
    if pdf_path:
        if not pdf_path.startswith("http"):
            pdf_path = f"https://vietlex.vn/api/file/{pdf_path.lstrip('/')}"
        return extract_text_from_pdf(pdf_path)

    raise ValueError("No text or PDF source found in document payload")


def build_doc_meta(
    dump_row: Dict[str, Any],
    tier_entry: Dict[str, Any],
    doc_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    meta = normalize_dump_row(dump_row)
    if tier_entry.get("linh_vuc"):
        meta["linh_vuc"] = tier_entry["linh_vuc"]
    if tier_entry.get("ten"):
        meta["ten"] = tier_entry["ten"]
    if doc_payload:
        payload_meta = normalize_dump_row(doc_payload)
        for key, value in payload_meta.items():
            if value not in (None, "", []):
                meta[key] = value
    return meta


def ingest_vietlex_legislation(
    output_chunk_dir: str = "data/legislation/chunks",
    output_manifest_path: str = "data/legislation/manifest.jsonl",
    tier_a_manifest_path: str = "data/legislation/tier_a.yaml",
) -> None:
    print("Starting VietLex legislation ingestion...")

    tier_a_docs = load_tier_a_manifest(tier_a_manifest_path)
    tier_by_so_hieu = {entry["so_hieu"]: entry for entry in tier_a_docs}
    tier_a_so_hieu = set(tier_by_so_hieu)
    print(f"Loaded {len(tier_a_so_hieu)} Tier A documents from {tier_a_manifest_path}.")

    dump_index: Dict[str, Dict[str, Any]] = {}
    for row in iter_vietlex_dump():
        so_hieu = row.get("soHieu") or row.get("so_hieu")
        if so_hieu in tier_a_so_hieu:
            dump_index[so_hieu] = row

    missing = sorted(tier_a_so_hieu - set(dump_index))
    if missing:
        print(f"Warning: {len(missing)} Tier A so_hieu not found in dump: {missing}")

    all_chunks: List[LegislationChunk] = []
    ingested_docs_info: List[Dict[str, Any]] = []

    for so_hieu in sorted(tier_a_so_hieu):
        dump_row = dump_index.get(so_hieu)
        if not dump_row:
            continue

        doc_api_id = dump_row.get("id")
        if not doc_api_id:
            print(f"Skipping {so_hieu}: missing VietLex id.")
            continue

        doc_url = DOCUMENT_API_URL.format(doc_id=doc_api_id)
        try:
            print(f"Fetching {so_hieu} ({doc_api_id})...")
            doc_response = requests.get(doc_url, timeout=120)
            doc_response.raise_for_status()
            doc_data = doc_response.json()

            full_text = fetch_document_text(doc_data)
            doc_id = slug_doc_id(so_hieu)
            doc_meta = build_doc_meta(dump_row, tier_by_so_hieu[so_hieu], doc_data)

            chunks = parse_legislation_chunks(doc_id, doc_meta, full_text)
            all_chunks.extend(chunks)
            ingested_docs_info.append(
                {
                    "doc_id": doc_id,
                    "so_hieu": so_hieu,
                    "url": doc_meta.get("url"),
                    "chunk_count": len(chunks),
                    "version": datetime.utcnow().isoformat(),
                }
            )
            print(f"Processed {so_hieu}: {len(chunks)} chunks.")
        except Exception as exc:
            print(f"Error processing {so_hieu}: {exc}")

    os.makedirs(output_chunk_dir, exist_ok=True)
    chunk_file_path = os.path.join(output_chunk_dir, "legislation_chunks.jsonl")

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

    print("VietLex legislation ingestion finished.")


if __name__ == "__main__":
    ingest_vietlex_legislation()
