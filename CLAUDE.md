# CLAUDE.md — L-MARS Vietnamese Legal AI

## Project Summary

**L-MARS** (Legal Multi-Agent Workflow with Orchestrated Reasoning and Agentic Search) is a multi-agent legal question-answering system based on the 2024 paper (arXiv:2509.00761). This repository adapts the system to **Vietnamese legal domain** using hybrid curated statutes + synthetic Q&A data.

**Current focus:** Data phase for Vietnamese legal knowledge base.

---

## What We've Done (Session: 2026-06-13)

### 1. **Reviewed Existing Plan**
   - Examined main `docs/implementation_plan.md` (original L-MARS architecture)
   - Identified data phase as blocker for Vietnamese adaptation

### 2. **Planned Vietnamese Data Approach**
   - Decided on **hybrid strategy**: manually curated statutes + synthetically generated Q&As
   - Rationale: Balance between representativeness (curated) and scalability (synthetic)
   - Scope: 10–20 Vietnamese statutes (civil, commercial, labor, tax, investment law + international treaties)

### 3. **Created Implementation Plan**
   - Wrote comprehensive **`docs/vietnamese_data_phase_plan.md`**
   - Covers 5 phases: curate → generate → validate → retrieval → eval
   - Includes workflows, timelines (3–5 days), deliverables, risk mitigations
   - Expected baseline: 20–50 Q&A pairs for Vietnamese legal evaluation

### 4. **Scope Decisions**
   - **Use case:** Research/PoC on Vietnamese legal domain (not production yet)
   - **Legal scope:** Vietnamese national law (statutes, codes, regulations) + international law affecting Vietnam
   - **Dataset approach:** Hybrid (curated+synthetic) vs. pure translation or pure government database

---

## Current State

### Files & Structure
```
docs/
  ├── implementation_plan.md           [EXISTING] L-MARS architecture for English
  ├── vietnamese_data_phase_plan.md    [NEW] Detailed data phase plan for Vietnamese
  ├── l-mars paper.md                  [EXISTING] Paper summary
  └── knowledge_base_plan.md           [EXISTING]

data/
  ├── inputs/
  │   └── vietnamese_statutes/         [TODO] 10–20 statute .md files
  └── benchmarks/
      └── vietnamese_legal_qa.json     [TODO] 20–50 Q&A pairs

scripts/
  ├── generate_vietnamese_qa.py        [TODO] Synthetic Q&A generator
  └── eval_vietnamese.py               [TODO] Vietnamese eval pipeline

results/
  └── vietnamese_baseline.json         [TODO] Eval results

tools/
  ├── web_search.py                    [TODO] Add Vietnamese Serper config
  └── local_retrieval.py               [EXISTING] BM25 (works for Vietnamese)
```

### Key Decisions Made
1. **Data source:** Hybrid (not pure government DB, not pure translation)
2. **Q&A generation:** Use GPT-4o-mini or Claude API with structured output
3. **Validation:** Manual spot-checks + real-world grounding against Vietnamese legal forums
4. **Retrieval:** Serper (gl=vn, hl=vi) + BM25 local index
5. **Eval metric:** Accuracy (answer correctness) + citation precision

---

## Next Steps (Priority Order)

### Phase 1: Curate Vietnamese Statutes (1 day)
**Owner:** You  
**Deliverable:** 10–20 `.md` files in `data/inputs/vietnamese_statutes/`

**Key tasks:**
1. Access VietnamLaw.gov.vn or MLIS (Ministry of Justice database)
2. Download/scrape core statutes:
   - Civil Code 2015
   - Commercial Code 2005
   - Labor Law 2019
   - VAT Law 2008
   - Investment Law 2014
   - 3–5 international treaties in Vietnamese
3. Save as Markdown with consistent header format (title, year, articles)
4. Create `INDEX.md` listing all documents and domains

**Decision point:** If access to official sources blocked, use community databases (LuatVietOnline.com) or ask Claude to help draft corpus strategy.

### Phase 2: Generate Synthetic Q&As (2 days)
**Owner:** Claude (with your review)  
**Deliverable:** `data/benchmarks/vietnamese_legal_qa.json` (20–50 questions)

**Approach:**
- Build `scripts/generate_vietnamese_qa.py` to batch-process statutes
- Use Claude/GPT-4 structured output to generate 4 Q&A per statute
- Output JSON with: question, answer, citation, statute_source, domain, difficulty

**Your role:**
- Review first 5 questions (spot-check against original statute text)
- Flag any misalignments or hallucinations
- Iterate prompt if needed

### Phase 3: Validate & Ground (1–2 days)
**Owner:** You (with Claude assist)  
**Deliverable:** Validated JSON + validation report

**Tasks:**
1. Manual spot-check: 3–5 random questions
2. Real-world grounding: compare against Vietnamese legal forums
3. Update JSON with confidence scores and validation notes

### Phase 4: Setup Vietnamese Retrieval (1–2 days)
**Owner:** Claude (mostly configuration)  
**Deliverable:** Working BM25 + Serper for Vietnamese

**Tasks:**
1. Build BM25 index from `data/inputs/vietnamese_statutes/`
2. Add Serper config: `gl=vn`, `hl=vi`
3. Test on sample Vietnamese queries
4. Document any issues or gaps in `tools/web_search.py`

### Phase 5: Evaluate (1–2 days)
**Owner:** Claude  
**Deliverable:** `results/vietnamese_baseline.json` + report

**Expected baseline:** 70–85% accuracy (smaller dataset, domain specifics)

---

## Implementation Notes

### Code Patterns to Follow
- **State management:** Use TypedDict from existing `schema/state.py` (no Pydantic bloat for PoC)
- **Agent prompts:** Store in `prompts/agent_prompts.py` (centralized, easy to version)
- **Configuration:** Environment variables in `.env` (never commit secrets)
- **Reproducibility:** `TEMPERATURE=0`, logged iteration history, deterministic routing

### Tools to Use
- **LLM:** OpenAI `gpt-4o-mini` (faster, cheaper than GPT-4) OR Claude 3.5 Sonnet (if using Claude API)
- **Retrieval:** Serper API (web search) + rank-bm25 (local BM25)
- **Data format:** JSON (Q&A), Markdown (statutes), JSONL (eval logs)

### Vietnamese-Specific Considerations
- **Language:** Queries and documents in Vietnamese; no special preprocessing needed for BM25
- **Legal sources:** Serper should index Vietnamese legal websites (luatvietOnline.com, vietnamlaw.gov.vn)
- **Statute coverage:** May have gaps (not all Vietnam laws indexed by Serper); mitigate with fallback manual sources
- **Validation:** Cross-check against real Vietnamese legal forums (VietLaw.info, LuatVietOnline)

---

## Key References

| Document | Purpose | Location |
|----------|---------|----------|
| L-MARS Paper | System architecture, prompts, benchmarks | `docs/l-mars paper.md` |
| Implementation Plan | English L-MARS full system plan | `docs/implementation_plan.md` |
| Vietnamese Data Plan | This session's deliverable | `docs/vietnamese_data_phase_plan.md` |
| Official L-MARS Repo | Code reference, original benchmarks | https://github.com/boqiny/L-MARS |
| LegalSearchQA Dataset | English benchmark (reference) | https://huggingface.co/datasets/boqiny/LegalSearchQA |

---

## Blockers & Questions

### None currently identified
- Vietnamese statute sources identified (government + community databases)
- Data strategy finalized (hybrid curated+synthetic)
- Eval approach clear (simple mode, 20–50 questions, baseline metrics)

**If blockers arise during Phase 1 (curate statutes):**
- Limited access to official legal databases → escalate to community sources or request assistance
- Synthetic Q&A hallucination → refine prompts or add more validation

---

## Session Log

**2026-06-13:**
- ✅ Reviewed existing L-MARS implementation plan
- ✅ Assessed blockers (data phase for Vietnamese adaptation)
- ✅ Planned Vietnamese data approach (hybrid curated+synthetic)
- ✅ Created detailed phase plan: `docs/vietnamese_data_phase_plan.md`
- ✅ Updated CLAUDE.md with context and next steps
- **Next:** Phase 1 — Curate Vietnamese statutes

---

## Contact & Help

- For project questions, refer to `docs/vietnamese_data_phase_plan.md` (detailed workflows)
- For Claude Code help: `/help`
- For feedback: https://github.com/anthropics/claude-code/issues
