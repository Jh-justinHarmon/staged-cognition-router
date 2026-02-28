"""
scr_agent.py — SCR agent handler for A2A bus.

Wraps existing stage0, stage1, stage2 logic into A2A TaskEnvelope handler.
No logic changes - pure mechanical refactor.
"""

import os
import json
import time
import hashlib
from pathlib import Path
from typing import Optional

from openai import OpenAI
from dotenv import load_dotenv

from contracts import TaskEnvelope
import bus

load_dotenv()

# ─────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────

CHEAP_MODEL = os.getenv("SCR_CHEAP_MODEL", "gpt-4o-mini")
EXPENSIVE_MODEL = os.getenv("SCR_EXPENSIVE_MODEL", "gpt-4o")

# Cost per 1K tokens (input / output)
COSTS = {
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    "gpt-4o":      {"input": 0.0025,  "output": 0.01},
}

PATTERNS_PATH = Path(__file__).parent / "patterns.json"

_client = None

def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _client


# ─────────────────────────────────────────────────────────
# UTILITIES
# ─────────────────────────────────────────────────────────

def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def calc_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    rates = COSTS.get(model, {"input": 0.0, "output": 0.0})
    return (tokens_in / 1000 * rates["input"]) + (tokens_out / 1000 * rates["output"])


def load_patterns() -> dict:
    with open(PATTERNS_PATH) as f:
        return json.load(f)


# ─────────────────────────────────────────────────────────
# STAGE 0 — PATTERN CONTEXT (DETERMINISTIC)
# ─────────────────────────────────────────────────────────

def stage0_pattern_context(query: str, patterns: dict) -> dict:
    """
    Pure deterministic context extraction.
    No LLM. No embeddings. Keyword match only.
    Same input always produces same output.
    """
    query_lower = query.lower()
    matched_domains = []
    matched_types = []
    constraints = []
    context_snippets = []

    # Domain matching
    for domain, data in patterns["domains"].items():
        if any(kw in query_lower for kw in data["keywords"]):
            matched_domains.append(domain)
            constraints.extend(data["constraints"])
            context_snippets.append(f"Domain: {domain}")

    # Query type matching
    for qtype, data in patterns["query_types"].items():
        if any(kw in query_lower for kw in data["keywords"]):
            matched_types.append(qtype)
            constraints.extend(data["constraints"])
            context_snippets.append(f"Query type: {qtype}")

    # Deduplicate constraints
    constraints = list(dict.fromkeys(constraints))

    return {
        "matched_domains": matched_domains,
        "matched_query_types": matched_types,
        "constraints": constraints,
        "context_summary": "; ".join(context_snippets) if context_snippets else "No domain signals detected",
        "query_token_count": len(query.split()),
    }


# ─────────────────────────────────────────────────────────
# STAGE 1 — CHEAP MODEL (INTENT + PROMPT SYNTHESIS)
# ─────────────────────────────────────────────────────────

STAGE1_SYSTEM = """You are a query refinement engine. You do not answer questions.
Your only job is to analyze a user query and produce a structured refinement package.
Do not add new facts. Do not speculate. Only reorganize and constrain the information given.

You will output JSON only. No preamble. No explanation. No markdown.

{
  "intent": "<one sentence, verb-first>",
  "scope": "<what is in bounds and what is explicitly out of bounds>",
  "constraints": ["<constraint 1>", "<constraint 2>"],
  "refined_prompt": "<rewritten query, maximally specific, ready for expert model>",
  "risk_areas": ["<ambiguity or assumption that could cause wrong answer>"],
  "compression_notes": "<what was removed or narrowed from the original query>"
}"""

STAGE1_USER = """Query: {query}

Context:
{context_summary}
Detected domains: {matched_domains}
Detected query type: {matched_query_types}
Active constraints: {constraints}"""


def stage1_refine(query: str, context: dict) -> dict:
    """
    Cheap model synthesizes intent and produces refined prompt.
    Does NOT answer the question.
    Returns parsed JSON output + usage metadata.
    """
    user_msg = STAGE1_USER.format(
        query=query,
        context_summary=context["context_summary"],
        matched_domains=context["matched_domains"],
        matched_query_types=context["matched_query_types"],
        constraints=context["constraints"],
    )

    t0 = time.time()
    response = get_client().chat.completions.create(
        model=CHEAP_MODEL,
        messages=[
            {"role": "system", "content": STAGE1_SYSTEM},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.0,
        response_format={"type": "json_object"},
    )
    latency_ms = int((time.time() - t0) * 1000)

    usage = response.usage
    tokens_in = usage.prompt_tokens
    tokens_out = usage.completion_tokens
    cost = calc_cost(CHEAP_MODEL, tokens_in, tokens_out)

    content = response.choices[0].message.content
    parsed = json.loads(content)

    return {
        "output": parsed,
        "raw": content,
        "model": CHEAP_MODEL,
        "tokens_input": tokens_in,
        "tokens_output": tokens_out,
        "cost_usd": cost,
        "latency_ms": latency_ms,
    }


# ─────────────────────────────────────────────────────────
# STAGE 2 — EXPENSIVE MODEL (FINAL ANSWER)
# ─────────────────────────────────────────────────────────

STAGE2_SYSTEM = """You are a precise expert assistant. Answer the question given.
Be specific. Do not hedge unless uncertainty is genuinely warranted.
Do not restate the question."""


def stage2_execute(refined_prompt: str) -> dict:
    """
    Expensive model receives ONLY the refined prompt.
    Never sees raw query or pattern context.
    """
    t0 = time.time()
    response = get_client().chat.completions.create(
        model=EXPENSIVE_MODEL,
        messages=[
            {"role": "system", "content": STAGE2_SYSTEM},
            {"role": "user", "content": refined_prompt},
        ],
        temperature=0.3,
    )
    latency_ms = int((time.time() - t0) * 1000)

    usage = response.usage
    tokens_in = usage.prompt_tokens
    tokens_out = usage.completion_tokens
    cost = calc_cost(EXPENSIVE_MODEL, tokens_in, tokens_out)

    return {
        "output": response.choices[0].message.content,
        "model": EXPENSIVE_MODEL,
        "tokens_input": tokens_in,
        "tokens_output": tokens_out,
        "cost_usd": cost,
        "latency_ms": latency_ms,
    }


# ─────────────────────────────────────────────────────────
# A2A HANDLER
# ─────────────────────────────────────────────────────────

def handle(task: TaskEnvelope) -> dict:
    """
    A2A handler for SCR agent.
    
    Actions:
        - "stage0": Run deterministic pattern context
        - "refine": Run stage1 (cheap model refinement)
        - "execute": Run stage2 (expensive model execution)
    
    Returns:
        Structured dict with result + metadata
    """
    action = task.action
    payload = task.payload
    
    if action == "stage0":
        # Deterministic pattern context
        query = payload.get("query", "")
        patterns = load_patterns()
        result = stage0_pattern_context(query, patterns)
        
        return {
            "result": result,
            "metadata": {
                "tokens_input": 0,
                "tokens_output": 0,
                "cost_usd": 0.0,
                "latency_ms": 0,
            }
        }
    
    elif action == "refine":
        # Stage 1: Cheap model refinement
        query = payload.get("query", "")
        chunks = payload.get("chunks", [])
        sentinel_context = payload.get("sentinel_context", "")
        
        # Run stage0 pattern context
        patterns = load_patterns()
        context = stage0_pattern_context(query, patterns)
        
        # Inject sentinel grounding if present
        if sentinel_context:
            grounding = f"Grounding context:\n{sentinel_context[:1500]}"
            context["context_summary"] = f"{context['context_summary']}\n\n{grounding}"
        
        s1_result = stage1_refine(query, context)
        
        return {
            "result": s1_result["output"].get("refined_prompt", query),
            "metadata": {
                "tokens_input": s1_result["tokens_input"],
                "tokens_output": s1_result["tokens_output"],
                "cost_usd": s1_result["cost_usd"],
                "latency_ms": s1_result["latency_ms"],
                "model": s1_result["model"],
                "intent": s1_result["output"].get("intent", ""),
                "scope": s1_result["output"].get("scope", ""),
            }
        }
    
    elif action == "execute":
        # Stage 2: Expensive model execution
        refined_query = payload.get("refined_query", payload.get("query", ""))
        chunks = payload.get("chunks", [])
        
        # TODO: Integrate chunks into prompt when Sentinel is wired
        s2_result = stage2_execute(refined_query)
        
        return {
            "result": s2_result["output"],
            "metadata": {
                "tokens_input": s2_result["tokens_input"],
                "tokens_output": s2_result["tokens_output"],
                "cost_usd": s2_result["cost_usd"],
                "latency_ms": s2_result["latency_ms"],
                "model": s2_result["model"],
            }
        }
    
    else:
        raise ValueError(f"Unknown action: {action}")


# Register with bus
AGENT_ID = "scr"
bus.register(AGENT_ID, handle)
