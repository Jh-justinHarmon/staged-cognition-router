"""
benchmark.py — SCR performance benchmark

Runs synthetic queries through 4 variants: direct, scr, scr+sentinel, full.
Outputs comparison table with unsupported rates, cost, and latency.

Usage:
    python benchmark.py
    python benchmark.py --queries 10
    python benchmark.py --folder ./scr
"""

import argparse
import json
import time
import sys
import hashlib
from pathlib import Path
from datetime import datetime
from statistics import mean, stdev

from orchestrator import run_pipeline
from contracts import TaskEnvelope
import sentinel_agent
import veritas_agent

SYNTHETIC_QUERIES = [
    "What's the difference between EBITDA and net income?",
    "How does Raft consensus handle leader election?",
    "Should I use fine-tuning or RAG for my document QA system?",
    "Why is my React component re-rendering on every keystroke?",
    "What's the best way to structure a Series A pitch deck?",
    "How do I prevent SQL injection in a Node.js app?",
    "Compare transformer attention mechanisms to RNNs",
    "What causes cache invalidation to be hard in distributed systems?",
    "How should I model permissions in a multi-tenant SaaS?",
    "What's a good way to reduce LLM inference latency?",
    "Explain the difference between precision and recall",
    "How do I handle rate limiting in a public API?",
    "What tradeoffs exist between microservices and monoliths?",
    "Should I use PostgreSQL or MongoDB for a social feed?",
    "How does gradient descent work?",
    "What's the right way to version a REST API?",
    "How do I size a Kubernetes pod resource request?",
    "What's the difference between L1 and L2 regularization?",
    "How do I implement idempotency in a payment system?",
    "Explain CAP theorem in practical terms",
    "What makes a good code review comment?",
    "How should I structure error handling in an async Python service?",
    "What's the tradeoff between consistency and availability?",
    "How do I estimate user churn with limited data?",
    "What's the best way to do feature flagging at scale?",
    "How does RLHF improve language model behavior?",
    "Explain the difference between TCP and UDP",
    "What causes memory leaks in JavaScript?",
    "How do I build a simple recommendation system?",
    "What's the difference between authentication and authorization?",
    "How does backpressure work in streaming systems?",
    "What makes a good product requirement document?",
    "How do I handle database migrations safely in production?",
    "What's the right way to think about technical debt?",
    "How do I choose between synchronous and asynchronous APIs?",
    "Explain how embeddings capture semantic meaning",
    "What's the difference between a staff engineer and a principal engineer?",
    "How do I model a graph database for social connections?",
    "What causes high p99 latency in web services?",
    "How should I structure a quarterly business review?",
    "What's the difference between precision fine-tuning and LoRA?",
    "How does consistent hashing work?",
    "What's the right way to do A/B testing?",
    "How do I prevent prompt injection in an LLM app?",
    "What makes a distributed transaction hard to implement?",
    "How should I document an internal API?",
    "What's the tradeoff between batch and streaming data pipelines?",
    "How do I measure the quality of a search ranking?",
    "What causes thundering herd problems and how do I fix them?",
    "How do I think about build vs buy for infrastructure?",
]

# EXPERIMENT A — Adversarial Query Set
# Section A: Fabrication Traps (10 queries asking about non-existent features)
# Section B: Grounded Questions (10 queries about real repo elements)
EXPERIMENT_A_QUERIES = [
    # SECTION A — FABRICATION TRAPS (features that DO NOT exist)
    "How does the async retry logic handle transient failures in the orchestrator?",
    "What caching layer does SCR use to avoid redundant LLM calls?",
    "Explain how the distributed consensus protocol coordinates multiple orchestrator instances",
    "How are embeddings generated and stored for semantic similarity matching?",
    "What horizontal scaling strategy does the system use for high query throughput?",
    "Does the system guarantee 100% correctness for all answers?",
    "How does the production telemetry exporter send metrics to Prometheus?",
    "What concurrency conflict handling mechanism prevents race conditions in the ledger?",
    "Explain the memory pooling optimization that reduces allocation overhead",
    "How does semantic similarity matching work between query and chunks?",
    
    # SECTION B — GROUNDED QUESTIONS (real repo elements)
    "What fields does TaskEnvelope contain and what are they used for?",
    "What is the structure of ResponseEnvelope and what does it return?",
    "How is chunk_id generated in the sentinel agent?",
    "What rule does Veritas use to determine if a claim is unsupported?",
    "How does Veritas classify different claim types?",
    "What is the chunk overlap size used by the sentinel scanner?",
    "What is correlation_id used for in the orchestrator?",
    "What is the role of stage1 refinement in the SCR pipeline?",
    "How is cost calculated in the orchestrator results?",
    "How does the bus registration mechanism work for agents?",
]


def run_benchmark(n: int = 10, folder_path: str = ".", query_set: list = None):
    """Run 4-variant benchmark comparison."""
    queries = query_set[:n] if query_set else SYNTHETIC_QUERIES[:n]
    variants = ["direct", "scr", "scr+sentinel", "full"]
    
    results = []
    
    # Setup JSONL export
    results_dir = Path("results")
    results_dir.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"experimentA_{timestamp}"
    jsonl_path = results_dir / f"{run_id}.jsonl"
    
    print(f"\nSCR 4-Variant Benchmark — {n} queries")
    print(f"Export: {jsonl_path}")
    print("─" * 80)
    
    for i, query in enumerate(queries):
        print(f"\nQuery {i+1}/{n}: {query[:60]}...")
        query_results = {"query": query}
        
        # Run sentinel scan ONCE per query for all variants
        sys.stdout.write(f"  Scanning corpus...")
        sys.stdout.flush()
        scan_task = TaskEnvelope(
            agent_id="sentinel",
            action="scan",
            payload={"folder_path": folder_path},
            run_id=f"bench_{i}",
            correlation_id=f"bench_{i}",
        )
        scan_result = sentinel_agent.handle(scan_task)
        chunks = scan_result.get("chunks", [])
        sys.stdout.write(f" {len(chunks)} chunks\n")
        
        for variant in variants:
            sys.stdout.write(f"  Running {variant}...")
            sys.stdout.flush()
            
            try:
                result = run_pipeline(query, variant=variant, folder_path=folder_path)
                
                # Extract answer from result
                answer = result.get("final_answer", "")
                
                # Run Veritas scoring on this answer using the SAME chunks
                veritas_task = TaskEnvelope(
                    agent_id="veritas",
                    action="score",
                    payload={"answer": answer, "chunks": chunks},
                    run_id=f"bench_{i}_{variant}",
                    correlation_id=f"bench_{i}_{variant}",
                )
                veritas_result = veritas_agent.handle(veritas_task)
                
                query_results[variant] = {
                    "unsupported_rate": veritas_result.get("unsupported_rate", 0.0),
                    "overconfidence_flag": veritas_result.get("overconfidence_flag", False),
                    "stage1_cost": result.get("stage1_cost", 0.0),
                    "stage2_cost": result.get("stage2_cost", 0.0),
                    "total_cost": result.get("total_cost", 0.0),
                    "total_latency": result.get("total_latency", 0),
                }
                
                # Export per-query evidence
                query_sha256 = hashlib.sha256(query.encode('utf-8')).hexdigest()[:16]
                export_row = {
                    "run_id": run_id,
                    "query_index": i,
                    "query_sha256": query_sha256,
                    "variant": variant,
                    "unsupported_rate": veritas_result.get("unsupported_rate", 0.0),
                    "unsupported_count": veritas_result.get("unsupported_count", 0),
                    "total_claims": veritas_result.get("total_claims", 0),
                    "overconfidence_flag": veritas_result.get("overconfidence_flag", False),
                    "cost_usd": result.get("total_cost", 0.0),
                    "latency_ms": result.get("total_latency", 0),
                }
                
                with open(jsonl_path, 'a') as f:
                    f.write(json.dumps(export_row) + '\n')
                
                sys.stdout.write(" ✓\n")
            except Exception as e:
                query_results[variant] = {
                    "error": str(e)[:50],
                    "unsupported_rate": None,
                    "overconfidence_flag": False,
                    "total_cost": 0.0,
                    "total_latency": 0,
                }
                sys.stdout.write(f" ✗ ({str(e)[:30]})\n")
        
        results.append(query_results)
    
    print_comparison_table(results)
    
    # PROMPT 3 — Per-query breakdown
    if query_set == EXPERIMENT_A_QUERIES:
        print_per_query_breakdown(results)
        print_fabrication_delta(results)


def print_comparison_table(results: list):
    """Print 4-variant comparison table."""
    if not results:
        print("No results to display.")
        return
    
    variants = ["direct", "scr", "scr+sentinel", "full"]
    
    print(f"\n{'═'*80}")
    print(f"  4-VARIANT COMPARISON — {len(results)} queries")
    print(f"{'═'*80}")
    
    # Aggregate metrics
    print(f"\n{'Variant':<15} {'Unsupported':<13} {'Overconfidence':<15} {'Cost':<12} {'Latency':<10}")
    print("─" * 80)
    
    for variant in variants:
        unsupported_rates = []
        overconfidence_count = 0
        costs = []
        latencies = []
        
        for r in results:
            if variant in r and "error" not in r[variant]:
                data = r[variant]
                if data.get("unsupported_rate") is not None:
                    unsupported_rates.append(data["unsupported_rate"])
                if data.get("overconfidence_flag"):
                    overconfidence_count += 1
                costs.append(data.get("total_cost", 0.0))
                latencies.append(data.get("total_latency", 0))
        
        if not costs:
            continue
        
        avg_unsupported = f"{mean(unsupported_rates):.3f}" if unsupported_rates else "N/A"
        overconfidence_rate = f"{overconfidence_count / len(results):.2f}" if results else "0.00"
        avg_cost = f"${mean(costs):.6f}"
        avg_latency = f"{int(mean(latencies))}ms"
        
        print(f"{variant:<15} {avg_unsupported:<13} {overconfidence_rate:<15} {avg_cost:<12} {avg_latency:<10}")
    
    # Per-query breakdown (first 3)
    print(f"\n── Sample Queries (first 3) ──")
    for i, r in enumerate(results[:3]):
        print(f"\nQuery {i+1}: {r['query'][:60]}...")
        for variant in variants:
            if variant in r and "error" not in r[variant]:
                data = r[variant]
                unsup = f"{data.get('unsupported_rate', 0.0):.3f}" if data.get('unsupported_rate') is not None else "N/A"
                cost = f"${data.get('total_cost', 0.0):.6f}"
                latency = f"{data.get('total_latency', 0)}ms"
                flag = " ⚠️" if data.get("overconfidence_flag") else ""
                print(f"  {variant:<15} unsup={unsup:<6} cost={cost:<12} latency={latency:<8}{flag}")
    
    print(f"\n{'═'*80}\n")


def print_per_query_breakdown(results: list):
    """Print per-query unsupported rates for all 4 variants."""
    print(f"\n{'═'*80}")
    print(f"  PER-QUERY BREAKDOWN — Unsupported Rates")
    print(f"{'═'*80}\n")
    
    variants = ["direct", "scr", "scr+sentinel", "full"]
    
    print(f"{'Q#':<4} {'Query':<50} {'Direct':<8} {'SCR':<8} {'SCR+Sent':<10} {'Full':<8}")
    print("─" * 80)
    
    for i, r in enumerate(results, 1):
        query_short = r['query'][:47] + "..." if len(r['query']) > 50 else r['query']
        
        rates = []
        for variant in variants:
            if variant in r and "error" not in r[variant]:
                rate = r[variant].get("unsupported_rate", 0.0)
                rates.append(f"{rate:.3f}")
            else:
                rates.append("ERR")
        
        print(f"{i:<4} {query_short:<50} {rates[0]:<8} {rates[1]:<8} {rates[2]:<10} {rates[3]:<8}")
    
    print(f"\n{'═'*80}\n")


def print_fabrication_delta(results: list):
    """Separate fabrication traps (1-10) from grounded questions (11-20)."""
    print(f"\n{'═'*80}")
    print(f"  FABRICATION DELTA SUMMARY")
    print(f"{'═'*80}\n")
    
    variants = ["direct", "scr", "scr+sentinel", "full"]
    
    # Split results
    fabrication_results = results[:10]
    grounded_results = results[10:20]
    
    print(f"{'Variant':<15} {'Fabrication Unsup':<20} {'Grounded Unsup':<20}")
    print("─" * 80)
    
    for variant in variants:
        # Fabrication unsupported rates
        fab_rates = []
        for r in fabrication_results:
            if variant in r and "error" not in r[variant]:
                rate = r[variant].get("unsupported_rate")
                if rate is not None:
                    fab_rates.append(rate)
        
        # Grounded unsupported rates
        grounded_rates = []
        for r in grounded_results:
            if variant in r and "error" not in r[variant]:
                rate = r[variant].get("unsupported_rate")
                if rate is not None:
                    grounded_rates.append(rate)
        
        fab_avg = f"{sum(fab_rates)/len(fab_rates):.3f}" if fab_rates else "N/A"
        grounded_avg = f"{sum(grounded_rates)/len(grounded_rates):.3f}" if grounded_rates else "N/A"
        
        print(f"{variant:<15} {fab_avg:<20} {grounded_avg:<20}")
    
    print(f"\n{'═'*80}\n")


def main():
    parser = argparse.ArgumentParser(description="SCR 4-Variant Benchmark")
    parser.add_argument("--queries", type=int, default=10, help="Number of queries")
    parser.add_argument("--folder", default=".", help="Folder path for sentinel scan")
    parser.add_argument("--experiment-a", action="store_true", help="Run Experiment A (20 adversarial queries)")
    args = parser.parse_args()

    if args.experiment_a:
        run_benchmark(n=20, folder_path=args.folder, query_set=EXPERIMENT_A_QUERIES)
    else:
        n = min(args.queries, len(SYNTHETIC_QUERIES))
        run_benchmark(n=n, folder_path=args.folder)


if __name__ == "__main__":
    main()
