# contracts.py
# Shared A2A contracts. No logic. No imports from agents or bus.

from dataclasses import dataclass, field
from typing import Any, Dict, Optional
import uuid


@dataclass
class TaskEnvelope:
    agent_id: str
    action: str
    payload: Dict[str, Any]
    run_id: str
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    sender: str = "orchestrator"


@dataclass
class ResponseEnvelope:
    correlation_id: str
    agent_id: str
    action: str
    success: bool
    result: Dict[str, Any]
    error: Optional[str] = None
    latency_ms: int = 0
