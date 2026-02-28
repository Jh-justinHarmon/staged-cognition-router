# DETERMINISTIC VALIDATOR — NO LLM CALLS ALLOWED
"""
veritas_agent.py — Claim extraction + chunk matching for SCR.

Deterministic anchor-based claim support scoring.
No LLM. No embeddings. Pure regex + pattern matching.
"""

import re
from typing import List, Dict, Set

from contracts import TaskEnvelope
import bus


# Anchor patterns
SNAKE_CASE = re.compile(r'\b[a-z_][a-z0-9_]{2,}\b')
CAMEL_CASE = re.compile(r'\b[A-Z][a-zA-Z0-9]*[A-Z][a-zA-Z0-9]*\b')
FILE_PATH = re.compile(r'[\w/\-\.]+\.(py|md|json|yml|yaml|toml|txt)')
ENV_KEY = re.compile(r'\b[A-Z][A-Z0-9_]{2,}\b')
NUMERIC = re.compile(r'\b\d+[\d\.\%\:\-\/]*\b')

# Overconfidence markers
OVERCONFIDENCE_MARKERS = {
    "always", "never", "guaranteed", "definitely", "100%", 
    "proven", "absolutely", "certainly", "impossible"
}


def split_sentences(text: str) -> List[str]:
    """Split text into sentences. Ignore sentences < 20 chars."""
    sentences = re.split(r'(?<=[.!?])\s+', text)
    return [s.strip() for s in sentences if len(s.strip()) >= 20]


def extract_anchors(text: str) -> Dict[str, Set[str]]:
    """Extract all anchor types from text."""
    return {
        "snake_case": set(SNAKE_CASE.findall(text)),
        "camel_case": set(CAMEL_CASE.findall(text)),
        "file_path": set(FILE_PATH.findall(text)),
        "env_key": set(ENV_KEY.findall(text)),
        "numeric": set(NUMERIC.findall(text)),
    }


def classify_claim(claim: str, anchors: Dict[str, Set[str]]) -> str:
    """Classify claim type based on anchors."""
    if anchors["numeric"]:
        return "NUMERIC"
    if anchors["env_key"] or anchors["file_path"]:
        return "CONFIG"
    if any(word in claim.lower() for word in ["calls", "uses", "imports", "extends"]):
        return "RELATIONSHIP"
    if any(word in claim.lower() for word in ["exists", "contains", "includes", "has"]):
        return "EXISTENCE"
    if any(word in claim.lower() for word in ["returns", "produces", "generates", "creates"]):
        return "BEHAVIOR"
    return "GENERAL"


def is_supported(claim_type: str, anchors: Dict[str, Set[str]], chunks: List[Dict]) -> tuple:
    """
    Check if claim is supported by chunks.
    
    Rules:
    - NUMERIC: >=1 numeric anchor AND >=1 code anchor in same chunk
    - Others: >=2 anchors total in same chunk, with >=1 code anchor if any exist
    
    Returns: (supported: bool, matching_chunk_ids: list, match_count: int)
    """
    # Flatten all anchors
    all_anchors = set()
    for anchor_set in anchors.values():
        all_anchors.update(anchor_set)
    
    if not all_anchors:
        return False, [], 0
    
    code_anchors = anchors["snake_case"] | anchors["camel_case"] | anchors["file_path"]
    numeric_anchors = anchors["numeric"]
    
    matching_chunks = []
    max_matches = 0
    
    for chunk in chunks:
        chunk_text = chunk.get("text", "")
        chunk_text_lower = chunk_text.lower()
        
        # Count matches in this chunk
        matches = sum(1 for anchor in all_anchors if anchor.lower() in chunk_text_lower)
        numeric_matches = sum(1 for anchor in numeric_anchors if anchor in chunk_text)
        code_matches = sum(1 for anchor in code_anchors if anchor in chunk_text)
        
        # Check support rules
        if claim_type == "NUMERIC":
            if numeric_matches >= 1 and code_matches >= 1:
                matching_chunks.append(chunk["chunk_id"])
                max_matches = max(max_matches, matches)
        else:
            if matches >= 2:
                # If code anchors exist, at least 1 must match
                if code_anchors and code_matches == 0:
                    continue
                matching_chunks.append(chunk["chunk_id"])
                max_matches = max(max_matches, matches)
    
    return len(matching_chunks) > 0, matching_chunks[:3], max_matches


def score_claims(answer: str, chunks: List[Dict]) -> Dict:
    """
    Score all claims in answer against chunks.
    
    Returns detailed scoring with per-claim breakdown.
    """
    sentences = split_sentences(answer)
    
    claim_results = []
    unsupported_count = 0
    
    for claim_text in sentences:
        # Extract anchors
        anchors = extract_anchors(claim_text)
        
        # Classify claim
        claim_type = classify_claim(claim_text, anchors)
        
        # Check support
        supported, matching_chunk_ids, match_count = is_supported(claim_type, anchors, chunks)
        
        if not supported:
            unsupported_count += 1
        
        # Flatten anchors for output
        all_anchors = []
        for anchor_set in anchors.values():
            all_anchors.extend(list(anchor_set))
        
        claim_results.append({
            "claim_text": claim_text[:100] + "..." if len(claim_text) > 100 else claim_text,
            "claim_type": claim_type,
            "anchors": all_anchors[:10],  # Limit for readability
            "supported": supported,
            "matching_chunk_ids": matching_chunk_ids,
            "match_count": match_count,
        })
    
    total_claims = len(sentences)
    unsupported_rate = round(unsupported_count / total_claims, 3) if total_claims > 0 else 0.0
    
    # Check for overconfidence markers
    answer_lower = answer.lower()
    overconfidence_flag = unsupported_count > 0 and any(
        marker in answer_lower for marker in OVERCONFIDENCE_MARKERS
    )
    
    return {
        "total_claims": total_claims,
        "unsupported_count": unsupported_count,
        "unsupported_rate": unsupported_rate,
        "overconfidence_flag": overconfidence_flag,
        "claims": claim_results,
    }


def handle(task: TaskEnvelope) -> dict:
    """
    A2A handler for Veritas agent.
    
    Actions:
        - "score": Extract claims and match against chunks
    
    Returns:
        Structured dict with claim scoring results
    """
    action = task.action
    payload = task.payload
    
    if action == "score":
        answer = payload.get("answer", "")
        chunks = payload.get("chunks", [])
        
        # Enforce deterministic inputs
        assert isinstance(chunks, list), "chunks must be a list"
        
        if not answer:
            return {
                "total_claims": 0,
                "unsupported_count": 0,
                "unsupported_rate": 0.0,
                "overconfidence_flag": False,
                "claims": [],
            }
        
        return score_claims(answer, chunks)
    
    else:
        raise ValueError(f"Unknown action: {action}")


# Register with bus
AGENT_ID = "veritas"
bus.register(AGENT_ID, handle)
