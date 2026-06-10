import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from schema.chunk import LegislationChunk

CHUONG_REGEX = re.compile(r"^Chương\s+([IVXLCDM\d]+)\s*[\.．]?\s*(.*)$", re.IGNORECASE)
DIEU_REGEX = re.compile(r"^Điều\s+(\d+)([a-zđ]?)\s*[\.．]\s*(.*)$", re.IGNORECASE)
KHOAN_REGEX = re.compile(r"^(\d+)\.\s+(.*)$")
DIEM_REGEX = re.compile(r"^([a-zđ])\)\s+(.*)$", re.IGNORECASE)

DIEU_SPLIT_THRESHOLD = 1500
_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_MD_HEADING_RE = re.compile(r"^[#]+\s*")
_MD_MARKER_RE = re.compile(r"[*_]{1,3}")
_INLINE_CHUONG_RE = re.compile(
    r"(?<!\n)\s*(Chương\s+[IVXLCDM\d]+)\s*",
    re.IGNORECASE,
)
_INLINE_DIEU_RE = re.compile(
    r"(?<!\n)\s*(Điều\s+\d+[a-zđ]?)",
    re.IGNORECASE,
)
_INLINE_KHOAN_RE = re.compile(r"(?<=[.;:!?])\s+(\d+)\.\s+")


def _strip_md_markers(text: str) -> str:
    text = _MD_HEADING_RE.sub("", text)
    text = _MD_MARKER_RE.sub("", text)
    return text.strip()


def preprocess_legislation_text(text: str) -> str:
    """Normalize vbpl-style markdown so Chương/Điều/Khoản land on their own lines."""
    text = text.replace("\r\n", "\n")
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = _INLINE_CHUONG_RE.sub(r"\n\1 ", text)
    text = _INLINE_DIEU_RE.sub(r"\n\1", text)
    text = _INLINE_KHOAN_RE.sub(r"\n\1. ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def roman_to_int(value: str) -> Optional[int]:
    value = value.strip().upper()
    if value.isdigit():
        return int(value)
    total = 0
    prev = 0
    for ch in reversed(value):
        if ch not in _ROMAN_VALUES:
            return None
        cur = _ROMAN_VALUES[ch]
        if cur < prev:
            total -= cur
        else:
            total += cur
            prev = cur
    return total or None


def slug_doc_id(so_hieu: str) -> str:
    return re.sub(r"[^\w]+", "_", so_hieu).strip("_")


@dataclass
class TextSpan:
    lines: List[Tuple[int, str]] = field(default_factory=list)

    def append(self, offset: int, text: str) -> None:
        self.lines.append((offset, text))

    @property
    def text(self) -> str:
        return "\n".join(line for _, line in self.lines)

    @property
    def char_start(self) -> int:
        return self.lines[0][0] if self.lines else 0

    @property
    def char_end(self) -> int:
        if not self.lines:
            return 0
        offset, line = self.lines[-1]
        return offset + len(line)


@dataclass
class KhoanBlock:
    number: int
    span: TextSpan = field(default_factory=TextSpan)


@dataclass
class DieuBlock:
    number: int
    title: str
    span: TextSpan = field(default_factory=TextSpan)
    khoan_blocks: List[KhoanBlock] = field(default_factory=list)


@dataclass
class ChuongBlock:
    label: str
    number: Optional[int]
    title: str
    span: TextSpan = field(default_factory=TextSpan)
    dieu_blocks: List[DieuBlock] = field(default_factory=list)


@dataclass
class ParsedDocument:
    preamble: TextSpan = field(default_factory=TextSpan)
    chuong_blocks: List[ChuongBlock] = field(default_factory=list)
    orphan_dieu_blocks: List[DieuBlock] = field(default_factory=list)


def _parse_structure(text: str) -> ParsedDocument:
    parsed = ParsedDocument()
    current_chuong: Optional[ChuongBlock] = None
    current_dieu: Optional[DieuBlock] = None
    current_khoan: Optional[KhoanBlock] = None
    in_dieu = False

    offset = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        line_offset = text.find(raw_line, offset)
        if line_offset < 0:
            line_offset = offset
        offset = line_offset + len(raw_line) + 1

        if not line:
            continue

        clean = _strip_md_markers(line)
        chuong_match = CHUONG_REGEX.match(clean)
        dieu_match = DIEU_REGEX.match(clean)
        khoan_match = KHOAN_REGEX.match(clean) if in_dieu else None

        if chuong_match:
            current_chuong = ChuongBlock(
                label=f"Chương {chuong_match.group(1)}",
                number=roman_to_int(chuong_match.group(1)),
                title=chuong_match.group(2).strip(),
            )
            current_chuong.span.append(line_offset, line)
            parsed.chuong_blocks.append(current_chuong)
            current_dieu = None
            current_khoan = None
            in_dieu = False
            continue

        if dieu_match:
            dieu_num = int(dieu_match.group(1))
            dieu_title = dieu_match.group(3).strip()
            current_dieu = DieuBlock(number=dieu_num, title=dieu_title)
            current_dieu.span.append(line_offset, line)
            if current_chuong is not None:
                current_chuong.dieu_blocks.append(current_dieu)
            else:
                parsed.orphan_dieu_blocks.append(current_dieu)
            current_khoan = None
            in_dieu = True
            continue

        if khoan_match and current_dieu is not None:
            current_khoan = KhoanBlock(number=int(khoan_match.group(1)))
            current_khoan.span.append(line_offset, line)
            current_dieu.khoan_blocks.append(current_khoan)
            continue

        diem_match = DIEM_REGEX.match(clean)
        if diem_match and current_khoan is not None:
            current_khoan.span.append(line_offset, line)
            continue

        if current_khoan is not None:
            current_khoan.span.append(line_offset, line)
        elif current_dieu is not None:
            current_dieu.span.append(line_offset, line)
        elif current_chuong is not None:
            current_chuong.span.append(line_offset, line)
        else:
            parsed.preamble.append(line_offset, line)

    return parsed


def _base_meta(doc_id: str, doc_meta: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "doc_id": doc_id,
        "so_hieu": doc_meta.get("so_hieu", ""),
        "ten": doc_meta.get("ten", ""),
        "loai": doc_meta.get("loai", ""),
        "linh_vuc": doc_meta.get("linh_vuc", []),
        "co_quan_ban_hanh": doc_meta.get("co_quan_ban_hanh", ""),
        "ngay_ban_hanh": doc_meta.get("ngay_ban_hanh"),
        "ngay_hieu_luc": doc_meta.get("ngay_hieu_luc"),
        "tinh_trang": doc_meta.get("tinh_trang", "con_hieu_luc"),
        "dia_phuong": doc_meta.get("dia_phuong"),
        "nguon": doc_meta.get("nguon", "vietlex"),
        "url": doc_meta.get("url", ""),
        "is_hop_nhat": doc_meta.get("is_hop_nhat", False),
        "replaces": doc_meta.get("replaces"),
    }


def _make_chunk(
    *,
    chunk_id: str,
    chunk_type: str,
    text: str,
    char_start: int,
    char_end: int,
    breadcrumb: str,
    parent_chunk_id: Optional[str],
    chuong: Optional[str] = None,
    chuong_so: Optional[int] = None,
    dieu: Optional[int] = None,
    khoan: Optional[int] = None,
    diem: Optional[str] = None,
    base: Dict[str, Any],
) -> LegislationChunk:
    return LegislationChunk(
        chunk_id=chunk_id,
        chunk_type=chunk_type,
        text=text,
        char_start=char_start,
        char_end=char_end,
        breadcrumb=breadcrumb,
        parent_chunk_id=parent_chunk_id,
        chuong=chuong,
        chuong_so=chuong_so,
        dieu=dieu,
        khoan=khoan,
        diem=diem,
        **base,
    )


def _emit_dieu_chunks(
    doc_id: str,
    base: Dict[str, Any],
    ten: str,
    chuong: Optional[ChuongBlock],
    dieu: DieuBlock,
    chunks: List[LegislationChunk],
) -> None:
    chuong_label = chuong.label if chuong else None
    chuong_so = chuong.number if chuong else None
    chuong_chunk_id = f"{doc_id}_chuong_{chuong_so}" if chuong_so is not None else None
    dieu_chunk_id = f"{doc_id}_dieu_{dieu.number}"
    breadcrumb_base = f"{ten}"
    if chuong_label:
        breadcrumb_base += f" > {chuong_label}"
    breadcrumb_base += f" > Điều {dieu.number}"

    dieu_text = dieu.span.text
    if len(dieu_text) <= DIEU_SPLIT_THRESHOLD or not dieu.khoan_blocks:
        chunks.append(
            _make_chunk(
                chunk_id=dieu_chunk_id,
                chunk_type="dieu",
                text=dieu_text,
                char_start=dieu.span.char_start,
                char_end=dieu.span.char_end,
                breadcrumb=breadcrumb_base,
                parent_chunk_id=chuong_chunk_id,
                chuong=chuong_label,
                chuong_so=chuong_so,
                dieu=dieu.number,
                base=base,
            )
        )
        return

    for khoan in dieu.khoan_blocks:
        chunks.append(
            _make_chunk(
                chunk_id=f"{dieu_chunk_id}_khoan_{khoan.number}",
                chunk_type="khoan",
                text=khoan.span.text,
                char_start=khoan.span.char_start,
                char_end=khoan.span.char_end,
                breadcrumb=f"{breadcrumb_base} > Khoản {khoan.number}",
                parent_chunk_id=dieu_chunk_id,
                chuong=chuong_label,
                chuong_so=chuong_so,
                dieu=dieu.number,
                khoan=khoan.number,
                base=base,
            )
        )


def parse_legislation_chunks(
    doc_id: str,
    doc_meta: Dict[str, Any],
    text: str,
) -> List[LegislationChunk]:
    """Parse legislation text into hierarchical retrieval chunks."""
    if not text or not text.strip():
        return []

    resolved_doc_id = doc_id or slug_doc_id(doc_meta.get("so_hieu", "doc"))
    base = _base_meta(resolved_doc_id, doc_meta)
    ten = base["ten"]
    parsed = _parse_structure(preprocess_legislation_text(text))
    chunks: List[LegislationChunk] = []

    if parsed.preamble.text.strip():
        chunks.append(
            _make_chunk(
                chunk_id=f"{resolved_doc_id}_van_ban",
                chunk_type="van_ban",
                text=parsed.preamble.text,
                char_start=parsed.preamble.char_start,
                char_end=parsed.preamble.char_end,
                breadcrumb=ten,
                parent_chunk_id=None,
                base=base,
            )
        )

    for chuong in parsed.chuong_blocks:
        if chuong.span.text.strip():
            chuong_chunk_id = f"{resolved_doc_id}_chuong_{chuong.number or len(chunks)}"
            chunks.append(
                _make_chunk(
                    chunk_id=chuong_chunk_id,
                    chunk_type="chuong",
                    text=chuong.span.text,
                    char_start=chuong.span.char_start,
                    char_end=chuong.span.char_end,
                    breadcrumb=f"{ten} > {chuong.label}",
                    parent_chunk_id=f"{resolved_doc_id}_van_ban",
                    chuong=chuong.label,
                    chuong_so=chuong.number,
                    base=base,
                )
            )
        for dieu in chuong.dieu_blocks:
            _emit_dieu_chunks(resolved_doc_id, base, ten, chuong, dieu, chunks)

    for dieu in parsed.orphan_dieu_blocks:
        _emit_dieu_chunks(resolved_doc_id, base, ten, None, dieu, chunks)

    return chunks


if __name__ == "__main__":
    sample_meta = {
        "so_hieu": "45/2019/QH14",
        "ten": "Bộ luật Lao động",
        "loai": "Luật",
        "linh_vuc": ["lao_dong"],
        "co_quan_ban_hanh": "Quốc hội",
        "ngay_ban_hanh": date(2019, 11, 20),
        "ngay_hieu_luc": date(2021, 1, 1),
        "tinh_trang": "con_hieu_luc",
        "nguon": "vietlex",
        "url": "https://vietlex.vn/45-2019-qh14",
        "is_hop_nhat": False,
    }

    sample_text = """
Bộ luật Lao động

Chương IX. Hợp đồng lao động

Điều 145. Hợp đồng lao động
1. Hợp đồng lao động là sự thỏa thuận giữa người lao động và người sử dụng lao động về việc làm có trả lương, điều kiện làm việc, quyền và nghĩa vụ của mỗi bên trong lao động.
    a) Trường hợp hai bên thỏa thuận bằng lời nói thì nội dung cơ bản của hợp đồng lao động bao gồm:

Điều 146. Các loại hợp đồng lao động
1. Hợp đồng lao động gồm:
    a) Hợp đồng lao động không xác định thời hạn.
    b) Hợp đồng lao động xác định thời hạn.
"""

    for chunk in parse_legislation_chunks("45_2019_QH14", sample_meta, sample_text):
        print(chunk.chunk_type, chunk.chunk_id, len(chunk.text))
