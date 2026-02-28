# CLEANROOM MODULE — MUST NOT BE MOVED INTO 8825 CORE
# This file belongs exclusively to staged-cognition-router/
# Do not import into production systems.
"""
orchestrator.py — Multi-agent pipeline orchestration for SCR.

4 variants: direct, scr, scr+sentinel, full
All variants use bus.send() for agent communication.

STRICT BOUNDARIES:
- Every agent call uses bus.send()
- No direct function calls to agents
- Stage2 receives ONLY refined_prompt
- sentinel_context never passed to stage2
"""

import time
import uuid

from contracts import TaskEnvelope
from bus import send
import ledger as ledger_module

# Import agents to trigger registration
import sentinel_agent
import scr_agent
import veritas_agent


def run_direct(query: str, run_id: str) -> dict:
    """Direct baseline: raw query to expensive model (no staging)."""
    ledger_module.log_event(
        run_id=run_id,
        stage=99,
        stage_name="ORCHESTRATOR_START",
        payload={"variant": "direct", "query": query},
    )
    
    task = TaskEnvelope(
        agent_id="scr",
        action="execute",
        payload={"refined_query": query},
        run_id=run_id,
        correlation_id=run_id,
    )
    result = send(task, ledger_module)
    
    ledger_module.log_event(
        run_id=run_id,
        stage=99,
        stage_name="ORCHESTRATOR_COMPLETE",
        payload={"variant": "direct"},
    )
    
    return {
        "run_id": run_id,
        "variant": "direct",
        "query": query,
        "final_answer": result.get("result", ""),
        "stage1_cost": 0.0,
        "stage2_cost": result.get("metadata", {}).get("cost_usd", 0.0),
        "stage1_latency_ms": 0,
        "stage2_latency_ms": result.get("metadata", {}).get("latency_ms", 0),
        "total_cost": result.get("metadata", {}).get("cost_usd", 0.0),
        "total_latency": result.get("metadata", {}).get("latency_ms", 0),
    }


def run_scr(query: str, run_id: str) -> dict:
    """SCR: stage0 → stage1 → stage2 (no sentinel)."""
    ledger_module.log_event(
        run_id=run_id,
        stage=99,
        stage_name="ORCHESTRATOR_START",
        payload={"variant": "scr", "query": query},
    )
    
    # Stage 1: Refine
    refine_task = TaskEnvelope(
        agent_id="scr",
        action="refine",
        payload={"query": query},
        run_id=run_id,
        correlation_id=run_id,
    )
    refine_result = send(refine_task, ledger_module)
    
    # Stage 2: Execute
    execute_task = TaskEnvelope(
        agent_id="scr",
        action="execute",
        payload={"refined_query": refine_result.get("result", query)},
        run_id=run_id,
        correlation_id=run_id,
    )
    execute_result = send(execute_task, ledger_module)
    
    ledger_module.log_event(
        run_id=run_id,
        stage=99,
        stage_name="ORCHESTRATOR_COMPLETE",
        payload={"variant": "scr"},
    )
    
    s1_meta = refine_result.get("metadata", {})
    s2_meta = execute_result.get("metadata", {})
    
    return {
        "run_id": run_id,
        "variant": "scr",
        "query": query,
        "final_answer": execute_result.get("result", ""),
        "stage1_cost": s1_meta.get("cost_usd", 0.0),
        "stage2_cost": s2_meta.get("cost_usd", 0.0),
        "stage1_latency_ms": s1_meta.get("latency_ms", 0),
        "stage2_latency_ms": s2_meta.get("latency_ms", 0),
        "total_cost": s1_meta.get("cost_usd", 0.0) + s2_meta.get("cost_usd", 0.0),
        "total_latency": s1_meta.get("latency_ms", 0) + s2_meta.get("latency_ms", 0),
    }


def run_scr_sentinel(query: str, run_id: str, folder_path: str) -> dict:
    """SCR+Sentinel: sentinel.scan → stage1 (with context) → stage2."""
    ledger_module.log_event(
        run_id=run_id,
        stage=99,
        stage_name="ORCHESTRATOR_START",
        payload={"variant": "scr+sentinel", "query": query, "folder_path": folder_path},
    )
    
    # Sentinel scan
    scan_task = TaskEnvelope(
        agent_id="sentinel",
        action="scan",
        payload={"folder_path": folder_path},
        run_id=run_id,
        correlation_id=run_id,
    )
    scan_result = send(scan_task, ledger_module)
    
    # Build sentinel context from chunks
    chunks = scan_result.get("chunks", [])
    sentinel_context = "\n\n".join([c["text"][:300] for c in chunks[:5]])
    
    # Stage 1: Refine with sentinel context
    refine_task = TaskEnvelope(
        agent_id="scr",
        action="refine",
        payload={"query": query, "sentinel_context": sentinel_context},
        run_id=run_id,
        correlation_id=run_id,
    )
    refine_result = send(refine_task, ledger_module)
    
    # Stage 2: Execute
    execute_task = TaskEnvelope(
        agent_id="scr",
        action="execute",
        payload={"refined_query": refine_result.get("result", query)},
        run_id=run_id,
        correlation_id=run_id,
    )
    execute_result = send(execute_task, ledger_module)
    
    ledger_module.log_event(
        run_id=run_id,
        stage=99,
        stage_name="ORCHESTRATOR_COMPLETE",
        payload={"variant": "scr+sentinel"},
    )
    
    s1_meta = refine_result.get("metadata", {})
    s2_meta = execute_result.get("metadata", {})
    
    return {
        "run_id": run_id,
        "variant": "scr+sentinel",
        "query": query,
        "final_answer": execute_result.get("result", ""),
        "chunk_count": scan_result.get("chunk_count", 0),
        "stage1_cost": s1_meta.get("cost_usd", 0.0),
        "stage2_cost": s2_meta.get("cost_usd", 0.0),
        "stage1_latency_ms": s1_meta.get("latency_ms", 0),
        "stage2_latency_ms": s2_meta.get("latency_ms", 0),
        "total_cost": s1_meta.get("cost_usd", 0.0) + s2_meta.get("cost_usd", 0.0),
        "total_latency": s1_meta.get("latency_ms", 0) + s2_meta.get("latency_ms", 0),
    }


def run_full(query: str, run_id: str, folder_path: str) -> dict:
    """Full pipeline: sentinel → scr → veritas."""
    ledger_module.log_event(
        run_id=run_id,
        stage=99,
        stage_name="ORCHESTRATOR_START",
        payload={"variant": "full", "query": query, "folder_path": folder_path},
    )
    
    # Sentinel scan
    scan_task = TaskEnvelope(
        agent_id="sentinel",
        action="scan",
        payload={"folder_path": folder_path},
        run_id=run_id,
        correlation_id=run_id,
    )
    scan_result = send(scan_task, ledger_module)
    
    # Build sentinel context
    chunks = scan_result.get("chunks", [])
    sentinel_context = "\n\n".join([c["text"][:300] for c in chunks[:5]])
    
    # Stage 1: Refine with sentinel context
    refine_task = TaskEnvelope(
        agent_id="scr",
        action="refine",
        payload={"query": query, "sentinel_context": sentinel_context},
        run_id=run_id,
        correlation_id=run_id,
    )
    refine_result = send(refine_task, ledger_module)
    
    # Stage 2: Execute
    execute_task = TaskEnvelope(
        agent_id="scr",
        action="execute",
        payload={"refined_query": refine_result.get("result", query)},
        run_id=run_id,
        correlation_id=run_id,
    )
    execute_result = send(execute_task, ledger_module)
    
    # Veritas score
    score_task = TaskEnvelope(
        agent_id="veritas",
        action="score",
        payload={"answer": execute_result.get("result", ""), "chunks": chunks},
        run_id=run_id,
        correlation_id=run_id,
    )
    score_result = send(score_task, ledger_module)
    
    ledger_module.log_event(
        run_id=run_id,
        stage=99,
        stage_name="ORCHESTRATOR_COMPLETE",
        payload={"variant": "full"},
    )
    
    s1_meta = refine_result.get("metadata", {})
    s2_meta = execute_result.get("metadata", {})
    
    return {
        "run_id": run_id,
        "variant": "full",
        "query": query,
        "final_answer": execute_result.get("result", ""),
        "chunk_count": scan_result.get("chunk_count", 0),
        "unsupported_rate": score_result.get("unsupported_rate", 0.0),
        "overconfidence_flag": score_result.get("overconfidence_flag", False),
        "stage1_cost": s1_meta.get("cost_usd", 0.0),
        "stage2_cost": s2_meta.get("cost_usd", 0.0),
        "stage1_latency_ms": s1_meta.get("latency_ms", 0),
        "stage2_latency_ms": s2_meta.get("latency_ms", 0),
        "total_cost": s1_meta.get("cost_usd", 0.0) + s2_meta.get("cost_usd", 0.0),
        "total_latency": s1_meta.get("latency_ms", 0) + s2_meta.get("latency_ms", 0),
        "veritas": score_result,
    }


def run_pipeline(query: str, variant: str = "full", folder_path: str = ".") -> dict:
    """
    Run multi-agent pipeline with specified variant.
    
    Variants:
        - direct: raw query → expensive model
        - scr: stage0 → stage1 → stage2
        - scr+sentinel: sentinel.scan → stage1 (with context) → stage2
        - full: sentinel → scr → veritas
    """
    run_id = str(uuid.uuid4())[:8]
    ledger_module.new_run(run_id, query)
    
    if variant == "direct":
        return run_direct(query, run_id)
    elif variant == "scr":
        return run_scr(query, run_id)
    elif variant == "scr+sentinel":
        return run_scr_sentinel(query, run_id, folder_path)
    elif variant == "full":
        return run_full(query, run_id, folder_path)
    else:
        raise ValueError(f"Unknown variant: {variant}")
