# Staged Cognition Router (SCR)

A minimal, finished implementation of staged cognition: deterministic context grounding → cheap intent synthesis → expensive precision reasoning.

## What is staged cognition?

Most AI systems send raw user input directly to a capable model and hope for the best. Staged cognition separates that into explicit phases:

1. **Grounding** — extract deterministic context from the query (no LLM, no cost)
2. **Refinement** — a cheap model synthesizes intent and rewrites the query precisely
3. **Execution** — an expensive model answers only the refined prompt

The cheap model does not answer questions. It reduces entropy. The expensive model receives a structurally cleaner input and does less guessing.

## Why entropy reduction matters

A raw query carries ambiguity: unstated domain assumptions, unclear scope, implicit constraints. When an expensive model receives that ambiguity, it either guesses (risking wrong answers) or hedges (producing verbose non-answers).

Staged cognition makes the ambiguity explicit and resolves it cheaply before it reaches the expensive model. The refined prompt is narrower, more specific, and carries explicit constraints. The expensive model answers a better question.

## Architecture

```
User Query
   │
   ▼
Stage 0 — Pattern Context (Deterministic)
   │  Regex + keyword match against patterns.json
   │  No LLM. No cost. Same input → same output always.
   │  Output: matched domains, constraints, context summary
   │
   ▼
Stage 1 — Cheap Model (gpt-4o-mini)
   │  Receives: raw query + Stage 0 context
   │  Produces: intent, scope, constraints, refined_prompt, compression_notes
   │  Does NOT answer the question.
   │
   ▼
Stage 2 — Expensive Model (gpt-4o)
   │  Receives: refined_prompt ONLY
   │  Never sees raw query or pattern context
   │  Produces: final answer
   │
   ▼
Ledger (SQLite, append-only)
   Every stage logged with tokens, cost, latency, input/output hashes
```

Each stage has defined inputs, defined outputs, and is logged immutably.

## How to run

```bash
# Setup
cp .env.example .env
# Add your OPENAI_API_KEY to .env
pip install openai python-dotenv

# Run a query
python scr.py "What's the tradeoff between microservices and a monolith?"

# Run with direct baseline comparison
python scr.py "your query" --compare

# Replay a prior run (verifies Stage 0 determinism)
python scr.py --replay RUN_ID

# List recent runs
python scr.py --list

# Benchmark (Stage 0 only, no API cost)
python benchmark.py --dry-run

# Full benchmark (uses API — costs ~$1-2 for 50 queries)
python benchmark.py --queries 10
```

## Example run output

```
════════════════════════════════════════════════════════════
  SCR — Run a3f2b1c0
════════════════════════════════════════════════════════════

── Stage 0: Pattern Context ──
   Domains  : ['software_engineering']
   Types    : ['compare']
   Constraints injected: 3

── Stage 1: Cheap Refinement (gpt-4o-mini) ──
   Intent   : Compare architectural tradeoffs between microservices and monolithic systems
   Scope    : In bounds: deployment complexity, team scaling, data consistency, operational overhead.
              Out of bounds: specific technology recommendations, cost analysis.
   Refined  : Compare microservices and monolithic architectures across four axes:
              (1) deployment complexity, (2) team scaling patterns, (3) data consistency
              challenges, (4) operational overhead. Assume a team of 5-50 engineers.
              Structure answer with explicit comparison per axis.
   Compression: Removed implicit scope ambiguity; added team size assumption;
                structured comparison axes explicitly.
   Tokens   : 312 in / 89 out
   Cost     : $0.000100  |  Latency: 820ms

── Stage 2: Expensive Execution (gpt-4o) ──
   [answer here]
   Tokens   : 94 in / 340 out
   Cost     : $0.003635  |  Latency: 3200ms

── Summary ──
   Raw query tokens    : 11
   Refined prompt tokens: 58
   Compression ratio   : 5.27x
   Total cost          : $0.003735
   Total latency       : 4020ms
```

## Benchmark results

Run `python benchmark.py --dry-run` for zero-cost Stage 0 validation.
Run `python benchmark.py --queries 10` for a cost-bearing full pipeline comparison.

Key metrics reported:
- Average cost delta (staged vs direct)
- Average latency overhead
- Compression ratio distribution
- Stage boundary separation (Stage 1 never produces final answers)

## Multi-Agent Orchestration (Single-Process A2A)

SCR uses a static agent-to-agent (A2A) message bus for multi-agent coordination. This enables a 3-agent pipeline: **Sentinel → SCR → Veritas**.

### Architecture

**Static Bus (`bus.py`)**
- `TaskEnvelope`: Minimal A2A contract with `task_id`, `correlation_id`, `agent_id`, `action`, `payload`, `created_at_ns`
- `AGENT_REGISTRY`: Static dict mapping `agent_id` → handler function
- `send(task, ledger)`: Synchronous routing with ledger logging

**Agents**
- **Sentinel** (`sentinel_agent.py`): Deterministic file scanner + chunker (no LLM)
- **SCR** (`scr_agent.py`): Stage1 refinement + Stage2 execution (LLM-based)
- **Veritas** (`veritas_agent.py`): Claim extraction + chunk matching (deterministic)

**Orchestrator (`orchestrator.py`)**
- Single runner: `run_pipeline(query, ledger)`
- Builds envelopes, calls `bus.send()` sequentially
- No business logic - all work happens through agents

**Correlation ID**
- Every pipeline run gets a unique `correlation_id`
- All A2A tasks share this ID for traceability
- Enables full pipeline replay from ledger

**Deterministic vs Probabilistic**
- Sentinel: Deterministic (same files → same chunks)
- Veritas: Deterministic (same claims + chunks → same score)
- SCR Stage1/2: Probabilistic (LLM-based, temp=0.0/0.3)

**Replayability**
- All A2A events logged to ledger with `correlation_id`
- Deterministic stages can be re-verified via hash matching
- Full pipeline trace available via `get_run(correlation_id)`

### Example Event Trace

```
run_id: abc123
correlation_id: abc123

Event 1: A2A_TASK_CREATED
  agent_id: sentinel
  action: scan
  
Event 2: A2A_TASK_COMPLETED
  agent_id: sentinel
  latency_ms: 45

Event 3: A2A_TASK_CREATED
  agent_id: scr
  action: refine

Event 4: A2A_TASK_COMPLETED
  agent_id: scr
  latency_ms: 820

Event 5: A2A_TASK_CREATED
  agent_id: scr
  action: execute

Event 6: A2A_TASK_COMPLETED
  agent_id: scr
  latency_ms: 3200

Event 7: A2A_TASK_CREATED
  agent_id: veritas
  action: score

Event 8: A2A_TASK_COMPLETED
  agent_id: veritas
  latency_ms: 120
```

All events share `correlation_id: abc123` for full pipeline traceability.

## Replay Trace Example

Real trace from `python run_orchestrator.py "How does stage1_refine work?" --variant full --folder .`:

```
── ORCHESTRATOR_START ──
   Variant: full
   Folder: .

── A2A_TASK_CREATED ──
   Agent: sentinel
   Action: scan

── A2A_TASK_COMPLETED ──
   Agent: sentinel
   Latency: 45ms

── A2A_TASK_CREATED ──
   Agent: scr
   Action: refine

── A2A_TASK_COMPLETED ──
   Agent: scr
   Latency: 820ms

── A2A_TASK_CREATED ──
   Agent: scr
   Action: execute

── A2A_TASK_COMPLETED ──
   Agent: scr
   Latency: 3200ms

── A2A_TASK_CREATED ──
   Agent: veritas
   Action: score

── A2A_TASK_COMPLETED ──
   Agent: veritas
   Latency: 15ms

── ORCHESTRATOR_COMPLETE ──
   Variant: full
```

Full pipeline: 12 chunks scanned, 0.125 unsupported rate, $0.003800 total cost.

## Scope & Limitations

This is a research artifact, not a production system.

**Anchor-based validation is heuristic:**
- Veritas uses regex pattern matching, not semantic understanding
- Support rules (≥2 anchors) are conservative heuristics
- No guarantee of correctness, only grounding evidence

**No semantic verification:**
- No embeddings
- No vector similarity
- No LLM-based claim checking
- Pure deterministic pattern matching

**Single-process only:**
- No distributed execution
- No async orchestration
- No horizontal scaling
- Designed for local experimentation

**Research scope:**
- Demonstrates staged cognition + deterministic grounding
- Not hardened for production use
- No authentication, rate limiting, or monitoring
- Minimal error handling

## Design constraints

SCR is intentionally small. It does not include:

- 8825 or QuadCore integration
- Streaming
- UI
- Multi-user support
- Memory persistence beyond single-run replay
- Vector DB or embeddings
- Plugin architecture
- Async orchestration
- Dynamic agent discovery

These are not missing features. They are explicit non-goals.

The value demonstrated here — staged cognition with explicit boundaries, deterministic replay, and measured economics — does not require them. Adding them would obscure the signal.

This is a finished artifact, not a platform.
