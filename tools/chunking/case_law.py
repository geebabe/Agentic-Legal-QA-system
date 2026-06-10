import json
from collections import defaultdict
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from schema.chunk import CaseLawChunk

SECTION_LABELS = {
    "header": "Đầu trang",
    "case_summary": "Tóm tắt",
    "findings": "Lý do",
    "decision": "Quyết định",
    "footer": "Cuối trang",
    "principle": "Nguyên tắc",
}

SKIP_SECTIONS = {"header", "footer"}


def _parse_json_field(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        return json.loads(value)
    return {}


def _normalize_statute_refs(extracted_json: Dict[str, Any]) -> List[str]:
    refs = extracted_json.get("statute_refs", [])
    if not isinstance(refs, list):
        return []
    normalized: List[str] = []
    for ref in refs:
        if isinstance(ref, str):
            normalized.append(ref)
        elif isinstance(ref, dict):
            code = ref.get("code") or ref.get("article_code")
            dieu = ref.get("article_number") or ref.get("dieu")
            khoan = ref.get("clause") or ref.get("khoan")
            if code and dieu is not None:
                label = f"{code}_dieu_{dieu}"
                if khoan is not None:
                    label = f"{code}_khoan_{khoan}_dieu_{dieu}"
                normalized.append(label)
    return normalized


def _section_label(section_kind: str) -> str:
    return SECTION_LABELS.get(section_kind, section_kind.replace("_", " ").title())


def _iter_section_paragraphs(
    structure: Dict[str, Any],
) -> Iterator[Tuple[Optional[str], Dict[str, Any], int]]:
    """Yield (section_kind, paragraph, index_in_section) from structure_json.

    HF anle documents config uses flat top-level ``paragraphs`` linked by
    ``section_id``; older samples nest paragraphs under ``sections``.
    """
    top_level_paragraphs = structure.get("paragraphs")
    if top_level_paragraphs:
        by_section_id: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for paragraph in top_level_paragraphs:
            section_id = paragraph.get("section_id")
            if section_id:
                by_section_id[section_id].append(paragraph)

        for section in structure.get("sections", []):
            section_kind = section.get("kind")
            section_id = section.get("section_id")
            for para_idx, paragraph in enumerate(by_section_id.get(section_id, [])):
                yield section_kind, paragraph, para_idx
        return

    for section in structure.get("sections", []):
        section_kind = section.get("kind")
        for para_idx, paragraph in enumerate(section.get("paragraphs", [])):
            yield section_kind, paragraph, para_idx


def parse_case_law_chunks(
    doc_id: str,
    doc_meta: Dict[str, Any],
    structure_json: Any,
    extracted_json: Any,
    *,
    chunk_sections: Optional[Set[str]] = None,
    include_principle: bool = True,
) -> List[CaseLawChunk]:
    """Map HF structure_json into case-law retrieval chunks."""
    structure = _parse_json_field(structure_json)
    extracted = _parse_json_field(extracted_json)
    statute_refs = _normalize_statute_refs(extracted)

    doc_name = doc_meta.get("doc_name") or doc_id
    doc_code = doc_meta.get("doc_code") or doc_name
    chunks: List[CaseLawChunk] = []

    common = {
        "doc_name": doc_name,
        "doc_code": doc_code,
        "doc_type": doc_meta.get("doc_type") or "unknown",
        "case_type": doc_meta.get("case_type") or "unknown",
        "doc_subtype": doc_meta.get("doc_subtype") or "unknown",
        "court_level": doc_meta.get("court_level") or "unknown",
        "year": doc_meta.get("year"),
        "precedent_number": doc_meta.get("precedent_number"),
        "issuing_authority": doc_meta.get("issuing_authority") or "",
        "jurisdiction": doc_meta.get("jurisdiction") or "",
        "detail_url": doc_meta.get("detail_url") or "",
        "applied_article_code": doc_meta.get("applied_article_code"),
        "applied_article_number": doc_meta.get("applied_article_number"),
        "applied_article_clause": doc_meta.get("applied_article_clause"),
        "statute_refs": statute_refs,
    }

    principle_text = doc_meta.get("principle_text")
    if include_principle and principle_text:
        chunks.append(
            CaseLawChunk(
                chunk_id=f"{doc_id}_an_le_principle",
                chunk_type="an_le_principle",
                text=principle_text,
                char_start=0,
                char_end=len(principle_text),
                section_kind="principle",
                paragraph_kind="principle_text",
                index_in_section=0,
                breadcrumb=f"{doc_code} > Nguyên tắc áp dụng",
                **common,
            )
        )

    allowed_sections = chunk_sections
    for section_kind, paragraph, para_idx in _iter_section_paragraphs(structure):
        if not section_kind or section_kind in SKIP_SECTIONS:
            continue
        if allowed_sections is not None and section_kind not in allowed_sections:
            continue

        paragraph_text = paragraph.get("text")
        if not paragraph_text:
            continue

        marker = paragraph.get("marker")
        breadcrumb = f"{doc_code} > {_section_label(section_kind)}"
        if marker:
            breadcrumb += f" > {marker}"

        chunks.append(
            CaseLawChunk(
                chunk_id=f"{doc_id}_sec_{section_kind}_p_{para_idx}",
                chunk_type="paragraph",
                text=paragraph_text,
                char_start=paragraph.get("char_start", 0),
                char_end=paragraph.get("char_end", len(paragraph_text)),
                section_kind=section_kind,
                paragraph_kind=paragraph.get("kind") or "text",
                paragraph_marker=marker,
                page=paragraph.get("page"),
                index_in_section=para_idx,
                breadcrumb=breadcrumb,
                **common,
            )
        )

    return chunks


if __name__ == "__main__":
    sample_doc_meta = {
        "doc_name": "38_2021_DS_PT",
        "doc_code": "38/2021/DS-PT",
        "doc_type": "ban_an",
        "case_type": "dan_su",
        "doc_subtype": "phuc_tham",
        "court_level": "cap_cao",
        "year": 2021,
        "precedent_number": None,
        "issuing_authority": "TAND Cấp cao tại Hà Nội",
        "jurisdiction": "Hà Nội",
        "detail_url": "https://anle.toaan.gov.vn/",
        "principle_text": "Nguyên tắc áp dụng chung của án lệ.",
        "applied_article_code": "2015/QH13",
        "applied_article_number": 425,
        "applied_article_clause": 1,
    }

    sample_structure_json = {
        "sections": [
            {
                "kind": "header",
                "paragraphs": [{"text": "HEADER TEXT", "kind": "text"}],
            },
            {
                "kind": "findings",
                "paragraphs": [
                    {
                        "text": "[1] Xét thấy, nội dung vụ án...",
                        "kind": "numbered_finding",
                        "marker": "[1]",
                        "page": 4,
                        "char_start": 200,
                        "char_end": 300,
                    }
                ],
            },
            {
                "kind": "decision",
                "paragraphs": [
                    {
                        "text": "[1] Quyết định của Hội đồng xét xử...",
                        "kind": "numbered_decision",
                        "marker": "[1]",
                        "page": 5,
                        "char_start": 500,
                        "char_end": 600,
                    }
                ],
            },
        ]
    }

    sample_extracted_json = {
        "statute_refs": ["2015/QH13_dieu_425", "2015/QH13_khoan_1_dieu_425"]
    }

    result = parse_case_law_chunks(
        "38_2021_DS_PT",
        sample_doc_meta,
        sample_structure_json,
        sample_extracted_json,
        chunk_sections={"findings", "decision"},
    )
    for chunk in result:
        print(chunk.chunk_type, chunk.chunk_id)
