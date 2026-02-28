# SCR Cleanroom Architecture

**Status:** Locked  
**Purpose:** Prevent scope creep and maintain architectural discipline

---

## What This Is

A minimal, finished implementation of staged cognition with deterministic grounding and claim validation.

**Core thesis:**
- Stage 0: Deterministic pattern context (no LLM, no cost)
- Stage 1: Cheap model refines query
- Stage 2: Expensive model answers refined query
- Sentinel: Deterministic file scanner + chunker
- Veritas: Deterministic anchor-based claim scorer

---

## Architectural Boundaries

### **ALLOWED**

**Dependencies:**
- Python standard library
- `openai` (for LLM calls in scr_agent.py only)
- `python-dotenv` (for env config)
- Local files: `ledger.py`, `patterns.json`

**Patterns:**
- Static routing (no discovery)
- Synchronous execution (no async)
- Single-process (no distributed)
- Deterministic agents (Sentinel, Veritas)
- Probabilistic agents (SCR stage1/stage2)
- Append-only ledger (SQLite)

**Scope:**
- 4 orchestration variants (direct, scr, scr+sentinel, full)
- Regex-based anchor extraction
- Pattern-based claim classification
- File scanning with sorted traversal
- Text chunking with overlap

---

### **FORBIDDEN**

**No dynamic behavior:**
- ❌ Agent discovery
- ❌ Dynamic imports
- ❌ Runtime registration
- ❌ Plugin systems
- ❌ Auto-detection

**No async:**
- ❌ `asyncio`
- ❌ Background jobs
- ❌ Queues
- ❌ Workers
- ❌ Threads

**No semantic layers:**
- ❌ Embeddings
- ❌ Vector databases
- ❌ Semantic similarity
- ❌ LLM-based validation
- ❌ Fine-tuning

**No infrastructure:**
- ❌ 8825 core integration
- ❌ MCP servers
- ❌ Registry services
- ❌ Telemetry beyond ledger
- ❌ Monitoring systems

**No production features:**
- ❌ Authentication
- ❌ Rate limiting
- ❌ Horizontal scaling
- ❌ Load balancing
- ❌ Circuit breakers

---

## File Responsibilities

### `bus.py` (Static Router)
- `TaskEnvelope` dataclass
- `AGENT_REGISTRY` static dict
- `send(task, ledger)` synchronous routing
- **Max 120 lines**
- **No loops, no discovery, no async**

### `sentinel_agent.py` (Deterministic Scanner)
- File discovery with sorted traversal
- Text chunking with deterministic IDs
- **No LLM, no randomness, no time-based behavior**
- Same input → same output always

### `veritas_agent.py` (Deterministic Validator)
- Regex-based anchor extraction
- Pattern-based claim classification
- Conservative support rules (≥2 anchors)
- **No LLM, no embeddings, no external state**

### `scr_agent.py` (LLM Stages)
- Wraps stage0, stage1, stage2 from scr.py
- Only component that calls LLMs
- Injects sentinel context into stage1 only
- Stage2 receives ONLY refined_prompt

### `orchestrator.py` (Pipeline Coordinator)
- 4 variants: direct, scr, scr+sentinel, full
- All agent calls via `bus.send()`
- No direct function calls to agents
- Logs ORCHESTRATOR_START/COMPLETE

### `scr.py` (Stage Logic)
- Exports: stage0, stage1, stage2, load_patterns, sha256
- **No CLI** (removed - use run_orchestrator.py)
- Pure stage logic only

### `ledger.py` (Append-Only Log)
- SQLite tables: runs, events
- Insert-only (no updates, no deletes)
- Replay support via run_id

### `run_orchestrator.py` (CLI)
- Only entrypoint for users
- Supports: --variant, --folder, --replay
- Clean output formatting

### `benchmark.py` (4-Variant Comparison)
- Runs all 4 variants per query
- Comparison table with metrics
- No production claims

---

## Invariants

1. **Determinism where possible:**
   - Sentinel: sorted file traversal, deterministic chunk IDs
   - Veritas: pure regex, no randomness
   - Stage0: keyword matching only

2. **Stage isolation:**
   - Stage2 never sees raw query
   - Stage2 never sees sentinel context
   - Only refined_prompt passes to stage2

3. **Bus discipline:**
   - Every agent call uses `bus.send()`
   - No direct function calls
   - No bypass logic

4. **Ledger integrity:**
   - All events logged with correlation_id
   - No schema changes
   - Append-only

5. **Scope containment:**
   - All files in `staged-cognition-router/`
   - No 8825 core dependencies
   - No MCP references

---

## What Success Looks Like

**Good:**
- ✅ Deterministic Sentinel scanning
- ✅ Anchor-based Veritas scoring
- ✅ 4-variant orchestration
- ✅ Full ledger replay
- ✅ Clean separation of concerns

**Bad:**
- ❌ "Let's add embeddings for better matching"
- ❌ "Let's make the bus async"
- ❌ "Let's add agent discovery"
- ❌ "Let's integrate with 8825 core"
- ❌ "Let's add production monitoring"

---

## Scope Creep Red Flags

If someone proposes:
- "Dynamic agent loading"
- "Semantic similarity"
- "Background workers"
- "Distributed execution"
- "Production hardening"

**Response:** This is a research artifact. Those features violate cleanroom boundaries.

---

## Maintenance Rules

1. **No new dependencies** without explicit justification
2. **No async** under any circumstances
3. **No embeddings** or vector operations
4. **No 8825 integration** beyond what exists
5. **Keep bus.py under 120 lines**
6. **Maintain determinism** in Sentinel and Veritas
7. **Preserve stage isolation** in orchestrator
8. **No CLI in scr.py** (use run_orchestrator.py)

---

## Research Value

This artifact demonstrates:
- Staged cognition reduces entropy before expensive LLM calls
- Deterministic grounding provides evidence without semantic understanding
- Anchor-based validation is conservative but fast
- Multi-agent orchestration can be simple and traceable

It does NOT demonstrate:
- Production readiness
- Semantic correctness
- Hallucination elimination
- Enterprise scalability

---

**Last Updated:** 2026-02-26  
**Locked By:** Cleanroom discipline enforcement
