# QA Pipeline SPEC - Part 2: Orchestrator, Agents & API

## 6. Domain Agents (app/agents/)

### 6.1 BaseAgent (base_agent.py) - Abstract Base Class

#### Abstract Method
- `process_request(task: AgentTask) -> AgentResult`

#### Common Helper Methods
- `_filter_entry_nodes(entry_node_ids, namespace) -> list[str]`: Filter node IDs by namespace prefix
- `_build_namespace_query(node_ids, namespace) -> str`: Union of identity + namespace-filtered neighbors Gremlin
- `_build_edge_query(node_ids) -> str`: Gremlin query for inter-node edges
- `_query_edges(neptune, node_ids) -> list[SubgraphEdge]`: Execute edge query, dedup by edge_id

#### Domain Node Labels (DOMAIN_NODE_LABELS constant)
- FUND_: 14 types (Product, Class, Fee, Risk, Benchmark, Strategy, Holding, Performance, Manager, Classification, CostProjection, RiskFactor, HedgePolicy, ProductFamily)
- CORP_: 7 types (Company, Industry, CreditRating, CreditChange, FinancialMetric, Subsidiary, OperationalMetric)
- MACRO_: 9 types (WeeklyReport, Indicator, Trend, Event, CreditSpread, Sector, RatingChange, InvestorFlow, Strategy)

### 6.2 FundAgent (fund_agent.py)

#### Constructor
- `__init__(self, neptune: NeptuneClient, router: TemplateRouter, engine: TraversalEngine)`

#### Processing Flow (5-step cascade with fallback)
```
Step 1: Template Route (via TemplateRouter)
  -> query_source = "template"
Step 2: Comprehensive Template (broader template)
  -> query_source = "comprehensive"
Step 3: Dynamic Generation + Self-Healing (via QueryGenerator)
  -> query_source = "dynamic_validated" or "dynamic_unvalidated"
Step 4: Neighborhood Query (1-hop from entry nodes)
  -> query_source = "neighborhood"
Step 5: Legacy Namespace Query (direct Neptune query)
  -> query_source = "namespace"
```

#### Cascade Logic
- Each step attempts execution; on failure/empty results, falls to next step
- Steps 1-4 use TraversalEngine for execution
- Step 5 uses direct Neptune queries via _build_namespace_query
- RelayContext: If task has relay_context (from previous agent in chain), extract additional node IDs
- Node deduplication across all steps

#### SchemaValidator Integration
- `_get_default_validator() -> SchemaValidator`
- Used in Step 3 for dynamic query validation/healing

### 6.3 CorpAgent (corp_agent.py)

#### Constructor
- `__init__(self, neptune: NeptuneClient, router: TemplateRouter, engine: TraversalEngine)`

#### Processing Flow (3-step cascade, NO dynamic generation)
```
Step 1: Template Route
Step 2: Comprehensive Template
Step 3: Neighborhood Query
```
- Simpler cascade than FundAgent (no LLM dynamic query generation)
- Same RelayContext handling for cross-domain chains

### 6.4 MacroAgent (macro_agent.py)

#### Constructor
- `__init__(self, neptune: NeptuneClient, router: TemplateRouter, engine: TraversalEngine)`

#### Processing Flow (3-step cascade, same as CorpAgent)
```
Step 1: Template Route
Step 2: Comprehensive Template
Step 3: Neighborhood Query
```

---

## 7. Orchestrator (app/core/orchestrator.py)

### 7.1 Constructor

```python
Orchestrator(
    glossary: GlossaryExpander,
    classifier: IntentClassifier,
    searcher: HybridSearcher,
    resolver: EntryResolver,
    embedding: EmbeddingClient,
    fund_agent: BaseAgent,
    corp_agent: BaseAgent,
    macro_agent: BaseAgent,
    answer_generator: AnswerGenerator | None = None,
    security_filter=None,
    rbac_filter=None,
)
```

### 7.2 Non-Streaming: run(query, persona) -> OrchestratorResult

#### Stage 0: Security Check
- If security_filter exists: check(query)
- If blocked: return immediately with SECURITY_BLOCKED_RESPONSE + security StageEvent

#### Phase 1: _phase1(query, persona) -> Phase1Result
- S0: Security StageEvent (pass, with persona + accessible_domains)
- S1: GlossaryExpander.expand(query) -> StageEvent with original/expanded/synonyms/entities
- S2: EmbeddingClient.embed(expanded.embedding_text) -> StageEvent with model/dimensions/text_length
- S3: IntentClassifier.classify(query, vector) -> StageEvent with intent/confidence/entities/domains/complexity
- S4: HybridSearcher.search(query, vector, intent, expanded) -> StageEvent with strategy/branch/results
- S4.5: EntryResolver.resolve(search_result) -> StageEvent with master_node_ids/entry_count

#### Phase 2: Agent Chain
- `_build_agent_chain(intent, entry_node_ids, master_node_ids) -> list[AgentTask]`
  - Single domain: Map intent domain prefix to AgentType via _DOMAIN_AGENT_MAP
  - Cross domain: Use _CROSS_DOMAIN_CHAINS lookup
    - CROSS_FUND_MACRO -> [MACRO, FUND]
    - CROSS_CORP_MACRO -> [MACRO, CORP]
    - CROSS_FUND_CORP -> [CORP, FUND]
- RBAC 1st defense: filter_agent_chain(persona, chain)
- `_execute_agent_chain(chain) -> list[AgentResult]`
  - Sequential execution with RelayContext passing
  - Previous agent's subgraph node_ids passed as relay_context
  - Early termination on agent error
- Emit "agent" StageEvent with per-agent status/node/edge counts + execution_order
- Emit "traverse" StageEvent with Gremlin query details (template_id, query_source, gremlin snippet)

#### Phase 3: Post-Processing
- `_merge_subgraphs(agent_results)`: Union merge with node_id/edge_id dedup
- RBAC 2nd defense: filter_subgraph(persona, merged)
- `_prune_subgraph(merged, intent, query)`: Relevance-based pruning
- Emit "prune" StageEvent with nodes_before/after, edges_after, limit, pruned flag
- Answer generation (if answer_generator exists):
  - generate(query, merged, intent) -> (answer, sources, claims)
  - Emit "generate" StageEvent with model/complexity/context_nodes/template
- Hallucination validation:
  - HallucinationValidator().validate(answer, merged, query_source, claims)
  - Emit "verify" StageEvent with topo_faithfulness/confidence_label/final_score/claims counts
- Return OrchestratorResult

### 7.3 Streaming: run_stream(query, persona) -> AsyncGenerator[tuple[str, object], None]

#### Event Types
| Event Type | Data Type | Description |
|------------|-----------|-------------|
| "stage" | StageEvent | Pipeline stage progress |
| "agent" | str | Agent name used |
| "answer_chunk" | str | Raw LLM text chunk |
| "done" | dict | Final metadata (sources, subgraph, rbac_scope, hallucination_result) |

#### Flow
- Same pipeline as run() but yields events incrementally
- All pre-answer stage events yielded first
- Agent names yielded as events
- Answer chunks yielded via generate_stream()
- generate/verify StageEvents yielded after streaming completes
- Done event yielded last with serialized sources/subgraph/rbac/hallucination

### 7.4 Subgraph Pruning (module-level functions)

#### _prune_subgraph(subgraph, intent, query) -> tuple[Subgraph, int]

**Intent-Based Node Limits** (_INTENT_NODE_LIMITS):
```
Tier 1 (<=30) - Simple lookups:
  fund_overview: 21, fund_performance: 24, fund_risk: 18, fund_manager: 15,
  fund_comparison: 27, corp_overview: 18, corp_structure: 18, corp_industry: 15,
  cross_fund_corp: 15, cross_fund_macro: 27, macro_rate: 15, macro_event: 15

Tier 2 (31-60) - Multi-property lookups:
  fund_fee: 39, fund_holding: 39, corp_credit: 36, cross_corp_macro: 48, macro_trend: 60

Tier 3 (61+) - Comprehensive analysis:
  corp_financial: 63, macro_rating_status: 63, macro_spread: 63

Default: 50
```

**Hub Node Types** (always prioritized):
- FUND_Product, FUND_ProductFamily, CORP_Company, MACRO_WeeklyReport, MACRO_Sector

**Relevance Scoring** (_score_node_relevance):
```
10,000 - Hub node type match
 5,000 - Intent-priority node type (dynamic, e.g. macro_trend sub-focus)
 1,000 - Entity value match in properties
   100 - Query keyword hit in properties (x N hits)
     1 - Base score
```

**Korean Text Processing**:
- _TRAILING_PARTICLES: 20 Korean particles stripped from query words
- _STOP_WORDS: 28 Korean stop words removed
- _strip_particle(): Longest-match-first particle stripping (min 2 char stem)

**Dynamic Priority Types** (_get_priority_types):
- Only for macro_trend intent
- Sub-focus triggers:
  - 전략/투자전략/캐리 keywords -> MACRO_Strategy
  - 등급/등급변동/신용등급 keywords -> MACRO_RatingChange
  - 수급/순매수/투자자 keywords -> MACRO_InvestorFlow
- Base priority always includes: MACRO_WeeklyReport, MACRO_Trend, MACRO_Indicator

---

## 8. API Layer (app/api/)

### 8.1 Chat API (chat.py)

#### Endpoint
- `POST /v1/chat`
- Response: SSE StreamingResponse (text/event-stream)

#### Request Schema (ChatRequest)
```json
{
  "messages": [{"role": "user", "content": "..."}],
  "persona": "analyst",
  "rag_mode": "graphrag"
}
```

#### Query Extraction
- Iterates messages in reverse, finds last "user" role message content

#### SSE Format
- Each event: `data: {JSON}\n\n`

#### SSE Event Mapping
| Orchestrator Event | SSE Payload |
|-------------------|-------------|
| ("stage", StageEvent) | `{"type":"stage","stage":"...","status":"...","ms":N,"detail":"..."}` |
| ("agent", str) | `{"type":"agent","agent":"...","status":"start"}` then `{"type":"agent","agent":"...","status":"done","ms":0}` |
| ("answer_chunk", str) | `{"type":"answer","content":"..."}` |
| ("done", dict) | `{"type":"done","sources":[...],"subgraph":{...},...}` |

#### Citation Stripping (_CiteStripper)
- Safety-net: strips `<<CITE:...>>` tags from streaming chunks
- Regex: `<<CITE:[^>]*>>`
- feed(chunk) -> cleaned text, flush() -> ""

#### Response Headers
```
Content-Type: text/event-stream
Cache-Control: no-cache
X-Accel-Buffering: no
```

### 8.2 Pipeline API (pipeline.py)

#### Endpoints
- `POST /v1/pipeline/run` - Start data pipeline (202 Accepted, BackgroundTasks)
- `GET /v1/pipeline/status/{pipeline_run_id}` - Poll pipeline status
- `GET /v1/pipeline/documents` - Document statistics (node/edge counts, doc types)

#### Storage
- In-memory dict (_pipeline_runs) for MVP
- Note: Production needs DynamoDB/Redis

### 8.3 Health Check
- `GET /` -> `{"status": "ok"}` (for ALB health check)

---

## 9. Application Startup (app/main.py)

### 9.1 Lifespan Context Manager

#### Startup Sequence
1. Create NeptuneClient, connect()
2. Create Bedrock boto3 client (read_timeout=300, max_attempts=0)
3. Create BedrockClient wrapper
4. Create OpenSearchClient
5. Create EmbeddingClient (with cache_size)
6. Create S3Client
7. Create TemplateRouter
8. Create TraversalEngine(neptune)
9. Create 3 domain agents (FundAgent, CorpAgent, MacroAgent) with shared router + engine
10. Create Orchestrator with all components:
    - GlossaryExpander
    - IntentClassifier(bedrock)
    - HybridSearcher(opensearch)
    - EntryResolver
    - embedding
    - 3 agents
    - AnswerGenerator(bedrock)
    - SecurityFilter
    - RbacFilter

#### Shutdown
- neptune.close()

### 9.2 CORS
- allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]

### 9.3 Router Registration
- chat.router (POST /v1/chat)
- pipeline.router (POST/GET /v1/pipeline/*)

### 9.4 Dependency Injection (dependencies.py)
- `get_neptune(request)`, `get_opensearch(request)`, `get_bedrock(request)`, `get_embedding(request)`, `get_s3(request)`
- All retrieve from request.app.state

---

## 10. Static Data

### 10.1 Securities Glossary (app/data/securities_glossary.json)
- 11 abbreviations (e.g., ETF -> 상장지수펀드, NAV -> 순자산가치)
- 20+ synonym groups covering:
  - rate (금리, 이자율, 기준금리)
  - fee (수수료, 보수, 비용)
  - credit_rating (신용등급, 등급)
  - fund (펀드, 투자신탁)
  - portfolio (포트폴리오, 자산구성)
  - base_rate (기준금리, 정책금리)
  - etc.

### 10.2 Gremlin Template Pool (in template_router.py)
- 25 templates with:
  - Unique ID (e.g., "fund_overview_v1", "corp_credit_v1")
  - Parameterized Gremlin queries with {master_ids} placeholder
  - max_depth (1-3)
  - complexity ("simple" or "complex")
  - target_node_types list
