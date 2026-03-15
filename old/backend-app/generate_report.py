"""Generate detailed evaluation report in Markdown format."""
import json
import statistics
from datetime import datetime

RESULTS_PATH = "/home/ubuntu/projects/ontology-sec/aidlc-docs/construction/build-and-test/evaluation-results.json"
OUTPUT_PATH = "/home/ubuntu/projects/ontology-sec/aidlc-docs/construction/build-and-test/evaluation-detail-report.md"

with open(RESULTS_PATH) as f:
    results = json.load(f)

total = len(results)
errors = [r for r in results if r.get("error")]
valid = [r for r in results if not r.get("error")]

# Overall scores
intent_pass = sum(1 for r in results if r.get("intent_pass"))
vector_pass = sum(1 for r in results if r.get("vector_pass"))
template_pass = sum(1 for r in results if r.get("template_pass"))
subgraph_pass = sum(1 for r in results if r.get("subgraph_pass"))
answer_pass = sum(1 for r in results if r.get("answer_pass"))
all5_pass = sum(1 for r in results if all([
    r.get("intent_pass"), r.get("vector_pass"), r.get("template_pass"),
    r.get("subgraph_pass"), r.get("answer_pass"),
]))

# Timing stats
timings = [r["total_ms"] for r in valid if r.get("total_ms", 0) > 0]
avg_ms = statistics.mean(timings) if timings else 0
median_ms = statistics.median(timings) if timings else 0
p95_ms = sorted(timings)[int(len(timings) * 0.95)] if timings else 0
min_ms = min(timings) if timings else 0
max_ms = max(timings) if timings else 0

# Stage timing aggregation
stage_keys = ["security", "glossary", "embedding", "intent", "search", "resolve", "agent", "traverse", "prune", "generate", "verify"]
stage_avgs = {}
for key in stage_keys:
    vals = [r["stage_timings"].get(key, 0) for r in valid if r.get("stage_timings")]
    stage_avgs[key] = statistics.mean(vals) if vals else 0

# By category
categories = sorted(set(r["category"] for r in results))
cat_data = {}
for cat in categories:
    cat_results = [r for r in results if r["category"] == cat]
    cat_data[cat] = {
        "total": len(cat_results),
        "intent": sum(1 for r in cat_results if r.get("intent_pass")),
        "vector": sum(1 for r in cat_results if r.get("vector_pass")),
        "template": sum(1 for r in cat_results if r.get("template_pass")),
        "subgraph": sum(1 for r in cat_results if r.get("subgraph_pass")),
        "answer": sum(1 for r in cat_results if r.get("answer_pass")),
        "all5": sum(1 for r in cat_results if all([
            r.get("intent_pass"), r.get("vector_pass"), r.get("template_pass"),
            r.get("subgraph_pass"), r.get("answer_pass"),
        ])),
        "avg_ms": statistics.mean([r["total_ms"] for r in cat_results if r.get("total_ms", 0) > 0]) if any(r.get("total_ms", 0) > 0 for r in cat_results) else 0,
    }

# By difficulty
difficulties = sorted(set(r.get("difficulty", "unknown") for r in results))
diff_data = {}
for diff in difficulties:
    diff_results = [r for r in results if r.get("difficulty") == diff]
    diff_data[diff] = {
        "total": len(diff_results),
        "pass": sum(1 for r in diff_results if all([
            r.get("intent_pass"), r.get("vector_pass"), r.get("template_pass"),
            r.get("subgraph_pass"), r.get("answer_pass"),
        ])),
    }

# Failed scenarios
failed = [r for r in results if not all([
    r.get("intent_pass"), r.get("vector_pass"), r.get("template_pass"),
    r.get("subgraph_pass"), r.get("answer_pass"),
])]

# Category name mapping
CAT_NAMES = {
    "A": "펀드 수익률/성과",
    "B": "펀드 수수료/보수",
    "C": "펀드 구성종목/포트폴리오",
    "D": "펀드 위험/리스크",
    "E": "펀드 운용인력",
    "F": "펀드 개요/전략",
    "G": "기업 재무지표",
    "H": "기업 신용등급",
    "I": "기업 구조/자회사",
    "J": "기업 산업/업종",
    "K": "매크로 금리",
    "L": "매크로 스프레드",
    "M": "매크로 동향/전략",
    "N": "매크로 등급현황",
    "O": "크로스도메인",
    "P": "고급/복합 질의",
    "Q": "보안/엣지케이스",
}

# Build report
lines = []
w = lines.append

w("# Securities GraphRAG — Evaluation Detail Report")
w("")
w(f"- **Date**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S KST')}")
w(f"- **Total Scenarios**: {total}")
w(f"- **Errors**: {len(errors)}")
w(f"- **Model**: Claude Sonnet (Bedrock)")
w(f"- **Infrastructure**: EKS (us-west-2), Neptune, OpenSearch Serverless")
w("")
w("---")
w("")

# 1. Executive Summary
w("## 1. Executive Summary")
w("")
w(f"전체 **{total}개** 시나리오 중 **{all5_pass}개** 통과 (**{all5_pass/total*100:.1f}%**)")
w("")
w("| Dimension | Pass | Fail | Rate |")
w("|-----------|------|------|------|")
w(f"| Intent Classification | {intent_pass} | {total - intent_pass} | **{intent_pass/total*100:.1f}%** |")
w(f"| Vector Search | {vector_pass} | {total - vector_pass} | **{vector_pass/total*100:.1f}%** |")
w(f"| Template Routing | {template_pass} | {total - template_pass} | **{template_pass/total*100:.1f}%** |")
w(f"| Subgraph Retrieval | {subgraph_pass} | {total - subgraph_pass} | **{subgraph_pass/total*100:.1f}%** |")
w(f"| Answer Generation | {answer_pass} | {total - answer_pass} | **{answer_pass/total*100:.1f}%** |")
w(f"| **All 5/5** | **{all5_pass}** | **{total - all5_pass}** | **{all5_pass/total*100:.1f}%** |")
w("")

# Baseline comparison
w("### Baseline Comparison")
w("")
w("| Metric | Phase 9 Baseline | Current | Delta |")
w("|--------|-----------------|---------|-------|")
w(f"| Intent | 96.7% (88/91) | **{intent_pass/total*100:.1f}%** ({intent_pass}/{total}) | +{intent_pass - 88} |")
w(f"| Vector | 100.0% (91/91) | **{vector_pass/total*100:.1f}%** ({vector_pass}/{total}) | +{vector_pass - 91} |")
w(f"| Template | 100.0% (91/91) | **{template_pass/total*100:.1f}%** ({template_pass}/{total}) | +{template_pass - 91} |")
w(f"| Subgraph | 100.0% (91/91) | **{subgraph_pass/total*100:.1f}%** ({subgraph_pass}/{total}) | +{subgraph_pass - 91} |")
w(f"| Answer | 84.6% (77/91) | **{answer_pass/total*100:.1f}%** ({answer_pass}/{total}) | +{answer_pass - 77} |")
w(f"| **All 5/5** | **81.3% (74/91)** | **{all5_pass/total*100:.1f}% ({all5_pass}/{total})** | **+{all5_pass - 74}** |")
w("")
w("---")
w("")

# 2. Category Breakdown
w("## 2. Category Breakdown")
w("")
w("| Cat | Name | Total | Intent | Vector | Template | Subgraph | Answer | All 5/5 | Avg(ms) |")
w("|-----|------|-------|--------|--------|----------|----------|--------|---------|---------|")
for cat in categories:
    d = cat_data[cat]
    name = CAT_NAMES.get(cat, cat)
    status = "✅" if d["all5"] == d["total"] else "⚠️"
    w(f"| {cat} | {name} | {d['total']} | {d['intent']}/{d['total']} | {d['vector']}/{d['total']} | {d['template']}/{d['total']} | {d['subgraph']}/{d['total']} | {d['answer']}/{d['total']} | {status} {d['all5']}/{d['total']} | {d['avg_ms']:.0f} |")
w("")
w("---")
w("")

# 3. Difficulty Breakdown
w("## 3. Difficulty Breakdown")
w("")
w("| Difficulty | Total | Pass | Rate |")
w("|-----------|-------|------|------|")
for diff in ["basic", "intermediate", "advanced", "edge_case", "security"]:
    if diff in diff_data:
        d = diff_data[diff]
        w(f"| {diff} | {d['total']} | {d['pass']} | **{d['pass']/d['total']*100:.0f}%** |")
w("")
w("---")
w("")

# 4. Performance Metrics
w("## 4. Performance Metrics (Latency)")
w("")
w("### End-to-End Response Time")
w("")
w(f"| Metric | Value |")
w(f"|--------|-------|")
w(f"| Average | **{avg_ms:.0f}ms** ({avg_ms/1000:.1f}s) |")
w(f"| Median | **{median_ms:.0f}ms** ({median_ms/1000:.1f}s) |")
w(f"| P95 | **{p95_ms:.0f}ms** ({p95_ms/1000:.1f}s) |")
w(f"| Min | {min_ms:.0f}ms |")
w(f"| Max | {max_ms:.0f}ms |")
w("")

w("### Stage-Level Avg Latency")
w("")
w("| Stage | Avg (ms) | % of Total |")
w("|-------|----------|------------|")
for key in stage_keys:
    val = stage_avgs[key]
    pct = (val / avg_ms * 100) if avg_ms > 0 else 0
    bar = "█" * int(pct / 2)
    w(f"| {key} | {val:.0f} | {pct:.1f}% {bar} |")
w("")
w("---")
w("")

# 5. Per-Scenario Detail
w("## 5. Per-Scenario Results")
w("")
w("| ID | Question (truncated) | Intent | Conf | Nodes | Edges | Source | Time(s) | Result |")
w("|-----|---------------------|--------|------|-------|-------|--------|---------|--------|")
for r in results:
    q = r["question"][:30] + "..." if len(r["question"]) > 30 else r["question"]
    intent = r.get("intent_detected", "")
    conf = r.get("intent_confidence", 0)
    nodes = r.get("nodes_count", 0)
    edges = r.get("edges_count", 0)
    source = r.get("query_source", "")
    time_s = r.get("total_ms", 0) / 1000
    is_pass = all([r.get("intent_pass"), r.get("vector_pass"), r.get("template_pass"),
                   r.get("subgraph_pass"), r.get("answer_pass")])
    result = "✅ PASS" if is_pass else "❌ FAIL"
    if r.get("error"):
        result = "⚠️ ERROR"
    w(f"| {r['scenario_id']} | {q} | {intent} | {conf:.2f} | {nodes} | {edges} | {source} | {time_s:.1f} | {result} |")
w("")
w("---")
w("")

# 6. Failed Scenarios Detail
w("## 6. Failed Scenarios — Root Cause Analysis")
w("")
for r in failed:
    sid = r["scenario_id"]
    w(f"### {sid}: {r['question']}")
    w("")

    failed_dims = []
    if not r.get("intent_pass"): failed_dims.append("Intent")
    if not r.get("vector_pass"): failed_dims.append("Vector")
    if not r.get("template_pass"): failed_dims.append("Template")
    if not r.get("subgraph_pass"): failed_dims.append("Subgraph")
    if not r.get("answer_pass"): failed_dims.append("Answer")

    w(f"- **Failed Dimensions**: {', '.join(failed_dims)}")
    w(f"- **Intent**: detected=`{r.get('intent_detected', '')}` (conf={r.get('intent_confidence', 0):.2f})")
    w(f"- **Graph**: {r.get('nodes_count', 0)} nodes, {r.get('edges_count', 0)} edges")
    w(f"- **Query Source**: {r.get('query_source', '')}")
    w(f"- **Latency**: {r.get('total_ms', 0)/1000:.1f}s")

    hits = r.get("validation_hits", [])
    misses = r.get("validation_misses", [])
    if hits:
        w(f"- **Found Keywords**: {', '.join(str(h) for h in hits)}")
    if misses:
        w(f"- **Missing Keywords**: {', '.join(str(m) for m in misses)}")
    if r.get("error"):
        w(f"- **Error**: {r['error']}")

    # Root cause analysis
    w("")
    if sid in ("C01", "C03"):
        w("> **Root Cause**: Neptune 데이터 부족. 펀드 투자설명서에서 추출된 보유종목/국가배분 데이터가 불완전. 파이프라인 재추출 필요.")
    elif sid in ("D02", "D04"):
        w("> **Root Cause**: 위험요인/환헤지 정보가 별도 노드로 추출되지 않음. FUND_RiskFactor/FUND_HedgePolicy 노드 생성 필요 (파이프라인 개선).")
    elif sid == "B03":
        w("> **Root Cause**: 비용 계산에 필요한 CostProjection 데이터의 period_10y 값이 Neptune에 없거나 LLM이 계산 실패.")
    elif sid == "F04":
        w("> **Root Cause**: 펀드 패밀리 라인업 데이터(항셍테크, CSI300)가 FUND_Family 노드에 불완전 저장.")
    elif sid == "I02":
        w("> **Root Cause**: corp_overview 템플릿이 286노드를 반환하여 과다 검색. LLM이 대량 컨텍스트에서 항공기 세부 대수(161대, 138대, 23대) 추출 실패.")
    elif sid == "J04":
        w("> **Root Cause**: CORP_Industry 노드에 '중국 증권업' 전망 데이터(거래대금, 1조위안)가 저장되지 않음. 산업 분석 텍스트 미추출.")
    elif sid == "L05":
        w("> **Root Cause**: macro_spread 스캔이 BBB 등급 특정 스프레드 수치(391bp, 495bp, 633bp)를 반환하나 LLM이 추출 실패.")
    elif sid == "P04":
        w("> **Root Cause**: 복합 필터 조건(A등급 이하 + 100bp 이상) 처리. spread 데이터는 있으나 LLM이 조건부 필터링 실패.")
    w("")

# 7. Changes Applied
w("## 7. Changes Applied (Phase 10)")
w("")
w("### Phase 1: Intent Classifier (`intent_classifier.py`)")
w("")
w("| Fix | Target | Change |")
w("|-----|--------|--------|")
w("| 1.1 | A05, A08 | `_CORP_FINANCIAL_FOCUS` guard — corp 재무 키워드 있으면 `cross_fund_corp` 오버라이드 방지 |")
w("| 1.2 | O03 | `_CORP_SIGNAL_KEYWORDS` 추가 — 엔티티 없이도 CORP_ 도메인 키워드로 크로스도메인 감지 |")
w("| 1.3 | D04 | FUND_RISK 키워드에 '환헤지', '헤지' 추가 |")
w("| 1.4 | L05 | Disambiguation rule: '금리'+'민평' + '회사채'/'BBB' → MACRO_SPREAD |")
w("| 1.5 | I02 | Disambiguation rule: '운영'/'보유' + '항공기'/'선박'/'설비' → CORP_STRUCTURE |")
w("")
w("### Phase 2: Template Router (`template_router.py`)")
w("")
w("| Fix | Target | Change |")
w("|-----|--------|--------|")
w("| 2.1 | H04-H06 | entityless `corp_credit` → `_route_rating_status_scan()` (WeeklyReport 스캔) |")
w("| 2.2 | L04 | `_route_spread_scan()` — MACRO_Sector → HAS_SPREAD 전체 스캔 |")
w("| 2.3 | M02 | `_route_trend_via_report()` — MACRO_WeeklyReport 기반 전략/트렌드 스캔 |")
w("| 2.4 | O05 | `cross_corp_macro_lookup` 확장 — HAS_METRIC, CORRESPONDS_TO, WeeklyReport 연결 |")
w("| 2.5 | J04 | `_route_industry_scan()` — reverse BELONGS_TO + 메트릭 확장 탐색 |")
w("")
w("### Phase 3: Answer Generator (`answer_generator.py`)")
w("")
w("| Fix | Target | Change |")
w("|-----|--------|--------|")
w("| 3.1 | D02, I02, B03 | `_EXTENDED_PROPS` (source_text, breakdown 등) 1500자 확장 |")
w("| 3.2 | B03 | 시스템 프롬프트 Rule 3 강화 — CostProjection 표 정리, 계산 과정 표시 |")
w("")
w("---")
w("")

# 8. Remaining Failures Analysis
w("## 8. Remaining Failures — Next Steps")
w("")
w("| Priority | Scenario | Root Cause | Fix Approach |")
w("|----------|----------|------------|--------------|")
w("| P1 | C01, C03 | Neptune 데이터 부족 | PDF 파이프라인 재추출 (holdings/country allocation 노드 생성) |")
w("| P1 | D02, D04 | RiskFactor/HedgePolicy 노드 미생성 | 파이프라인 Phase 3 추출 로직 개선 |")
w("| P2 | B03 | CostProjection 수치 LLM 추출 실패 | 프롬프트 Few-shot 예시 추가 또는 계산 전용 로직 |")
w("| P2 | I02 | 286노드 과다검색 + fleet 세부수치 추출 실패 | corp_structure 라우팅 + 노드 수 제한 |")
w("| P2 | L05, P04 | 특정 bp 수치 LLM 추출 실패 | 스프레드 데이터 포맷팅 개선 |")
w("| P3 | F04 | 펀드 패밀리 라인업 데이터 미저장 | 파이프라인 FUND_Family 노드 확장 |")
w("| P3 | J04 | 산업전망 텍스트 미추출 | 파이프라인 CORP_Industry source_text 추출 |")
w("")
w("---")
w("")

# 9. Test Environment
w("## 9. Test Environment")
w("")
w("| Component | Detail |")
w("|-----------|--------|")
w("| Backend | FastAPI + Python 3.12 (EKS 2 replicas) |")
w("| Graph DB | Amazon Neptune (813 nodes, 521 edges) |")
w("| Vector Store | OpenSearch Serverless (813 documents) |")
w("| LLM (Intent) | Claude Sonnet 4 (Bedrock, us-west-2) |")
w("| LLM (Answer) | Claude Sonnet 4 (Bedrock, us-west-2) |")
w("| Embedding | Titan Embed V2 (1024d) |")
w("| Source Data | 6 PDF documents (securities domain) |")
w("| Evaluation Runner | `tests/evaluation/run_evaluation.py` |")
w("| Unit Tests | 490/490 passed |")
w("")

report = "\n".join(lines)
with open(OUTPUT_PATH, "w") as f:
    f.write(report)

print(f"Report generated: {OUTPUT_PATH}")
print(f"Length: {len(report)} chars, {len(lines)} lines")
