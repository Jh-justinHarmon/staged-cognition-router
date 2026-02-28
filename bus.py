# STATIC ROUTER — DO NOT ADD DISCOVERY OR ASYNC
"""
bus.py — Static A2A message bus for SCR multi-agent pipeline.

Single-process, synchronous, deterministic routing.
No async, no discovery, no retries, no loops.
"""

import time
from typing import Callable, Dict

from contracts import TaskEnvelope


# Static agent registry: agent_id -> handler function
_HANDLERS: Dict[str, Callable[[TaskEnvelope], dict]] = {}


def register(agent_id: str, handler: Callable[[TaskEnvelope], dict]):
    """Register an agent handler."""
    _HANDLERS[agent_id] = handler


def send(task: TaskEnvelope, ledger) -> dict:
    """
    Send a task to an agent via static routing.
    
    Logs A2A_TASK_CREATED and A2A_TASK_COMPLETED to ledger.
    Calls handler synchronously.
    
    Args:
        task: TaskEnvelope with agent_id, action, payload
        ledger: Ledger module for event logging
    
    Returns:
        Handler result dict
    """
    # Log task creation
    ledger.log_event(
        run_id=task.correlation_id,
        stage=0,  # A2A events use stage 0
        stage_name="A2A_TASK_CREATED",
        payload={
            "correlation_id": task.correlation_id,
            "agent_id": task.agent_id,
            "action": task.action,
        },
    )
    
    # Get handler from registry
    handler = _HANDLERS.get(task.agent_id)
    if not handler:
        raise ValueError(f"Unknown agent_id: {task.agent_id}")
    
    # Call handler synchronously
    start_ns = time.time_ns()
    result = handler(task)
    latency_ms = (time.time_ns() - start_ns) // 1_000_000
    
    # Log task completion
    ledger.log_event(
        run_id=task.correlation_id,
        stage=0,
        stage_name="A2A_TASK_COMPLETED",
        payload={
            "correlation_id": task.correlation_id,
            "agent_id": task.agent_id,
            "action": task.action,
            "latency_ms": latency_ms,
        },
    )
    
    return result
