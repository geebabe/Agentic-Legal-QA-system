"""BM25 indexing & search over legislation and case-law chunk JSONL files."""

import json
import os
import pickle
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

_ROOT = Path(__file__).parent.parent
_INDEX_DIR = _ROOT / "data" / "index"

_LEGISLATION_CHUNKS = _ROOT / "data" / "legislation" / "chunks" / "legislation_chunks.jsonl"
_CASE_LAW_CHUNKS = _ROOT / "data" / "case_law" / "chunks" / "case_law_chunks.jsonl"

# ── text field builders ──────────────────────────────────────────────────────

def _leg_text(c: dict) -> str:
    parts = [
        c.get("so_hieu", ""),
        c.get("ten", ""),
        c.get("breadcrumb", ""),
        c.get("chuong", ""),
        f"Điều {c['dieu']}" if c.get("dieu") else "",
        c.get("text", ""),
    ]
    return " ".join(p for p in parts if p)


def _case_text(c: dict) -> str:
    parts = [
        c.get("doc_code", ""),
        c.get("breadcrumb", ""),
        c.get("text", ""),
    ]
    return " ".join(p for p in parts if p)


def _tokenize(text: str) -> list[str]:
    return text.lower().split()


# ── index persistence ────────────────────────────────────────────────────────

def _index_path(name: str) -> Path:
    return _INDEX_DIR / f"{name}.pkl"


def _save_index(name: str, bm25: BM25Okapi, docs: list[dict]) -> None:
    _INDEX_DIR.mkdir(parents=True, exist_ok=True)
    with open(_index_path(name), "wb") as f:
        pickle.dump({"bm25": bm25, "docs": docs}, f)


def _load_index(name: str) -> tuple[BM25Okapi, list[dict]]:
    path = _index_path(name)
    if not path.exists():
        raise FileNotFoundError(
            f"Index '{name}' not found at {path}. Run build_index() first."
        )
    with open(path, "rb") as f:
        data = pickle.load(f)
    return data["bm25"], data["docs"]


# ── index builder ────────────────────────────────────────────────────────────

def _read_jsonl(path: Path) -> list[dict]:
    chunks = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                chunks.append(json.loads(line))
    return chunks


def build_index() -> None:
    """Read both chunk JSONL files, build BM25 indexes, save under data/index/.

    Creates three index files:
      - legislation.pkl
      - case_law.pkl
      - unified.pkl  (both corpora merged, for mixed intent)
    """
    leg_docs = _read_jsonl(_LEGISLATION_CHUNKS)
    case_docs = _read_jsonl(_CASE_LAW_CHUNKS)

    leg_corpus = [_tokenize(_leg_text(c)) for c in leg_docs]
    case_corpus = [_tokenize(_case_text(c)) for c in case_docs]

    _save_index("legislation", BM25Okapi(leg_corpus), leg_docs)
    print(f"Built legislation index: {len(leg_docs)} chunks")

    _save_index("case_law", BM25Okapi(case_corpus), case_docs)
    print(f"Built case_law index: {len(case_docs)} chunks")

    unified_docs = leg_docs + case_docs
    unified_corpus = leg_corpus + case_corpus
    _save_index("unified", BM25Okapi(unified_corpus), unified_docs)
    print(f"Built unified index: {len(unified_docs)} chunks")


# ── filter helpers ───────────────────────────────────────────────────────────

_LEG_FILTER_KEYS = {"loai", "linh_vuc", "tinh_trang", "dia_phuong", "so_hieu", "chunk_type"}
_CASE_FILTER_KEYS = {"case_type", "chunk_type", "court_level", "doc_type", "doc_subtype", "precedent_number"}


def _matches(chunk: dict, filters: dict[str, Any]) -> bool:
    for key, value in filters.items():
        if key not in chunk:
            continue
        field = chunk[key]
        if isinstance(field, list):
            # list field: value must be in the list (or list of values)
            if isinstance(value, list):
                if not any(v in field for v in value):
                    return False
            else:
                if value not in field:
                    return False
        else:
            if isinstance(value, list):
                if field not in value:
                    return False
            else:
                if field != value:
                    return False
    return True


# ── BM25 post-retrieval boosting ─────────────────────────────────────────────

def _boost_score(score: float, chunk: dict, query_lower: str) -> float:
    if chunk.get("so_hieu") and chunk["so_hieu"].lower() in query_lower:
        score += 3.0
    if chunk.get("tinh_trang") == "con_hieu_luc":
        score += 1.0
    if chunk.get("is_hop_nhat"):
        score += 0.5
    if "án lệ" in query_lower and chunk.get("chunk_type") == "an_le_principle":
        score += 3.0
    return score


# ── core search ──────────────────────────────────────────────────────────────

def _search_index(
    index_name: str,
    query: str,
    filters: dict[str, Any],
    top_k: int,
) -> list[dict]:
    bm25, docs = _load_index(index_name)
    tokens = _tokenize(query)
    raw_scores = bm25.get_scores(tokens)
    query_lower = query.lower()

    results: list[tuple[float, dict]] = []
    for score, chunk in zip(raw_scores, docs):
        if not _matches(chunk, filters):
            continue
        boosted = _boost_score(float(score), chunk, query_lower)
        results.append((boosted, chunk))

    results.sort(key=lambda x: x[0], reverse=True)
    return [chunk for _, chunk in results[:top_k]]


# ── public API ───────────────────────────────────────────────────────────────

def local_retrieval(
    query: str,
    filters: dict[str, Any] | None = None,
    top_k: int = 5,
    intent: str = "mixed",
) -> list[dict]:
    """Search the local BM25 index with optional metadata filters.

    Args:
        query:   Natural-language or keyword query (Vietnamese).
        filters: Metadata key→value pairs applied before BM25 ranking.
                 Legislation keys: loai, linh_vuc, tinh_trang, dia_phuong,
                                   so_hieu, chunk_type
                 Case-law keys:    case_type, chunk_type, court_level,
                                   doc_type, doc_subtype, precedent_number
        top_k:   Maximum results to return.
        intent:  'legislation' | 'case_law' | 'mixed'
                 Controls which index(es) are searched.

    Returns:
        List of chunk dicts, best match first.
    """
    if filters is None:
        filters = {}

    if intent == "legislation":
        return _search_index("legislation", query, filters, top_k)

    if intent == "case_law":
        return _search_index("case_law", query, filters, top_k)

    # mixed: search both, merge, dedupe by chunk_id, re-rank by score
    bm25_leg, leg_docs = _load_index("legislation")
    bm25_case, case_docs = _load_index("case_law")
    query_lower = query.lower()
    tokens = _tokenize(query)

    scored: list[tuple[float, dict]] = []
    for score, chunk in zip(bm25_leg.get_scores(tokens), leg_docs):
        if not _matches(chunk, filters):
            continue
        scored.append((_boost_score(float(score), chunk, query_lower), chunk))

    for score, chunk in zip(bm25_case.get_scores(tokens), case_docs):
        if not _matches(chunk, filters):
            continue
        scored.append((_boost_score(float(score), chunk, query_lower), chunk))

    scored.sort(key=lambda x: x[0], reverse=True)

    seen: set[str] = set()
    results: list[dict] = []
    for _, chunk in scored:
        cid = chunk.get("chunk_id", "")
        if cid in seen:
            continue
        seen.add(cid)
        results.append(chunk)
        if len(results) >= top_k:
            break

    return results
