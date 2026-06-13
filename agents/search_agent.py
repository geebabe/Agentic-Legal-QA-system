"""Search agent — routes queries to local BM25 retrieval."""

from schema.state import AgentState
from tools.local_retrieval import local_retrieval
from utils.trace import detail, step

# Signals that strongly suggest a legislation-only query
_LEG_SIGNALS = {
    "luật", "bộ luật", "nghị định", "thông tư", "điều", "khoản",
    "qh", "qh14", "qh13", "vbqppl", "hiệu lực", "ban hành",
}

# Signals that strongly suggest a case-law-only query
_CASE_SIGNALS = {
    "án lệ", "bản án", "phán quyết", "tòa án", "tandtc", "phúc thẩm",
    "giám đốc thẩm", "sơ thẩm", "xét xử", "nguyên đơn", "bị đơn",
}


def _detect_intent(query: str) -> str:
    lower = query.lower()
    has_leg = any(sig in lower for sig in _LEG_SIGNALS)
    has_case = any(sig in lower for sig in _CASE_SIGNALS)
    if has_leg and not has_case:
        return "legislation"
    if has_case and not has_leg:
        return "case_law"
    return "mixed"


def _extract_filters(query: str, intent: str) -> dict:
    """Derive cheap metadata filters from query text."""
    filters: dict = {}
    lower = query.lower()

    if intent in ("legislation", "mixed"):
        if "còn hiệu lực" in lower or "đang áp dụng" in lower:
            filters["tinh_trang"] = "con_hieu_luc"

    if intent in ("case_law", "mixed"):
        if "án lệ" in lower:
            # Prefer principle chunks when explicitly asking about án lệ
            filters["chunk_type"] = "an_le_principle"

    return filters


def search_agent(state: AgentState) -> AgentState:
    """Dispatch each query to local retrieval and accumulate evidence."""
    queries: list[str] = state.get("queries") or []
    if not queries:
        queries = [state["question"]]

    step("Search", f"Processing {len(queries)} quer{'y' if len(queries) == 1 else 'ies'}...")

    evidence: list[dict] = list(state.get("evidence") or [])
    seen_ids: set[str] = {c.get("chunk_id", "") for c in evidence}

    for query in queries:
        intent = _detect_intent(query)
        filters = _extract_filters(query, intent)

        chunks = local_retrieval(query, filters=filters, top_k=5, intent=intent)
        new_chunks = [c for c in chunks if c.get("chunk_id", "") not in seen_ids]
        for chunk in new_chunks:
            evidence.append(chunk)
            seen_ids.add(chunk.get("chunk_id", ""))

        detail(f'"{query[:60]}" [intent={intent}] → {len(new_chunks)} new chunks')

    detail(f"Total evidence pool: {len(evidence)} chunks")
    return {**state, "evidence": evidence}
