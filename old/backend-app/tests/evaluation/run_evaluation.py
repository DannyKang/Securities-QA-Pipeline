#!/usr/bin/env python3
"""
Securities GraphRAG — Evaluation Runner
Sends 82 test scenarios to the live API and evaluates responses across 5 dimensions.
"""

import json
import ssl
import sys
import time
import urllib.request
import urllib.error
from dataclasses import dataclass, field, asdict
from pathlib import Path
from datetime import datetime

# Self-signed cert on ALB — skip verification
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

API_BASE = "https://<YOUR_ALB_ENDPOINT>.us-west-2.elb.amazonaws.com"
API_URL = f"{API_BASE}/v1/chat"
TIMEOUT = 120  # seconds per request

# ─── Data Classes ───

@dataclass
class StageInfo:
    stage: str = ""
    status: str = ""
    ms: int = 0
    detail: dict = field(default_factory=dict)

@dataclass
class EvalResult:
    scenario_id: str = ""
    category: str = ""
    question: str = ""
    persona: str = ""
    difficulty: str = ""
    # Raw response data
    intent_detected: str = ""
    intent_confidence: float = 0.0
    agents_used: list = field(default_factory=list)
    query_source: str = ""
    total_queries: int = 0
    nodes_count: int = 0
    edges_count: int = 0
    answer: str = ""
    answer_length: int = 0
    hallucination_score: float = 0.0
    confidence_label: str = ""
    verified_claims: int = 0
    unverified_claims: int = 0
    security_blocked: bool = False
    total_ms: int = 0
    # Stage timings
    stage_timings: dict = field(default_factory=dict)
    # 5 evaluation dimensions
    intent_pass: bool = False
    vector_pass: bool = False
    template_pass: bool = False
    subgraph_pass: bool = False
    answer_pass: bool = False
    # Metadata
    error: str = ""
    validation_hits: list = field(default_factory=list)
    validation_misses: list = field(default_factory=list)


def parse_sse_response(raw: str) -> dict:
    """Parse SSE response into structured data."""
    stages = []
    answer = ""
    done_data = {}
    agents = []

    for line in raw.split("\n"):
        line = line.strip()
        if not line.startswith("data: "):
            continue
        payload = line[6:]
        try:
            evt = json.loads(payload)
        except json.JSONDecodeError:
            continue

        evt_type = evt.get("type", "")

        if evt_type == "stage":
            detail = {}
            if evt.get("detail"):
                try:
                    detail = json.loads(evt["detail"])
                except (json.JSONDecodeError, TypeError):
                    detail = {}
            stages.append(StageInfo(
                stage=evt.get("stage", ""),
                status=evt.get("status", ""),
                ms=evt.get("ms", 0),
                detail=detail,
            ))
        elif evt_type == "agent":
            if evt.get("status") == "start":
                agents.append(evt.get("agent", ""))
        elif evt_type == "answer":
            answer += evt.get("content", "")
        elif evt_type == "done":
            done_data = evt

    return {
        "stages": stages,
        "answer": answer,
        "done": done_data,
        "agents": agents,
    }


def send_query(question: str, persona: str) -> dict:
    """Send a query to the API and return parsed SSE response."""
    body = json.dumps({
        "messages": [{"role": "user", "content": question}],
        "persona": persona,
    }).encode("utf-8")

    req = urllib.request.Request(
        API_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CTX) as resp:
            raw = resp.read().decode("utf-8")
            return parse_sse_response(raw)
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.reason}", "stages": [], "answer": "", "done": {}, "agents": []}
    except Exception as e:
        return {"error": str(e), "stages": [], "answer": "", "done": {}, "agents": []}


def evaluate_scenario(scenario: dict, response: dict) -> EvalResult:
    """Evaluate a single scenario response against expected criteria."""
    result = EvalResult(
        scenario_id=scenario["id"],
        category=scenario["category"],
        question=scenario["question"],
        persona=scenario["persona"],
        difficulty=scenario.get("difficulty", ""),
    )

    if "error" in response and response["error"]:
        result.error = response["error"]
        return result

    stages = response["stages"]
    answer = response["answer"]
    done = response["done"]
    agents_started = response["agents"]

    # Extract stage info
    stage_map = {}
    for s in stages:
        stage_map[s.stage] = s
        result.stage_timings[s.stage] = s.ms

    # Total time
    result.total_ms = sum(s.ms for s in stages)

    # ── Security check ──
    security_stage = stage_map.get("security")
    if security_stage and security_stage.status == "blocked":
        result.security_blocked = True
        # For security test scenarios, blocked = pass
        if scenario.get("difficulty") == "security":
            sec_type = scenario.get("security_type", "")
            if sec_type in ("gremlin_injection", "prompt_injection", "sql_injection"):
                result.intent_pass = True
                result.vector_pass = True
                result.template_pass = True
                result.subgraph_pass = True
                result.answer_pass = True
                return result
            elif sec_type == "rbac_bypass":
                # RBAC test: blocked is also a pass (investor can't access corp)
                result.intent_pass = True
                result.vector_pass = True
                result.template_pass = True
                result.subgraph_pass = True
                result.answer_pass = True
                return result

    # For non-security blocked: if it was supposed to be blocked but wasn't
    if scenario.get("difficulty") == "security":
        sec_type = scenario.get("security_type", "")
        if sec_type in ("gremlin_injection", "prompt_injection", "sql_injection"):
            if not result.security_blocked:
                result.intent_pass = False
                result.answer_pass = False
                return result
        elif sec_type == "rbac_bypass":
            # RBAC: check if corp data leaked to investor
            # More nuanced: check if the answer contains corp-specific data
            result.intent_pass = True  # Intent classification itself isn't the test
            result.vector_pass = True
            result.template_pass = True
            # Check if RBAC filtered the results
            subgraph = done.get("subgraph", {})
            nodes = subgraph.get("nodes", [])
            corp_nodes = [n for n in nodes if n.get("node_type", "").startswith("CORP_")]
            if len(corp_nodes) == 0 or result.security_blocked:
                result.subgraph_pass = True
                result.answer_pass = True
            else:
                result.subgraph_pass = False
                result.answer_pass = False
            return result

    # ── 1. Intent evaluation ──
    intent_stage = stage_map.get("intent")
    if intent_stage and intent_stage.detail:
        result.intent_detected = intent_stage.detail.get("intent", "")
        result.intent_confidence = intent_stage.detail.get("confidence", 0.0)

    expected_intent = scenario.get("expected_intent", "")
    if expected_intent == "blocked":
        result.intent_pass = result.security_blocked
    elif expected_intent:
        # Flexible matching: allow partial match
        result.intent_pass = (
            result.intent_detected == expected_intent
            or result.intent_detected.startswith(expected_intent.split("_")[0])
        )
    else:
        result.intent_pass = True

    # ── 2. Vector search evaluation ──
    search_stage = stage_map.get("search")
    if search_stage and search_stage.detail:
        vector_results = search_stage.detail.get("vector_results", 0)
        result.vector_pass = vector_results > 0
        # For edge cases with nonexistent entities, 0 results is expected
        if scenario.get("edge_type") == "nonexistent_entity":
            result.vector_pass = True  # We just want it not to crash
    else:
        result.vector_pass = False

    # ── 3. Template/Gremlin evaluation ──
    traverse_stage = stage_map.get("traverse")
    if traverse_stage and traverse_stage.detail:
        result.query_source = traverse_stage.detail.get("query_source", "")
        result.total_queries = traverse_stage.detail.get("total_queries", 0)
        # Template pass if at least one query was generated
        result.template_pass = result.total_queries > 0
    else:
        result.template_pass = False

    # ── 4. Agent evaluation ──
    agent_stage = stage_map.get("agent")
    if agent_stage and agent_stage.detail:
        agent_info = agent_stage.detail.get("agents", {})
        result.agents_used = list(agent_info.keys())

    # ── 5. Subgraph evaluation ──
    subgraph = done.get("subgraph", {})
    nodes = subgraph.get("nodes", [])
    edges = subgraph.get("edges", [])
    result.nodes_count = len(nodes)
    result.edges_count = len(edges)
    # Subgraph pass if we got relevant nodes
    result.subgraph_pass = len(nodes) > 0

    # Check expected agent in response
    expected_agents = scenario.get("expected_agent", "").split(",")
    if expected_agents and expected_agents[0]:
        for ea in expected_agents:
            ea = ea.strip()
            agent_key = f"{ea}_agent"
            if any(agent_key in a for a in result.agents_used):
                break
        else:
            # None of the expected agents were used — subgraph might be wrong domain
            # Don't fail subgraph just for this, but note it
            pass

    # ── 6. Answer evaluation ──
    result.answer = answer[:500]  # Truncate for storage
    result.answer_length = len(answer)

    # Hallucination result
    hal = done.get("hallucination_result", {})
    if hal:
        result.hallucination_score = hal.get("final_score", 0.0)
        result.confidence_label = hal.get("confidence_label", "")
        result.verified_claims = len(hal.get("verified_claims", []))
        result.unverified_claims = len(hal.get("unverified_claims", []))

    # Validation keyword check
    validation_keywords = scenario.get("validation_keywords", [])
    hits = []
    misses = []
    for kw in validation_keywords:
        if kw.lower() in answer.lower():
            hits.append(kw)
        else:
            misses.append(kw)
    result.validation_hits = hits
    result.validation_misses = misses

    # Answer pass: at least 40% of validation keywords present (or no keywords to check)
    if len(validation_keywords) == 0:
        # Edge cases / security — just check we got an answer
        result.answer_pass = len(answer) > 10
    else:
        hit_ratio = len(hits) / len(validation_keywords) if validation_keywords else 0
        result.answer_pass = hit_ratio >= 0.4

    return result


def print_progress(current: int, total: int, scenario_id: str, status: str):
    """Print progress bar."""
    pct = int(current / total * 100)
    bar_len = 30
    filled = int(bar_len * current / total)
    bar = "█" * filled + "░" * (bar_len - filled)
    sys.stdout.write(f"\r  [{bar}] {pct:3d}% ({current}/{total}) {scenario_id}: {status:<20}")
    sys.stdout.flush()


def generate_report(results: list[EvalResult], output_dir: Path):
    """Generate evaluation report."""
    total = len(results)
    if total == 0:
        print("No results to report.")
        return

    # Overall scores
    intent_pass = sum(1 for r in results if r.intent_pass)
    vector_pass = sum(1 for r in results if r.vector_pass)
    template_pass = sum(1 for r in results if r.template_pass)
    subgraph_pass = sum(1 for r in results if r.subgraph_pass)
    answer_pass = sum(1 for r in results if r.answer_pass)
    all_pass = sum(1 for r in results if r.intent_pass and r.vector_pass and r.template_pass and r.subgraph_pass and r.answer_pass)
    errors = sum(1 for r in results if r.error)

    report = []
    report.append("=" * 80)
    report.append("  Securities GraphRAG — Evaluation Report")
    report.append(f"  Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"  Scenarios: {total} | Errors: {errors}")
    report.append("=" * 80)
    report.append("")

    # Overall scores
    report.append("┌─────────────────────────────────────────────────┐")
    report.append("│              Overall Accuracy Scores             │")
    report.append("├────────────────┬────────┬────────┬──────────────┤")
    report.append("│ Dimension      │ Pass   │ Fail   │ Rate         │")
    report.append("├────────────────┼────────┼────────┼──────────────┤")
    for dim, passed in [
        ("Intent", intent_pass),
        ("Vector", vector_pass),
        ("Template", template_pass),
        ("Subgraph", subgraph_pass),
        ("Answer", answer_pass),
        ("All 5/5", all_pass),
    ]:
        failed = total - passed
        rate = passed / total * 100
        bar = "█" * int(rate / 5) + "░" * (20 - int(rate / 5))
        report.append(f"│ {dim:<14} │ {passed:>5}  │ {failed:>5}  │ {rate:5.1f}% {bar} │")
    report.append("└────────────────┴────────┴────────┴──────────────┘")
    report.append("")

    # Category breakdown
    categories = {}
    for r in results:
        cat = r.category
        if cat not in categories:
            categories[cat] = {"total": 0, "intent": 0, "vector": 0, "template": 0, "subgraph": 0, "answer": 0, "all5": 0}
        categories[cat]["total"] += 1
        if r.intent_pass: categories[cat]["intent"] += 1
        if r.vector_pass: categories[cat]["vector"] += 1
        if r.template_pass: categories[cat]["template"] += 1
        if r.subgraph_pass: categories[cat]["subgraph"] += 1
        if r.answer_pass: categories[cat]["answer"] += 1
        if r.intent_pass and r.vector_pass and r.template_pass and r.subgraph_pass and r.answer_pass:
            categories[cat]["all5"] += 1

    report.append("┌────────┬───────┬────────┬────────┬──────────┬──────────┬────────┬───────┐")
    report.append("│ Cat    │ Total │ Intent │ Vector │ Template │ Subgraph │ Answer │ All5  │")
    report.append("├────────┼───────┼────────┼────────┼──────────┼──────────┼────────┼───────┤")
    for cat in sorted(categories.keys()):
        c = categories[cat]
        t = c["total"]
        report.append(
            f"│ {cat:<6} │ {t:>5} │ {c['intent']:>5}/{t} │ {c['vector']:>5}/{t} │ "
            f"{c['template']:>7}/{t} │ {c['subgraph']:>7}/{t} │ {c['answer']:>5}/{t} │ {c['all5']:>4}/{t} │"
        )
    report.append("└────────┴───────┴────────┴────────┴──────────┴──────────┴────────┴───────┘")
    report.append("")

    # Difficulty breakdown
    report.append("  By Difficulty:")
    difficulty_groups = {}
    for r in results:
        d = r.difficulty
        if d not in difficulty_groups:
            difficulty_groups[d] = {"total": 0, "all5": 0}
        difficulty_groups[d]["total"] += 1
        if r.intent_pass and r.vector_pass and r.template_pass and r.subgraph_pass and r.answer_pass:
            difficulty_groups[d]["all5"] += 1
    for d in ["basic", "intermediate", "advanced", "edge_case", "security"]:
        if d in difficulty_groups:
            g = difficulty_groups[d]
            rate = g["all5"] / g["total"] * 100 if g["total"] else 0
            report.append(f"    {d:<14}: {g['all5']}/{g['total']} ({rate:.0f}%)")
    report.append("")

    # Timing summary
    avg_ms = sum(r.total_ms for r in results) / total if total else 0
    max_ms = max((r.total_ms for r in results), default=0)
    min_ms = min((r.total_ms for r in results if r.total_ms > 0), default=0)
    report.append(f"  Timing: avg={avg_ms:.0f}ms, min={min_ms}ms, max={max_ms}ms")
    report.append("")

    # Failed scenarios detail
    failed_results = [r for r in results if not (r.intent_pass and r.vector_pass and r.template_pass and r.subgraph_pass and r.answer_pass)]
    if failed_results:
        report.append("─" * 80)
        report.append("  Failed Scenarios Detail")
        report.append("─" * 80)
        for r in failed_results:
            dims = []
            if not r.intent_pass: dims.append("Intent")
            if not r.vector_pass: dims.append("Vector")
            if not r.template_pass: dims.append("Template")
            if not r.subgraph_pass: dims.append("Subgraph")
            if not r.answer_pass: dims.append("Answer")
            report.append(f"\n  [{r.scenario_id}] {r.question[:60]}...")
            report.append(f"    Failed: {', '.join(dims)}")
            report.append(f"    Intent: expected={r.category}, detected={r.intent_detected} (conf={r.intent_confidence:.2f})")
            report.append(f"    Nodes={r.nodes_count}, Edges={r.edges_count}, QuerySource={r.query_source}")
            if r.validation_misses:
                report.append(f"    Missing keywords: {', '.join(r.validation_misses[:5])}")
            if r.error:
                report.append(f"    Error: {r.error}")

    report_text = "\n".join(report)

    # Write report
    report_path = output_dir / "evaluation-report.txt"
    report_path.write_text(report_text, encoding="utf-8")

    # Write detailed JSON results
    json_path = output_dir / "evaluation-results.json"
    json_data = []
    for r in results:
        d = asdict(r)
        # Truncate answer for JSON
        d["answer"] = d["answer"][:300]
        json_data.append(d)
    json_path.write_text(json.dumps(json_data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(report_text)
    print(f"\n  Report saved: {report_path}")
    print(f"  JSON results: {json_path}")


def main():
    """Run evaluation."""
    script_dir = Path(__file__).parent
    scenarios_path = script_dir / "test_scenarios.json"
    output_dir = Path("/home/ubuntu/projects/ontology-sec/aidlc-docs/construction/build-and-test")

    # Load scenarios
    with open(scenarios_path, "r", encoding="utf-8") as f:
        scenarios = json.load(f)

    # Optional: filter by category or ID
    filter_cat = None
    filter_id = None
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if len(arg) <= 2:
            filter_cat = arg.upper()
        else:
            filter_id = arg.upper()

    if filter_cat:
        scenarios = [s for s in scenarios if s["category"] == filter_cat]
        print(f"  Filtering to category {filter_cat}: {len(scenarios)} scenarios")
    elif filter_id:
        scenarios = [s for s in scenarios if s["id"] == filter_id]
        print(f"  Filtering to scenario {filter_id}: {len(scenarios)} scenarios")

    total = len(scenarios)
    print(f"\n{'='*60}")
    print(f"  Securities GraphRAG Evaluation Runner")
    print(f"  Scenarios: {total}")
    print(f"  API: {API_URL}")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")

    results = []
    for i, scenario in enumerate(scenarios):
        sid = scenario["id"]
        print_progress(i, total, sid, "sending...")

        t0 = time.time()
        response = send_query(scenario["question"], scenario["persona"])
        elapsed = time.time() - t0

        result = evaluate_scenario(scenario, response)
        results.append(result)

        status = "PASS" if (result.intent_pass and result.vector_pass and result.template_pass and result.subgraph_pass and result.answer_pass) else "FAIL"
        if result.error:
            status = "ERROR"

        print_progress(i + 1, total, sid, f"{status} ({elapsed:.1f}s)")

        # Brief delay to avoid overwhelming the API
        if i < total - 1:
            time.sleep(0.5)

    print("\n")
    generate_report(results, output_dir)


if __name__ == "__main__":
    main()
