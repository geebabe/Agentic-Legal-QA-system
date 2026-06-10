"""Ingest Tier A legislation from Hugging Face vbpl dataset into chunk JSONL."""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from schema.chunk import LegislationChunk
from tools.chunking.legislation import parse_legislation_chunks, slug_doc_id

HF_DATASET_NAME = "doanhieung/vbpl"

# Column names in doanhieung/vbpl (Vietnamese labels from vbpl.vn)
F_ID = "id"
F_URL = "url"
F_TITLE = "Tiêu đề"
F_SO_HIEU = "Số ký hiệu"
F_NGAY_BAN_HANH = "Ngày ban hành"
F_LOAI = "Loại văn bản"
F_NGAY_HIEU_LUC = "Ngày có hiệu lực"
F_CO_QUAN = "Cơ quan ban hành/ Chức danh / Người ký"
F_PHAM_VI = "Phạm vi"
F_TINH_TRANG = "Tình trạng hiệu lực"
F_MARKDOWN = "markdown_content"
F_HTML = "html_content"
F_LINH_VUC = "Lĩnh vực"


def load_tier_a_manifest(path: str) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, list):
        raise ValueError(f"Expected a YAML list in {path}")
    return data


def normalize_so_hieu(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return re.sub(r"\s+", "", text)


def _parse_date(value: Any) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def normalize_tinh_trang(value: Any) -> str:
    text = str(value or "").lower()
    if "còn hiệu lực" in text or "con hieu luc" in text:
        return "con_hieu_luc"
    if "một phần" in text or "1 phần" in text:
        return "het_hieu_luc_1_phan"
    if "hết hiệu lực" in text or "het hieu luc" in text:
        return "het_hieu_luc"
    return "con_hieu_luc"


def _linh_vuc_list(row: Dict[str, Any], tier_entry: Dict[str, Any]) -> List[str]:
    if tier_entry.get("linh_vuc"):
        return list(tier_entry["linh_vuc"])
    raw = row.get(F_LINH_VUC)
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(item) for item in raw]
    return [part.strip() for part in str(raw).split(",") if part.strip()]


def _issuing_authority(value: Any) -> str:
    if not value:
        return ""
    text = str(value).strip()
    return text.split("/")[0].strip() if "/" in text else text


def _dia_phuong(pham_vi: Any) -> Optional[str]:
    if not pham_vi:
        return None
    text = str(pham_vi).strip()
    if not text or text.lower() in {"toàn quốc", "toan quoc", "trung ương", "trung uong"}:
        return None
    return text


def html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_document_text(row: Dict[str, Any]) -> str:
    markdown = row.get(F_MARKDOWN)
    if isinstance(markdown, str) and markdown.strip():
        return markdown.strip()
    html = row.get(F_HTML)
    if isinstance(html, str) and html.strip():
        return html_to_text(html)
    raise ValueError("No markdown_content or html_content in dataset row")


def build_doc_meta(row: Dict[str, Any], tier_entry: Dict[str, Any]) -> Dict[str, Any]:
    so_hieu = normalize_so_hieu(row.get(F_SO_HIEU)) or tier_entry["so_hieu"]
    return {
        "so_hieu": so_hieu,
        "ten": tier_entry.get("ten") or row.get(F_TITLE) or "",
        "loai": row.get(F_LOAI) or "",
        "linh_vuc": _linh_vuc_list(row, tier_entry),
        "co_quan_ban_hanh": _issuing_authority(row.get(F_CO_QUAN)),
        "ngay_ban_hanh": _parse_date(row.get(F_NGAY_BAN_HANH)),
        "ngay_hieu_luc": _parse_date(row.get(F_NGAY_HIEU_LUC)),
        "tinh_trang": normalize_tinh_trang(row.get(F_TINH_TRANG)),
        "dia_phuong": _dia_phuong(row.get(F_PHAM_VI)),
        "nguon": "vbpl",
        "url": row.get(F_URL) or "",
        "is_hop_nhat": "hợp nhất" in str(row.get(F_TITLE) or "").lower(),
        "replaces": None,
    }


def _normalize_title(text: str) -> str:
    text = str(text or "").lower()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _title_match_score(row_title: str, tier_ten: str) -> int:
    row_norm = _normalize_title(row_title)
    tier_norm = _normalize_title(tier_ten)
    if not row_norm or not tier_norm:
        return 0
    if tier_norm in row_norm or row_norm in tier_norm:
        return 100
    words = [word for word in tier_norm.split() if len(word) > 2]
    if not words:
        return 0
    hits = sum(1 for word in words if word in row_norm)
    return int(100 * hits / len(words))


def _row_score(
    row: Dict[str, Any],
    tier_entry: Dict[str, Any],
) -> Tuple[int, int, int, int]:
    in_effect = 1 if normalize_tinh_trang(row.get(F_TINH_TRANG)) == "con_hieu_luc" else 0
    title_score = _title_match_score(str(row.get(F_TITLE) or ""), tier_entry.get("ten", ""))
    loai_match = 0
    expected_loai = tier_entry.get("loai")
    if expected_loai:
        row_loai = str(row.get(F_LOAI) or "").strip().lower()
        loai_match = 1 if row_loai == str(expected_loai).lower() else 0
    text_len = len(row.get(F_MARKDOWN) or row.get(F_HTML) or "")
    return in_effect, title_score, loai_match, text_len


def _update_best_row(
    best_by_so_hieu: Dict[str, Dict[str, Any]],
    tier_by_so_hieu: Dict[str, Dict[str, Any]],
    row_dict: Dict[str, Any],
) -> None:
    so_hieu = normalize_so_hieu(row_dict.get(F_SO_HIEU))
    if so_hieu not in tier_by_so_hieu:
        return
    tier_entry = tier_by_so_hieu[so_hieu]
    current = best_by_so_hieu.get(so_hieu)
    if current is None or _row_score(row_dict, tier_entry) > _row_score(current, tier_entry):
        best_by_so_hieu[so_hieu] = row_dict


def _index_hf_rows_streaming(
    tier_so_hieu: set[str],
    tier_by_so_hieu: Dict[str, Dict[str, Any]],
    dataset_name: str = HF_DATASET_NAME,
) -> Dict[str, Dict[str, Any]]:
    from datasets import load_dataset

    print(f"Streaming {dataset_name} (fallback when parquet download fails)...")
    dataset = load_dataset(dataset_name, split="train", streaming=True)
    best_by_so_hieu: Dict[str, Dict[str, Any]] = {}

    for row in dataset:
        _update_best_row(best_by_so_hieu, tier_by_so_hieu, dict(row))

    missing = tier_so_hieu - set(best_by_so_hieu)
    if missing:
        print(f"Second streaming pass for title fallback ({len(missing)} docs)...")
        dataset = load_dataset(dataset_name, split="train", streaming=True)
        fallback_best: Dict[str, Tuple[Tuple[int, int, int, int], Dict[str, Any]]] = {}
        for row in dataset:
            row_dict = dict(row)
            for so_hieu in missing:
                score = _row_score(row_dict, tier_by_so_hieu[so_hieu])
                if score[1] < 60:
                    continue
                current = fallback_best.get(so_hieu)
                if current is None or score > current[0]:
                    fallback_best[so_hieu] = (score, row_dict)
        for so_hieu, (_, row_dict) in fallback_best.items():
            best_by_so_hieu[so_hieu] = row_dict
            print(f"  Title match: {so_hieu} -> {row_dict.get(F_TITLE)}")

    print(f"Matched {len(best_by_so_hieu)} / {len(tier_so_hieu)} Tier A documents in HF dataset.")
    return best_by_so_hieu


def _index_hf_rows_parquet(
    tier_so_hieu: set[str],
    tier_by_so_hieu: Dict[str, Dict[str, Any]],
    dataset_name: str = HF_DATASET_NAME,
    hf_token: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    import pandas as pd
    from huggingface_hub import hf_hub_download

    token = hf_token or os.getenv("HF_TOKEN")
    endpoint = os.getenv("HF_ENDPOINT", "https://huggingface.co")

    print(f"Downloading {dataset_name}/vbpl.parquet (cached after first run)...")
    parquet_path = hf_hub_download(
        repo_id=dataset_name,
        filename="vbpl.parquet",
        repo_type="dataset",
        token=token,
        endpoint=endpoint,
    )
    print(f"Parquet cached at: {parquet_path}")

    print("Reading and filtering dataset...")
    df = pd.read_parquet(
        parquet_path,
        columns=[
            F_ID, F_URL, F_TITLE, F_SO_HIEU, F_NGAY_BAN_HANH, F_LOAI,
            F_NGAY_HIEU_LUC, F_CO_QUAN, F_PHAM_VI, F_TINH_TRANG,
            F_MARKDOWN, F_HTML, F_LINH_VUC,
        ],
    )

    best_by_so_hieu: Dict[str, Dict[str, Any]] = {}
    for _, row in df.iterrows():
        _update_best_row(best_by_so_hieu, tier_by_so_hieu, row.to_dict())

    missing = tier_so_hieu - set(best_by_so_hieu)
    if missing:
        print(f"Title fallback scan for {len(missing)} docs...")
        fallback_best: Dict[str, Tuple[Tuple[int, int, int, int], Dict[str, Any]]] = {}
        for _, row in df.iterrows():
            row_dict = row.to_dict()
            for so_hieu in missing:
                score = _row_score(row_dict, tier_by_so_hieu[so_hieu])
                if score[1] < 60:
                    continue
                current = fallback_best.get(so_hieu)
                if current is None or score > current[0]:
                    fallback_best[so_hieu] = (score, row_dict)
        for so_hieu, (_, row_dict) in fallback_best.items():
            best_by_so_hieu[so_hieu] = row_dict
            print(f"  Title match: {so_hieu} -> {row_dict.get(F_TITLE)}")
    print(f"Matched {len(best_by_so_hieu)} / {len(tier_so_hieu)} Tier A documents in HF dataset.")
    return best_by_so_hieu


def index_hf_rows(
    tier_so_hieu: set[str],
    tier_by_so_hieu: Dict[str, Dict[str, Any]],
    dataset_name: str = HF_DATASET_NAME,
    hf_token: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    try:
        return _index_hf_rows_parquet(tier_so_hieu, tier_by_so_hieu, dataset_name, hf_token)
    except Exception as exc:
        print(f"Parquet download failed ({exc}); falling back to streaming.")
        return _index_hf_rows_streaming(tier_so_hieu, tier_by_so_hieu, dataset_name)


def load_local_corpus_text(corpus_dir: str, doc_id: str) -> Optional[str]:
    for ext in (".txt", ".md"):
        path = os.path.join(corpus_dir, f"{doc_id}{ext}")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                return handle.read()
    return None


def _log(message: str) -> None:
    print(message, flush=True)


def ingest_vbpl_hf_legislation(
    output_chunk_dir: str = "data/legislation/chunks",
    output_manifest_path: str = "data/legislation/manifest.jsonl",
    tier_a_manifest_path: str = "data/legislation/tier_a.yaml",
    local_corpus_dir: str = "data/legislation/corpus",
    hf_token: Optional[str] = None,
) -> None:
    _log("Starting VBPL HF legislation ingestion...")

    tier_a_docs = load_tier_a_manifest(tier_a_manifest_path)
    tier_by_so_hieu = {normalize_so_hieu(entry["so_hieu"]): entry for entry in tier_a_docs}
    tier_so_hieu = set(tier_by_so_hieu)

    hf_rows = index_hf_rows(tier_so_hieu, tier_by_so_hieu, hf_token=hf_token)

    all_chunks: List[LegislationChunk] = []
    ingested_docs_info: List[Dict[str, Any]] = []

    for so_hieu in sorted(tier_so_hieu):
        tier_entry = tier_by_so_hieu[so_hieu]
        doc_id = slug_doc_id(so_hieu)
        source = "hf_vbpl"
        row: Optional[Dict[str, Any]] = hf_rows.get(so_hieu)

        try:
            if row is not None:
                full_text = extract_document_text(row)
                doc_meta = build_doc_meta(row, tier_entry)
            else:
                full_text = load_local_corpus_text(local_corpus_dir, doc_id)
                if not full_text:
                    print(f"Skipping {so_hieu}: not in HF dataset and no local file in {local_corpus_dir}.")
                    continue
                source = "local_corpus"
                doc_meta = build_doc_meta({F_SO_HIEU: so_hieu, F_TITLE: tier_entry.get("ten")}, tier_entry)

            chunks = parse_legislation_chunks(doc_id, doc_meta, full_text)
            all_chunks.extend(chunks)
            ingested_docs_info.append(
                {
                    "doc_id": doc_id,
                    "so_hieu": so_hieu,
                    "source": source,
                    "url": doc_meta.get("url"),
                    "chunk_count": len(chunks),
                    "version": datetime.utcnow().isoformat(),
                }
            )
            print(f"Processed {so_hieu} ({source}): {len(chunks)} chunks.")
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

    missing = sorted(tier_so_hieu - set(hf_rows))
    if missing:
        print(
            f"Note: {len(missing)} Tier A document(s) were not found in HF — "
            f"add text files under {local_corpus_dir}/{{doc_id}}.txt if needed:"
        )
        for so_hieu in missing:
            print(f"  - {so_hieu} -> {slug_doc_id(so_hieu)}.txt")

    print("VBPL HF legislation ingestion finished.")


if __name__ == "__main__":
    ingest_vbpl_hf_legislation(hf_token=os.getenv("HF_TOKEN"))