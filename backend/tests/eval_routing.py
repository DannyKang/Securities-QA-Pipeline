"""Routing evaluation script – measures route accuracy using the eval dataset.

Usage:
    python -m tests.eval_routing              # rule-fallback only (no embedding)
    python -m tests.eval_routing --verbose     # show per-query results
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

# Ensure backend is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.pipeline.intent_classifier import IntentClassifier

_DATASET_PATH = os.path.join(os.path.dirname(__file__), "data", "routing_eval_dataset.json")


def load_dataset(path: str = _DATASET_PATH) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def evaluate(
    dataset: List[Dict[str, Any]],
    classifier: IntentClassifier,
    verbose: bool = False,
) -> Dict[str, Any]:
    """Run evaluation and return metrics dict."""

    total = len(dataset)
    route_correct = 0
    family_correct = 0
    wrong_tool = 0
    method_counts: Counter = Counter()
    route_expected_counts: Counter = Counter()
    route_predicted_counts: Counter = Counter()
    confusion: Dict[str, Counter] = defaultdict(Counter)

    results: List[Dict[str, Any]] = []
    latencies: List[float] = []

    for item in dataset:
        qid = item["id"]
        query = item["query"]
        expected_route = item["expected_route"]
        expected_family = item["expected_family"]

        t0 = time.perf_counter()
        intent = classifier.classify(query)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        latencies.append(elapsed_ms)

        rd = intent.routing_decision
        predicted_route = rd.route.value if rd else "unknown"
        predicted_family = rd.intent_family.value if rd else "unknown"
        method = classifier.classification_method

        route_match = predicted_route == expected_route
        family_match = predicted_family == expected_family

        if route_match:
            route_correct += 1
        if family_match:
            family_correct += 1

        # Wrong-tool: SQL question routed to graph_only, or graph question to sql_only, etc.
        if _is_wrong_tool(expected_route, predicted_route):
            wrong_tool += 1

        method_counts[method] += 1
        route_expected_counts[expected_route] += 1
        route_predicted_counts[predicted_route] += 1
        confusion[expected_route][predicted_route] += 1

        row = {
            "id": qid,
            "query": query[:60],
            "expected": expected_route,
            "predicted": predicted_route,
            "match": route_match,
            "method": method,
            "confidence": round(rd.confidence, 3) if rd else 0,
            "ms": round(elapsed_ms, 2),
        }
        results.append(row)

        if verbose:
            mark = "✓" if route_match else "✗"
            print(f"  {mark} {qid}: {query[:50]:50s} exp={expected_route:25s} got={predicted_route:25s} ({method}, {elapsed_ms:.1f}ms)")

    route_accuracy = route_correct / total if total else 0
    family_accuracy = family_correct / total if total else 0
    wrong_tool_rate = wrong_tool / total if total else 0
    avg_latency = sum(latencies) / len(latencies) if latencies else 0

    metrics = {
        "total": total,
        "route_accuracy": round(route_accuracy, 4),
        "family_accuracy": round(family_accuracy, 4),
        "route_correct": route_correct,
        "family_correct": family_correct,
        "wrong_tool_count": wrong_tool,
        "wrong_tool_rate": round(wrong_tool_rate, 4),
        "avg_latency_ms": round(avg_latency, 2),
        "p95_latency_ms": round(sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0, 2),
        "classification_methods": dict(method_counts),
        "per_route_accuracy": {},
        "confusion_matrix": {},
    }

    # Per-route accuracy
    for route in sorted(route_expected_counts.keys()):
        exp_count = route_expected_counts[route]
        correct = confusion[route].get(route, 0)
        metrics["per_route_accuracy"][route] = {
            "total": exp_count,
            "correct": correct,
            "accuracy": round(correct / exp_count, 4) if exp_count else 0,
        }

    # Confusion matrix
    for expected in sorted(confusion.keys()):
        metrics["confusion_matrix"][expected] = dict(confusion[expected])

    return metrics


# Wrong-tool heuristic: clearly incompatible route assignments
_WRONG_TOOL_PAIRS = {
    ("sql_only", "graph_only"),
    ("sql_only", "vector_only"),
    ("graph_only", "sql_only"),
    ("vector_only", "sql_only"),
    ("vector_only", "graph_only"),
    ("graph_only", "vector_only"),
}


def _is_wrong_tool(expected: str, predicted: str) -> bool:
    return (expected, predicted) in _WRONG_TOOL_PAIRS


def main() -> None:
    verbose = "--verbose" in sys.argv or "-v" in sys.argv

    print("Loading evaluation dataset...")
    dataset = load_dataset()
    print(f"  {len(dataset)} queries loaded")

    # Domain/difficulty/route distribution
    domains = Counter(d["domain"] for d in dataset)
    difficulties = Counter(d["difficulty"] for d in dataset)
    routes = Counter(d["expected_route"] for d in dataset)
    print(f"  Domains: {dict(domains)}")
    print(f"  Difficulties: {dict(difficulties)}")
    print(f"  Routes: {dict(routes)}")
    print()

    # Create classifier (rule-fallback only, no embedding client)
    clf = IntentClassifier(bedrock_client=None, model_id="eval")
    print("Running evaluation (rule-fallback mode, no embedding)...")
    print()

    metrics = evaluate(dataset, clf, verbose=verbose)

    print()
    print("=" * 60)
    print("ROUTING EVALUATION RESULTS")
    print("=" * 60)
    print(f"  Total queries:       {metrics['total']}")
    print(f"  Route Accuracy:      {metrics['route_accuracy']:.1%} ({metrics['route_correct']}/{metrics['total']})")
    print(f"  Family Accuracy:     {metrics['family_accuracy']:.1%} ({metrics['family_correct']}/{metrics['total']})")
    print(f"  Wrong-tool Rate:     {metrics['wrong_tool_rate']:.1%} ({metrics['wrong_tool_count']}/{metrics['total']})")
    print(f"  Avg Latency:         {metrics['avg_latency_ms']:.2f} ms")
    print(f"  P95 Latency:         {metrics['p95_latency_ms']:.2f} ms")
    print(f"  Methods:             {metrics['classification_methods']}")
    print()
    print("Per-route accuracy:")
    for route, info in metrics["per_route_accuracy"].items():
        print(f"  {route:30s} {info['accuracy']:.1%} ({info['correct']}/{info['total']})")
    print()
    print("Confusion matrix (expected -> predicted):")
    for expected, preds in metrics["confusion_matrix"].items():
        parts = [f"{p}:{c}" for p, c in sorted(preds.items(), key=lambda x: -x[1])]
        print(f"  {expected:30s} -> {', '.join(parts)}")

    # Write JSON report
    report_path = os.path.join(os.path.dirname(__file__), "data", "routing_eval_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    print(f"\nReport saved to: {report_path}")


if __name__ == "__main__":
    main()
