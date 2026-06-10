from datetime import date
from typing import List, Optional

from pydantic import BaseModel


class LegislationChunk(BaseModel):
    chunk_id: str
    chunk_type: str
    text: str
    char_start: int
    char_end: int

    doc_id: str
    so_hieu: str
    ten: str
    loai: str
    linh_vuc: List[str]
    co_quan_ban_hanh: str
    ngay_ban_hanh: Optional[date] = None
    ngay_hieu_luc: Optional[date] = None
    tinh_trang: str
    dia_phuong: Optional[str] = None
    nguon: str
    url: str

    chuong: Optional[str] = None
    chuong_so: Optional[int] = None
    dieu: Optional[int] = None
    khoan: Optional[int] = None
    diem: Optional[str] = None
    parent_chunk_id: Optional[str] = None
    breadcrumb: str
    is_hop_nhat: bool = False
    replaces: Optional[List[str]] = None


class CaseLawChunk(BaseModel):
    chunk_id: str
    chunk_type: str
    text: str
    char_start: int
    char_end: int

    doc_name: str
    doc_code: str
    doc_type: str
    case_type: str
    doc_subtype: str
    court_level: str
    year: Optional[int] = None
    precedent_number: Optional[str] = None
    issuing_authority: str
    jurisdiction: str
    detail_url: str

    section_kind: str
    paragraph_kind: str
    paragraph_marker: Optional[str] = None
    page: Optional[int] = None
    index_in_section: int
    breadcrumb: str

    applied_article_code: Optional[str] = None
    applied_article_number: Optional[int] = None
    applied_article_clause: Optional[int] = None
    statute_refs: List[str] = []
