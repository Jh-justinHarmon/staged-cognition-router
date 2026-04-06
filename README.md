# Staged Cognition Router (SCR)

Do the cheap, deterministic work first.  
Use a small model to refine the problem.  
Only use a large model for the final step.

This project is a deterministic staged router for LLM pipelines that reduces uncertainty before expensive model calls, supports replay, and tracks cost and latency at each stage.

---

## Why I Built This

Most AI systems send raw user input directly to a capable model and hope for the best. That means the most expensive part of the system is doing parsing, disambiguation, and scope detection before it even starts answering the question.

I built this to test a different approach: reduce uncertainty first, then call the expensive model with a cleaner, narrower prompt.

The goal is to make model calls cheaper, more predictable, and easier to inspect.

---

## What This Is

A staged LLM pipeline with three steps:

**Stage 0 — Grounding (Deterministic)**
- Pattern matching and context extraction
- No LLM
- No cost
- Same input always produces the same output

**Stage 1 — Refinement (Cheap Model)**
- Rewrites the query with explicit intent, scope, and constraints
- Does not answer the question
- Reduces ambiguity and prompt size

**Stage 2 — Execution (Expensive Model)**
- Receives only the refined prompt
- Generates the final answer
- Never sees the raw query

Each stage has defined inputs, defined outputs, and is logged.

---

## Core Idea

Raw queries contain ambiguity: unclear scope, missing constraints, unstated assumptions.  
If you send that directly to an expensive model, it has to guess what you meant.

This pipeline removes ambiguity in stages so the expensive model receives a better question and does less guessing.

Do the cheap thinking first.  
Do the expensive thinking last.

---

## Architecture

```
User Query
   │
   ▼
Stage 0 — Pattern Context (Deterministic)
   │
   ▼
Stage 1 — Cheap Model (Refinement)
   │
   ▼
Stage 2 — Expensive Model (Execution)
   │
   ▼
Ledger (append-only run log)
```

The ledger records tokens, cost, latency, and hashes for every stage so runs can be replayed and inspected.

---

## How to Run

```bash
# Setup
cp .env.example .env
# Add your OPENAI_API_KEY to .env
pip install openai python-dotenv

# Run a query
python scr.py "What's the tradeoff between microservices and a monolith?"

# Run with direct baseline comparison
python scr.py "your query" --compare

# Replay a prior run
python scr.py --replay RUN_ID

# List recent runs
python scr.py --list

# Benchmark
python benchmark.py --queries 10
```

---

## What This Demonstrates

This repo demonstrates:

- Staged LLM routing instead of single-shot prompting
- Deterministic preprocessing before model calls
- Cheap model for refinement, expensive model for execution
- Replayable runs with full stage logs
- Cost and latency tracking per stage
- Clear boundaries between stages

The point is to treat model calls as expensive steps in a pipeline, not the pipeline itself.

---

## Scope

This is a research artifact, not a production system.

It is designed to demonstrate:

- Staged cognition
- Deterministic grounding
- Replayability
- Measured cost and latency
- Clear stage boundaries

It intentionally does not include UI, distributed execution, async orchestration, or vector databases. Those would add complexity without changing the core idea.

This is a small, finished artifact that demonstrates staged routing and economic visibility in LLM pipelines.

---

## What This Project Is (In One Sentence)

Reduce uncertainty first. Call the expensive model last. Log everything so the run can be replayed and measured.
