# DETERMINISTIC SCANNER — SAME INPUT SAME OUTPUT
"""
sentinel_agent.py — Deterministic file scanner + chunker for SCR.

No LLM. No embeddings. Pure deterministic file discovery and chunking.
All operations are sorted and reproducible.
"""

import hashlib
import os
from pathlib import Path
from typing import List, Dict, Set, Tuple

from contracts import TaskEnvelope
import bus


DEFAULT_SKIP_DIRS = {"node_modules", ".git", "dist", "build", "__pycache__", ".venv"}
DEFAULT_EXTENSIONS = {".py", ".md", ".json", ".yaml", ".yml", ".toml", ".txt"}
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
EXTEND_LIMIT = 200


def sha256_short(text: str) -> str:
    """Generate short SHA256 hash (12 chars)."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def chunk_text(text: str, source_path: str) -> List[Dict]:
    """
    Chunk text deterministically with overlap.
    
    Target: 1000 chars per chunk
    Overlap: 150 chars
    Extend to nearest newline within +200 chars
    """
    if not text or len(text) == 0:
        return []
    
    chunks = []
    start = 0
    chunk_index = 0
    
    while start < len(text):
        # Calculate end position
        end = start + CHUNK_SIZE
        
        # If we're at the end, take everything
        if end >= len(text):
            chunk_text = text[start:]
        else:
            # Try to extend to nearest newline within EXTEND_LIMIT
            search_end = min(end + EXTEND_LIMIT, len(text))
            newline_pos = text.find('\n', end, search_end)
            
            if newline_pos != -1:
                end = newline_pos + 1
            
            chunk_text = text[start:end]
        
        # Generate chunk_id from source_path + chunk_index + first 50 chars
        first_50 = chunk_text[:50]
        chunk_id_input = f"{source_path}{chunk_index}{first_50}"
        chunk_id = sha256_short(chunk_id_input)
        
        chunks.append({
            "chunk_id": chunk_id,
            "source_path": source_path,
            "chunk_index": chunk_index,
            "text": chunk_text,
            "char_count": len(chunk_text),
        })
        
        # Move start forward with overlap
        start = end - CHUNK_OVERLAP
        chunk_index += 1
        
        # Prevent infinite loop on very short texts
        if start >= len(text) or end >= len(text):
            break
    
    return chunks


def scan_folder(folder_path: str, extensions: Set[str], skip_dirs: Set[str]) -> Tuple[List[Dict], int]:
    """
    Scan folder recursively for files matching extensions.
    
    Deterministic: sorts all directory walks and filenames.
    """
    folder = Path(folder_path)
    if not folder.exists() or not folder.is_dir():
        return [], 0
    
    all_chunks = []
    file_count = 0
    
    # Collect all paths first, then sort for determinism
    file_paths = []
    for root, dirs, files in os.walk(str(folder)):
        # Skip directories in skip_dirs (sorted)
        dirs[:] = sorted([d for d in dirs if d not in skip_dirs])
        
        # Collect file paths
        for filename in files:
            file_paths.append(Path(root) / filename)
    
    # Sort all file paths for deterministic order
    file_paths.sort()
    
    # Process files in sorted order
    for file_path in file_paths:
        # Check extension
        if file_path.suffix not in extensions:
            continue
        
        # Read file with utf-8, ignore errors
        try:
            text = file_path.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue
        
        # Skip empty files
        if not text or len(text.strip()) == 0:
            continue
        
        # Get relative path for cleaner output
        try:
            relative_path = str(file_path.relative_to(folder))
        except ValueError:
            relative_path = str(file_path)
        
        # Chunk the file
        file_chunks = chunk_text(text, relative_path)
        all_chunks.extend(file_chunks)
        file_count += 1
    
    return all_chunks, file_count


def handle(task: TaskEnvelope) -> dict:
    """
    A2A handler for Sentinel agent.
    
    Actions:
        - "scan": Discover and chunk relevant files
    
    Returns:
        Structured dict with chunks + metadata
    """
    action = task.action
    payload = task.payload
    
    if action == "scan":
        folder_path = payload.get("folder_path", ".")
        extensions = set(payload.get("extensions", DEFAULT_EXTENSIONS))
        skip_dirs = set(payload.get("skip_dirs", DEFAULT_SKIP_DIRS))
        
        chunks, file_count = scan_folder(folder_path, extensions, skip_dirs)
        
        return {
            "chunks": chunks,
            "file_count": file_count,
            "chunk_count": len(chunks),
            "folder_path": folder_path,
        }
    
    else:
        raise ValueError(f"Unknown action: {action}")


# Register with bus
AGENT_ID = "sentinel"
bus.register(AGENT_ID, handle)
