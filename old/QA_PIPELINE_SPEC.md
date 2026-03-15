# QA Pipeline SPEC - Part 1: Overview & Backend Core

## 1. System Overview

### 1.1 Purpose
증권 온톨로지 기반 GraphRAG QA Pipeline. 사용자의 자연어 질의를 받아 10단계 파이프라인을 실행하고, Neptune 그래프 DB에서 관련 서브그래프를 탐색한 뒤 LLM으로 답변을 생성하여 SSE 스트리밍으로 반환한다.

### 1.2 Architecture

```
User -> Next.js Frontend(:3000) -> FastAPI Backend(:8000)
                                       |
                         +--------------+--------------+
                         |              |              |
                    Neptune(8182)  AOSS(443)    Bedrock(LLM)
                    (Gremlin)     (Vector)     (Claude/Titan)
```

### 1.3 Tech Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Frontend | Next.js, React, Cytoscape.js, Vercel AI SDK | Next 15, React 19, ai ^4.0 |
| Backend | FastAPI, Pydantic v2, Python | 3.12+ |
| Graph DB | Amazon Neptune Serverless | Gremlin |
| Vector Search | Amazon OpenSearch Serverless (AOSS) | Nori + k-NN (HNSW/Faiss) |
| LLM | Amazon Bedrock | Claude Opus/Sonnet, Titan Embed v2 |
| Infra | AWS CDK v2, EKS 1.33, ALB Ingress | - |

### 1.4 QA Pipeline 10-Stage Flow

```
Stage 0: Security Filter (injection detection, RBAC check)
Stage 1: Glossary Expander (abbreviation/synonym expansion)
Stage 2: Embedding (Titan Embed v2, 1024-D vector)
Stage 3: Intent Classifier (3-Tier: keyword -> disambiguation -> LLM)
Stage 4: Hybrid Searcher (Branch A/B/C: entity/topic/kNN)
Stage 4.5: Entry Resolver (master node dedup)
Stage 5: Agent Chain (FUND/CORP/MACRO domain agents)
Stage 6: Traverse (Gremlin template execution on Neptune)
Stage 7: Prune (relevance-based subgraph pruning)
Stage 8: Generate (LLM answer with citations)
Stage 9: Verify (3-layer hallucination validation)
```

---

## 2. Configuration (app/config.py)

### 2.1 Settings Class
- Base: `pydantic_settings.BaseSettings`
- env_prefix: `""` (환경변수명 그대로 사용)

### 2.2 Required Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| neptune_endpoint | str | "localhost" | Neptune endpoint URL |
| neptune_port | int | 8182 | Neptune Gremlin port |
| opensearch_endpoint | str | - | AOSS endpoint URL |
| opensearch_index | str | "securities-vectors" | Vector index name |
| opensearch_region | str | "us-west-2" | AOSS region |
| bedrock_region | str | "us-west-2" | Bedrock region |
| bedrock_opus_model_id | str | "us.anthropic.claude-opus-4-6-v1" | Opus model ID |
| bedrock_sonnet_model_id | str | "us.anthropic.claude-sonnet-4-6" | Sonnet model ID |
| bedrock_embedding_model_id | str | "amazon.titan-embed-text-v2:0" | Embedding model ID |
| documents_bucket | str | - | S3 source documents bucket |
| parsed_bucket | str | - | S3 parsed data bucket |
| classification_confidence_threshold | float | 0.7 | Pipeline classification threshold |
| quality_retry_max | int | 2 | Pipeline quality retry limit |
| neptune_max_batch_count | int | 50 | Neptune batch size |
| neptune_max_batch_bytes | int | 1000000 | Neptune batch bytes (1MB) |
| embedding_cache_size | int | 256 | LRU cache for embeddings |
| vector_dimension | int | 1024 | Embedding vector dimension |
| vector_search_top_k | int | 5 | Top-K vector search results |
| rrf_pool_size | int | 50 | RRF candidate pool |
| rrf_k | int | 60 | RRF fusion parameter |
| entity_resolve_k | int | 3 | Entity resolution top-K |
| intent_confidence_threshold | float | 0.5 | Intent classification threshold |
| log_level | str | "INFO" | Logging level |

---

## 3. Data Models (app/models/)

### 3.1 T-Box Ontology (tbox.py)

#### NodeType (Enum, 30 types)
- FUND domain (14): FUND_Product, FUND_Class, FUND_Fee, FUND_Risk, FUND_Benchmark, FUND_Strategy, FUND_Holding, FUND_Performance, FUND_Manager, FUND_Classification, FUND_CostProjection, FUND_RiskFactor, FUND_HedgePolicy, FUND_ProductFamily
- CORP domain (7): CORP_Company, CORP_Industry, CORP_CreditRating, CORP_CreditChange, CORP_FinancialMetric, CORP_Subsidiary, CORP_OperationalMetric
- MACRO domain (9): MACRO_WeeklyReport, MACRO_Indicator, MACRO_Trend, MACRO_Event, MACRO_CreditSpread, MACRO_Sector, MACRO_RatingChange, MACRO_InvestorFlow, MACRO_Strategy

#### EdgeType (Enum, 34 types)
- FUND edges (13): HAS_CLASS, HAS_FEE, HAS_RISK, HAS_BENCHMARK, FOLLOWS_STRATEGY, HAS_HOLDING, HAS_PERFORMANCE, MANAGED_BY, HAS_CLASSIFICATION, HAS_COST_PROJECTION, HAS_RISK_FACTOR, HAS_HEDGE_POLICY, BELONGS_TO_FAMILY
- CORP edges (7): OPERATES_IN, HAS_CREDIT_RATING, HAS_CREDIT_CHANGE, HAS_FINANCIAL_METRIC, HAS_SUBSIDIARY, HAS_OPERATIONAL_METRIC, SUBSIDIARY_HELD_BY
- MACRO edges (8): REPORTS_INDICATOR, HAS_TREND, HAS_EVENT, HAS_CREDIT_SPREAD, COVERS_SECTOR, HAS_RATING_CHANGE, HAS_INVESTOR_FLOW, HAS_STRATEGY
- Cross-domain edges (6): REFERS_TO, MENTIONS, MAPPED_TO, CORRESPONDS_TO, IMPACTS, (SUBSIDIARY_HELD_BY also cross)

#### EDGE_DEFINITIONS
- Dict[EdgeType, tuple[NodeType, NodeType]] mapping source->target for each edge type

#### NODE_REQUIRED_PROPERTIES
- Dict[NodeType, list[str]] required property names per node type

### 3.2 Intent Models (intent.py)

#### IntentType (Enum, 20 types)
```
FUND_OVERVIEW, FUND_PERFORMANCE, FUND_FEE, FUND_HOLDING, FUND_RISK,
FUND_MANAGER, FUND_COMPARISON,
CORP_OVERVIEW, CORP_CREDIT, CORP_FINANCIAL, CORP_STRUCTURE, CORP_INDUSTRY,
MACRO_RATE, MACRO_SPREAD, MACRO_TREND, MACRO_EVENT, MACRO_RATING_STATUS,
CROSS_FUND_MACRO, CROSS_CORP_MACRO, CROSS_FUND_CORP
```

#### EntityType (Enum)
- FUND_NAME, COMPANY_NAME, INDICATOR

#### Entity
- Fields: name (str), type (EntityType), value (str), confidence (float)

#### Intent
- Fields: type (IntentType), confidence (float), domains (list[str]), entities (list[Entity]), complexity (str: "simple"|"complex"), is_cross_domain (bool)

#### Constants
- INTENT_DOMAIN_MAP: IntentType -> list of domain prefixes
- DOMAIN_NODE_TYPES: domain prefix -> list of node type strings

### 3.3 Query Models (query.py)

#### ExpandedQuery
- Fields: original (str), expanded (str), synonyms_applied (list[dict]), embedding_text (str), bm25_synonyms (list[str])

#### SearchBranch (Enum)
- A (entity-resolved), B (topic RRF), C (pure kNN)

#### EntryNode
- Fields: node_id (str), node_type (str), node_label (str), score (float), text_content (str), document_id (str), master_node_id (str)

#### SearchResult
- Fields: entry_nodes (list[EntryNode]), master_node_ids (list[str]), branch (SearchBranch), branch_reason (str), search_meta (dict)

### 3.4 Agent Models (agent.py)

#### AgentType (Enum)
- FUND, CORP, MACRO

#### RelayContext
- Fields: passed_node_ids (list[str]), reasoning (str), source_agent (str)

#### AgentTask
- Fields: agent_type (AgentType), intent (Intent), entry_node_ids (list[str]), master_node_ids (list[str]), relay_context (RelayContext | None)

#### GremlinQueryInfo
- Fields: template_id (str), query_source (str), gremlin_query (str), entry_node_ids (list[str])

#### AgentResult
- Fields: agent_type (AgentType), subgraph (Subgraph), gremlin_queries (list[GremlinQueryInfo]), traversal_events (list[TraversalEvent]), error (str | None)

### 3.5 Traversal Models (traversal.py)

#### SubgraphNode
- Fields: node_id (str), node_type (str), properties (dict)

#### SubgraphEdge
- Fields: edge_id (str), edge_type (str), source_node_id (str), target_node_id (str), properties (dict)

#### Subgraph
- Fields: nodes (list[SubgraphNode]), edges (list[SubgraphEdge])
- Default: empty lists

#### TraversalEvent
- Fields: timestamp (str), agent_type (str), event_type (str), detail (str), duration_ms (int)

### 3.6 Response Models (response.py)

#### StageEvent
- Fields: stage (str), status (str), ms (int), detail (str | None)

#### SourceReference
- Fields: node_id (str), node_type (str), text (str), page (str | None), confidence (float | None)

#### OrchestratorResult
- Fields: answer (str), sources (list[SourceReference]), subgraph (Subgraph), stage_events (list[StageEvent]), traversal_events (list[TraversalEvent]), agents_used (list[str]), rbac_scope (RbacScope | None), hallucination_result (HallucinationResult | None)

### 3.7 Security Models (security.py)

#### BlockedReason (Enum)
- GREMLIN_INJECTION, PROMPT_INJECTION, INPUT_TOO_LONG, INVALID_INPUT

#### SecurityCheckResult
- Fields: passed (bool), blocked_reason (BlockedReason | None), detail (str | None)

#### RbacScope
- Fields: accessible_node_types (list[str]), accessible_domains (list[str]), can_view_trace (bool), can_view_sources (bool)

#### Persona (Enum)
- ANALYST, INVESTOR, COMPLIANCE, PRESENTER

### 3.8 Template Models (template.py)

#### GremlinTemplate
- Fields: id (str), description (str), intent_type (str), gremlin (str), params (list[str]), max_depth (int), complexity (str), target_node_types (list[str])

#### TemplateExecution
- Fields: template_id (str), gremlin_query (str), params (dict), max_depth (int), entry_node_ids (list[str])

#### ValidationResult
- Fields: valid (bool), violations (list[SchemaViolation]), validated_query (str)

#### SchemaViolation
- Fields: violation_type (ViolationType enum), detail (str), suggestion (str)

#### ViolationType (Enum)
- INVALID_NODE_LABEL, INVALID_EDGE_TYPE, NAMESPACE_VIOLATION, INVALID_NODE_ID_FORMAT, IMPLICIT_STEP_FORMAT

### 3.9 Validation Models (validation.py)

#### VerifiedClaim
- Fields: claim_text (str), source_node_id (str), source_text (str), verified (bool)

#### HallucinationResult
- Fields: query_source (str), source_penalty (float), verified_claims (list[VerifiedClaim]), unverified_claims (list[VerifiedClaim]), source_coverage (float), topo_faithfulness (float), connected_pairs (int), total_pairs (int), final_score (float), passed (bool), confidence_label (str)

---

## 4. Infrastructure Clients (app/clients/)

### 4.1 BedrockClient (bedrock_client.py)

#### Constructor
- `__init__(self, boto_client, region: str)`

#### Methods
- `invoke_with_retry(model_id, messages, system, max_tokens, temperature) -> dict`
  - Exponential backoff: delays [0.1, 0.2, 0.4]s
  - Catches: ThrottlingException, TooManyRequestsException
  - Returns Bedrock converse API response

- `invoke_stream_with_retry(model_id, messages, system, max_tokens, temperature) -> AsyncGenerator`
  - Same retry logic, returns streaming response chunks

### 4.2 EmbeddingClient (embedding_client.py)

#### Constructor
- `__init__(self, boto_client, cache_size: int = 256)`

#### Methods
- `embed(text: str) -> list[float]`
  - Model: amazon.titan-embed-text-v2:0
  - Output: 1024-dimensional float vector
  - LRU cache with configurable size

### 4.3 NeptuneClient (neptune_client.py)

#### Constructor
- `__init__(self, endpoint: str, port: int, region: str)`

#### Methods
- `connect()` - Establish connection with IAM SigV4 auth
- `close()` - Cleanup connection
- `execute(gremlin_query: str) -> list` - Execute single Gremlin query (HTTPS, 30s timeout)
- `execute_batch(queries: list[str]) -> list[list]` - Concurrent query execution
- `ping() -> bool` - Health check

#### GraphSON v3 Handling
- Unwraps g:Path, g:Map, g:List, g:Int64, g:Double types
- Handles IN/OUT edge direction references

### 4.4 OpenSearchClient (opensearch_client.py)

#### Constructor
- `__init__(self, endpoint: str, region: str)`
- IAM auth with AOSS

#### Methods
- `ensure_index(index_name, dimension=1024)` - Create index with Nori analyzer + k-NN mapping
- `bulk_index(index_name, documents)` - Bulk document indexing
- `search_knn(index_name, vector, k, filter) -> list[dict]` - k-NN vector search (L2, HNSW/Faiss)
- `search_text(index_name, query, size, filter) -> list[dict]` - BM25 full-text with Nori
- `search_by_entity_name(index_name, entity_name, size, filter) -> list[dict]` - Keyword + phrase-prefix
- `search_text_with_synonyms(index_name, query, synonyms, size) -> list[dict]` - BM25 with synonym boosting
- `reciprocal_rank_fusion(result_lists, k_rrf=60) -> list[dict]` - RRF score fusion

### 4.5 S3Client (s3_client.py)

#### Constructor
- `__init__(self, boto_client)`

#### Methods
- `read_json(bucket, key) -> dict | None`
- `write_json(bucket, key, data)`
- `read_bytes(bucket, key) -> bytes | None`
- `write_bytes(bucket, key, data)`
- `read_text(bucket, key) -> str | None`
- `write_text(bucket, key, data)`

---

## 5. Core QA Pipeline Components (app/core/)

### 5.1 SecurityFilter (security_filter.py)

#### Purpose
Context-aware 5-tier injection detection + input validation

#### Method
- `check(query: str) -> SecurityCheckResult`

#### Validation Tiers
1. **Empty input check**: blank/whitespace -> INVALID_INPUT
2. **Length check**: > 2000 chars -> INPUT_TOO_LONG
3. **Gremlin injection**:
   - Tier 1: Root patterns `g.V()`, `g.E()` -> immediate block
   - Tier 2: Dangerous patterns (drop, addV, addE, property, sideEffect, bothE, outE, inE) + context markers (g., .by, .has, .values, .valueMap, .path, .select) -> block only when BOTH present
4. **Prompt injection**: ignore/forget instructions, system role override, DAN mode, Korean role-switching patterns
5. **SQL injection**: DROP/DELETE/INSERT/UPDATE/ALTER, UNION SELECT

#### Constant
- `SECURITY_BLOCKED_RESPONSE`: Fixed Korean blocked message string

### 5.2 GlossaryExpander (glossary_expander.py)

#### Purpose
Securities domain abbreviation/synonym expansion for improved recall

#### Data Source
- `app/data/securities_glossary.json` (11 abbreviations, 20+ synonyms)

#### Method
- `expand(query: str) -> ExpandedQuery`

#### Logic
1. **Abbreviation substitution**: e.g., "ETF" -> "상장지수펀드"
2. **Synonym collection**: Collects related terms for BM25 and embedding
3. **Embedding text**: Capped at 3x original query length
4. **Output**: ExpandedQuery with original, expanded, synonyms_applied, embedding_text, bm25_synonyms

### 5.3 IntentClassifier (intent_classifier.py)

#### Constructor
- `__init__(self, bedrock: BedrockClient)`

#### Method
- `classify(query: str, vector: list[float]) -> Intent`

#### 3-Tier Classification Logic

**Tier 1 - Keyword Match**:
- KEYWORD_MAP: 20 intent types with Korean keyword lists
- Scoring: count keyword hits per intent type
- Pass if top score >= intent_confidence_threshold (0.5)

**Tier 1.5 - Disambiguation**:
- 8 specificity-first rules for ambiguous matches
- First-match-wins strategy
- Examples: "수수료" + "비교" -> FUND_COMPARISON, "등급" + sector context -> CORP_CREDIT

**Tier 2 - Cross-Domain Detection**:
- Checks if 2+ unique domain prefixes matched
- CROSS_DOMAIN_RULES: FUND_+MACRO_ -> CROSS_FUND_MACRO, CORP_+MACRO_ -> CROSS_CORP_MACRO, FUND_+CORP_ -> CROSS_FUND_CORP

**Tier 3 - LLM Fallback**:
- Uses Bedrock Claude Sonnet
- Returns structured LLMIntentResponse (Pydantic)
- 3-level confidence + fuzzy intent matching
- Fallback to FUND_OVERVIEW if LLM fails

#### Entity Extraction
- `_extract_entities(query) -> list[Entity]`
- Regex patterns for fund names (한글+영문 fund suffixes)
- Company name patterns with Korean particle stripping
- Indicator patterns (기준금리, 신용스프레드, etc.)

### 5.4 HybridSearcher (hybrid_searcher.py)

#### Constructor
- `__init__(self, opensearch: OpenSearchClient)`

#### Method
- `search(query: str, vector: list[float], intent: Intent, expanded: ExpandedQuery) -> SearchResult`

#### Branch Routing Logic

**Branch A (Entity-Resolved)**: When intent has entities (fund_name or company_name)
- search_by_entity_name restricted to specific doc_ids
- Entity results placed at front of results list
- Falls through to Branch B/C if no entity results

**Branch B (Topic RRF)**: When intent has no entities but valid BM25 keywords
- Intent-driven node type filtering
- BM25 search (Nori tokenized) + k-NN search
- RRF fusion (k_rrf=60) to merge results
- Stop words filtering (88 Korean particles removed)

**Branch C (Pure k-NN Fallback)**: When no keywords pass stop-word filter
- Pure vector similarity search
- Top-K results (default 5)

#### Output
- SearchResult with entry_nodes, branch, branch_reason, search_meta

### 5.5 EntryResolver (entry_resolver.py)

#### Method
- `resolve(search_result: SearchResult) -> SearchResult`

#### Logic
- Converts entry nodes to master_node_ids
- Uses master_node_id field if present, else falls back to node_id
- Deduplicates master IDs
- Returns updated SearchResult with populated master_node_ids

### 5.6 TemplateRouter (template_router.py)

#### Method
- `route(intent: Intent, entry_node_ids: list[str], master_node_ids: list[str]) -> list[TemplateExecution]`

#### Template Pool
- 25 Gremlin templates total:
  - 7 FUND templates (overview, performance, fee, holding, risk, manager, comparison)
  - 5 CORP templates (overview, credit, financial, structure, industry)
  - 5 MACRO templates (rate, spread, trend, event, rating_status)
  - 3 Cross-domain templates (fund_macro, corp_macro, fund_corp)
  - 5 Fallback templates (comprehensive, neighborhood)
- INTENT_TO_TEMPLATE mapping: IntentType -> template ID

#### Special Fallback Routes
- `_route_rating_status_scan()`: macro_rating_status -> scan MACRO_WeeklyReport.limit(1)
- `_route_spread_scan()`: macro_spread -> scan all MACRO_Sector
- `_route_trend_via_report()`: macro_trend -> via MACRO_WeeklyReport
- `_route_industry_scan()`: corp_industry -> scan from entry nodes

#### Parameter Handling
- `{master_ids}` placeholder replaced with actual node IDs
- `escape_gremlin_param()` for injection protection

### 5.7 QueryGenerator (query_generator.py)

#### Constructor
- `__init__(self, bedrock: BedrockClient, schema_validator: SchemaValidator)`

#### Methods
- `generate(intent, entry_node_ids, tbox_context) -> str` - Single LLM Gremlin generation
- `generate_with_healing(intent, entry_node_ids, tbox_context, max_retries=2) -> tuple[str, str]`
  - Returns (gremlin_query, query_source)
  - query_source: "dynamic_validated" or "dynamic_unvalidated"

#### Self-Healing Loop
1. Generate Gremlin via LLM with T-Box context
2. Validate with SchemaValidator
3. If violations: inject violation feedback into next prompt
4. Retry up to max_retries times
5. If all retries fail: return last query as "dynamic_unvalidated"

#### Prompt Construction
- T-Box context: EDGE_DEFINITIONS, DOMAIN_NODE_TYPES
- Entry node bindings with escaped parameters
- Explicit Step format enforcement (outE().inV() not out())

### 5.8 SchemaValidator (schema_validator.py)

#### Method
- `validate(gremlin_query: str) -> ValidationResult`

#### 5 Validation Rules
1. **R1 - Node Labels**: hasLabel() values must match NodeType enum
2. **R2 - Edge Directions**: outE/inE/bothE types must match EdgeType enum
3. **R3 - Namespace Isolation**: No cross-namespace references (FUND_/CORP_/MACRO_) except via bridge edges
4. **R4 - Node ID Format**: NodeType#suffix pattern validation
5. **R5 - Step Format**: Explicit outE/inE not shorthand out/in/both

### 5.9 TraversalEngine (traversal_engine.py)

#### Constructor
- `__init__(self, neptune: NeptuneClient)`

#### Method
- `traverse(executions: list[TemplateExecution]) -> TraversalResult`

#### TraversalResult
- nodes: list[SubgraphNode]
- edges: list[SubgraphEdge]
- events: list[TraversalEvent]

#### Logic
- Executes each TemplateExecution's Gremlin query on Neptune
- Parses elementMap() path responses from GraphSON v3
- Deduplicates nodes by node_id, edges by edge_id
- Handles Neptune IN/OUT edge direction references
- Error tracking with TraversalEvent logging per query

### 5.10 AnswerGenerator (answer_generator.py)

#### Constructor
- `__init__(self, bedrock: BedrockClient)`

#### Methods
- `generate(query, subgraph, intent) -> tuple[str, list[SourceReference], list[VerifiedClaim]]`
- `generate_stream(query, subgraph, intent) -> AsyncGenerator[str, None]`
- `_parse_response(text, subgraph) -> tuple[str, list[SourceReference], list[VerifiedClaim]]`

#### System Prompt
- 14 strict rules for evidence-based Korean answers
- Must cite sources from subgraph data
- Dual citation modes: inline `<<CITE:node_id>>` tags + JSON citation blocks

#### Property Filtering (_trim_for_llm)
- Whitelist of 57 properties across FUND_, CORP_, MACRO_ node types
- Standard truncation: 500 chars
- Extended truncation: 1500 chars for content-heavy properties
- Filters subgraph to only LLM-relevant fields

### 5.11 HallucinationValidator (hallucination_validator.py)

#### Method
- `validate(answer_text, subgraph, query_source, claims) -> HallucinationResult`

#### 3-Layer Validation

**Layer 1 - Source Penalty**:
- template: 0.0 penalty
- dynamic_validated: 0.0 penalty
- dynamic_unvalidated: 0.30 penalty
- comprehensive/neighborhood: 0.10 penalty

**Layer 2 - Claim Coverage**:
- Ratio of verified claims to total claims
- Claims matched against subgraph node properties

**Layer 3 - Topological Faithfulness** (_check_topo_faithfulness):
- Verifies claim node pairs are connected in subgraph
- Checks edge connectivity between cited nodes

**Final Score**:
- `final_score = 0.3 * source_score + 0.3 * coverage + 0.4 * topo_faithfulness`
- Pass threshold: >= 0.90
- Confidence labels: "high" (>=0.95), "medium" (>=0.85), "low" (<0.85)

### 5.12 RbacFilter (rbac_filter.py)

#### Methods
- `get_scope(persona: str) -> RbacScope`
- `filter_agent_chain(persona, chain: list[AgentTask]) -> list[AgentTask]` (Phase 2 defense)
- `filter_subgraph(persona, subgraph: Subgraph) -> Subgraph` (Phase 3 defense)

#### Persona Permissions

| Persona | Domains | Node Types | can_view_trace | can_view_sources |
|---------|---------|------------|----------------|-----------------|
| analyst | FUND_, CORP_, MACRO_ | All 23 | true | true |
| investor | FUND_, MACRO_ | 17 types | true | true |
| compliance | FUND_, CORP_, MACRO_ | All 23 | true | true |
| presenter | FUND_, CORP_, MACRO_ | All 23 | false | false |

#### Dual Defense
1. **Agent Chain Filter**: Removes AgentTasks whose domain is inaccessible (e.g., investor cannot access CORP agent)
2. **Subgraph Filter**: Removes nodes whose node_type is not in accessible_node_types

### 5.13 SubgraphPruner (subgraph_pruner.py)

#### Method
- `prune(subgraph: Subgraph, entry_node_ids: list[str]) -> Subgraph`

#### Logic
- MAX_NODES = 80
- BFS-based connectivity-preserving pruning
- Seed selection: entry nodes -> master type nodes -> hub nodes
- Node scoring: type bonus (hub=0.5) + edge count + property count
- Preserves only edges where both endpoints survived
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
# QA Pipeline SPEC - Part 3: Frontend

## 11. Frontend Architecture

### 11.1 Tech Stack
- Next.js 15 (App Router, standalone output)
- React 19
- TypeScript (strict mode, ES2017 target)
- Tailwind CSS 3.4 (tailwindcss-animate, @tailwindcss/typography plugins)
- @ai-sdk/react ^1.0.0 (useChat hook)
- ai ^4.0.0 (AI SDK core)
- Cytoscape.js ^3.33.1 + cytoscape-fcose ^2.2.0
- react-markdown ^10.1.0
- lucide-react ^0.400.0

### 11.2 Path Alias
- `@/*` -> project root (tsconfig.json)

### 11.3 Module Declarations (types/modules.d.ts)
- `react-cytoscapejs`, `cytoscape-fcose`

---

## 12. Frontend Types (lib/types.ts)

### 12.1 Graph Types
```typescript
SubgraphNode { node_id: string, node_type: string, properties?: Record<string, unknown> }
SubgraphEdge { edge_id: string, edge_type: string, source_node_id: string, target_node_id: string }
```

### 12.2 Pipeline Types
```typescript
StageEvent { stage: string, status: string, ms: number, detail?: string }
```

### 12.3 RBAC Types
```typescript
RbacScope {
  accessible_node_types: string[],
  accessible_domains: string[],
  can_view_trace: boolean,
  can_view_sources: boolean
}
```

### 12.4 Hallucination Types
```typescript
ConfidenceLabel = 'high' | 'medium' | 'low'
HallucinationResult { confidence_label: ConfidenceLabel, final_score: number }
```

### 12.5 Source Types
```typescript
SourceReference { node_id: string, node_type: string, node_label: string, text: string }
```

### 12.6 Scenario Types
```typescript
ScenarioCategory = 'fund' | 'corp' | 'macro' | 'cross_domain' | 'security'
Scenario { id: string, persona: string, category: ScenarioCategory, query: string, label: string }
PersonaId = 'analyst' | 'investor' | 'compliance' | 'presenter'
```

### 12.7 Animation Types
```typescript
TraversalEvent {
  event_type: 'node_activated' | 'edge_traversed' | 'constraint_blocked' |
              'constraint_opened' | 'merge_node_added' | 'traversal_complete',
  detail: { node_id?: string, edge_id?: string, hop?: number },
  delay_ms: number
}
AnimationStatus = 'idle' | 'playing' | 'paused' | 'complete'
```

### 12.8 Message Annotation
```typescript
MessageAnnotation {
  sources?: SourceReference[],
  subgraph?: { nodes: SubgraphNode[], edges: SubgraphEdge[] },
  rbac_scope?: RbacScope,
  hallucination_result?: HallucinationResult
}
```

---

## 13. State Management (lib/context.tsx)

### 13.1 AppContext (React Context)

#### State Variables
| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| persona | string | "analyst" | Current persona |
| scenarioId | string \| undefined | undefined | Active scenario ID |
| activeSubgraph | Subgraph | {nodes:[], edges:[]} | Current graph data |
| activeTraversalEvents | unknown[] | [] | Animation events |
| pipelineStages | StageEvent[] | [] | Pipeline execution stages |
| rbacScope | RbacScope \| null | null | User access permissions |
| rightPanelTab | 'graph' \| 'pipeline' | 'graph' | Right panel active tab |

#### Setters
- setPersona, setScenarioId, setActiveSubgraph, setActiveTraversalEvents, setPipelineStages, setRbacScope, setRightPanelTab

#### Behavior
- Persona change resets ALL data (subgraph, stages, rbac, tab -> 'graph')

#### Provider
- `AppProvider` component wrapping children
- `useAppContext()` hook for consuming

---

## 14. API Route (app/api/chat/route.ts)

### 14.1 Backend Bridge

#### Endpoint
- `POST /api/chat`

#### Request Body
```json
{ "messages": [...], "persona": "analyst" }
```

#### Backend Call
- `POST ${BACKEND_URL}/v1/chat` with body: `{ messages, persona, rag_mode: 'graphrag' }`
- BACKEND_URL from env var (default: "http://localhost:8000")

### 14.2 SSE Transformation (Backend -> Vercel AI SDK format)

| Backend SSE Event | AI SDK Wire Format | Description |
|-------------------|-------------------|-------------|
| `{"type":"answer","content":"text"}` | `0:"text"\n` | Text stream token |
| `{"type":"stage",...}` | `2:[{stage, status, ms, detail}]\n` | Data annotation (accumulated) |
| `{"type":"done","sources":...,"subgraph":...}` | `8:[{sources, subgraph, rbac_scope, hallucination_result}]\n` | Message annotation (final metadata) |

### 14.3 Error Handling
- Backend unreachable: Returns error stream with message
- Backend non-200: Returns error stream with status code and response text

---

## 15. Layout (components/layout/DualPanelLayout.tsx)

### 15.1 Props
```typescript
{ header: ReactNode, leftPanel: ReactNode, rightPanel: ReactNode, footer: ReactNode }
```

### 15.2 Structure
- Header: top bar with border-bottom
- Main: flex row
  - Left panel: 45% width (chat)
  - Right panel: 55% width (graph/pipeline)
  - Responsive: right panel hidden on small screens (max-lg:hidden)
- Footer: bottom bar with border-top

---

## 16. Chat Components (components/chat/)

### 16.1 ChatPanel.tsx

#### Uses
- `useChat` from `@ai-sdk/react` with endpoint `/api/chat`
- Passes `{ persona }` in request body

#### Key Logic
1. Auto-resets messages on persona change
2. Auto-sends scenario query when scenarioId is set (via append())
3. Pipeline extraction: Finds latest "security" stage event index to isolate current query's pipeline stages
4. Message annotation extraction: Gets last assistant message's annotation with sources/subgraph/rbac/hallucination
5. Updates context: setActiveSubgraph, setPipelineStages, setRbacScope when new data arrives
6. Auto-switches right panel to 'pipeline' when pipeline stages arrive
7. Auto-scrolls to bottom on new messages

#### Children
- List of ChatMessage components (scrollable)
- ChatInput at bottom
- Error display: red border error message box

### 16.2 ChatInput.tsx

#### Props
```typescript
{ onSend: (message: string) => void, isLoading: boolean }
```

#### Behavior
- Textarea input
- Enter to send (Shift+Enter for newline)
- Disabled while isLoading
- Trimmed input validation (no empty sends)

### 16.3 ChatMessage.tsx

#### Props
```typescript
{ role: 'user' | 'assistant', content: string, annotation?: MessageAnnotation }
```

#### Rendering
- **User**: White bubble, right-aligned
- **Assistant**: Gray bubble, left-aligned
  - MarkdownContent for text rendering
  - Hallucination confidence badge (if hallucination_result exists):
    - high: green badge
    - medium: yellow badge
    - low: red badge
    - Shows final_score percentage
  - MessageTrace component (if sources exist)
  - Citation click highlighting across sources

### 16.4 MarkdownContent.tsx

#### Props
```typescript
{ content: string, onCitationClick?: (articleRef: string) => void, className?: string }
```

#### Pre-processing
1. Strip `<<CITE:...>>` tags (regex)
2. Strip JSON citation blocks
3. Convert `[출처: ...]` tags to clickable citation links (`#cite:...`)

#### Rendering
- react-markdown with GitHub-flavored markdown
- Tables get horizontal scroll wrapper
- Citation links (`#cite:` hash) become styled buttons calling onCitationClick

### 16.5 MessageTrace.tsx

#### Props
```typescript
{
  sources: SourceReference[],
  rbacScope?: RbacScope | null,
  highlightedSource?: string | null,
  onHighlightClear?: () => void
}
```

#### Behavior
- RBAC check: Hidden entirely if rbacScope.can_view_sources === false
- Expandable/collapsible source list
- Each source shows: node_type badge, node_label, text content
- Text content: If valid JSON, renders as key-value badge pairs; else plain text
- Highlighted source auto-scrolls into view
- Highlight auto-clears after 3 seconds

---

## 17. Control Components (components/controls/)

### 17.1 PersonaSwitcher.tsx

#### Uses Context
- persona, setPersona from useAppContext()

#### Rendering
- 4 buttons: analyst, investor, compliance, presenter
- Active: primary color styling
- Inactive: secondary/outline styling

### 17.2 ScenarioPresets.tsx

#### Uses Context
- persona, setPersona, setScenarioId from useAppContext()

#### Data Source
- 21 scenarios from lib/scenarios.ts across 5 categories

#### Persona Filtering (PERSONA_HIDDEN_CATS)
- investor: hides corp, cross_domain categories
- compliance: hides fund category

#### Two-Level UI
1. **Level 1**: Category chips (fund/corp/macro/cross_domain/security) with counts
2. **Level 2**: Individual scenario chips (shown when category expanded)

#### Category Colors
- fund: blue, corp: amber, macro: emerald, cross_domain: violet, security: red

#### Auto-Persona
- Clicking a scenario auto-switches persona to SCENARIO_PERSONA_MAP[scenario.id] if different

---

## 18. Graph Components (components/graph/)

### 18.1 GraphPanel.tsx

#### Uses Context
- activeSubgraph, pipelineStages, rbacScope, rightPanelTab, setRightPanelTab

#### Tab System
- Tab "Knowledge Graph": visible always
- Tab "Pipeline Explorer": visible only if rbacScope?.can_view_trace !== false

#### Graph Tab Content
- If subgraph has elements: GraphVisualizer (dynamic import, CSR only)
- If empty: GraphPlaceholder
- If animation events exist: AnimationController overlay

#### Pipeline Tab Content
- PipelineExplorer component with pipelineStages

#### Key Logic
- Uses toCytoscapeElements() to convert subgraph to Cytoscape format
- Uses generateAnimationEvents() to create animation events from subgraph
- Remounts graph (key change) when subgraph changes

### 18.2 GraphVisualizer.tsx

#### Props
```typescript
{ elements: CytoscapeElement[], appliedEvents: TraversalEvent[] }
```

#### Cytoscape Setup
- Layout: fcose (force-directed), padding 30, no animation during layout
- Stylesheet: buildCytoscapeStylesheet()
- User zoom/pan enabled
- Node locks after layout completes

#### Animation Classes Applied
| Event Type | CSS Class | Visual Effect |
|------------|-----------|---------------|
| node_activated | glow | Yellow border + overlay |
| constraint_blocked | shake | Red border |
| edge_traversed | highlight | Yellow, thicker line |
| merge_node_added | merge-fade | Green border |

#### Event Application Logic
- Watches appliedEvents array
- Applies CSS classes to matching nodes/edges by ID
- Classes defined in cytoscape-stylesheet.ts

### 18.3 cytoscape-stylesheet.ts

#### Function
- `buildCytoscapeStylesheet() -> CytoscapeStyleEntry[]`

#### Base Styles
- Node: 40x40, gray background, center label (truncated), ellipse shape
- Edge: 1px, gray, bezier curve, triangle target arrow

#### Per-Type Styling (23 node types)
- Each NodeType gets unique color + shape from graph-styles.ts NODE_STYLES
- Master nodes (FUND_Product, CORP_Company, MACRO_Indicator): 50x50 size
- Non-master nodes: 35x35 size

#### Bridge Edge Styling
- Edge types: REFERS_TO, IMPACTS, MENTIONS, CORRESPONDS_TO, MAPPED_TO
- Style: dashed line, gray color

#### Animation Classes
```css
.glow { border-color: gold, border-width: 4, overlay-color: gold, overlay-opacity: 0.15 }
.shake { border-color: red, border-width: 3, overlay-color: red, overlay-opacity: 0.1 }
.highlight { line-color: gold, width: 3, target-arrow-color: gold }
.merge-fade { border-color: limegreen, border-width: 3, overlay-color: green, overlay-opacity: 0.1 }
```

### 18.4 AnimationController.tsx

#### Props
```typescript
{
  status: AnimationStatus,
  currentHop: number,
  totalHops: number,
  speed: number,
  onPlay: () => void,
  onPause: () => void,
  onNextStep: () => void,
  onReset: () => void,
  onSpeedChange: (speed: number) => void
}
```

#### Controls
- Play/Pause toggle button
- Next Step button (advance one event)
- Reset button
- Speed cycle button: 0.5x -> 1x -> 2x (cycles)
- Display: "currentHop / totalHops" counter, status label

### 18.5 GraphPlaceholder.tsx
- Static placeholder when no graph data
- Shows emoji + instructional Korean text

### 18.6 DefaultOverview.tsx
- Shows when no stage selected in pipeline explorer
- Displays ontology statistics:
  - 1089 nodes, 1104 edges, 30 node types, 34 edge types
  - Cross-domain bridge visualization
  - Domain breakdown with node type counts
  - Edge groups by domain
  - Infrastructure summary (Neptune + OpenSearch + Titan + Claude)

### 18.7 PipelineExplorer.tsx
#### Props
```typescript
{ stages: StageEvent[] }
```
#### Layout
- PipelineTrack (top horizontal track)
- DetailPanel (scrollable detail area below)
- State: selectedStage (string | null)

### 18.8 PipelineTrack.tsx
#### Props
```typescript
{ stages: StageEvent[], onStageSelect: (stage: string) => void, selectedStage: string | null }
```

#### 11 Stage Badges (ordered)
```
security -> glossary -> embedding -> intent -> search -> resolve -> agent -> traverse -> prune -> generate -> verify
```

#### Status-to-Style Mapping
| Status | Color | Style |
|--------|-------|-------|
| pending | gray | 40% opacity |
| pass/done | emerald | solid |
| active | blue | pulsing animation |
| blocked/fail | red | solid |

#### Behavior
- Shows ms duration for done/blocked stages
- Only done/blocked stages are clickable

### 18.9 DetailPanel.tsx
#### Props
```typescript
{ selectedStage: string | null, stages: StageEvent[] }
```

#### Stage-to-Component Mapping
| Stage | Component |
|-------|-----------|
| security | SecurityDetail |
| glossary | GlossaryDetail |
| embedding | EmbeddingDetail |
| intent | IntentDetail |
| search | SearchDetail |
| resolve | ResolveDetail |
| agent | AgentDetail |
| traverse | TraverseDetail |
| prune | PruneDetail |
| generate | GenerateDetail |
| verify | VerifyDetail |
| (none) | DefaultOverview |

#### Data
- Uses most recent StageEvent for the selected stage name

---

## 19. Stage Detail Components (components/graph/stage-details/)

### 19.1 SecurityDetail.tsx
- Pass/Block status badge
- Block reason (if blocked)
- Checklist: Gremlin injection check, Prompt injection check, RBAC validation
- Persona info, accessible domains list
- Execution time (ms)

### 19.2 GlossaryDetail.tsx
- Original query vs expanded query (side by side)
- Synonyms mapping table (original -> expanded)
- Extracted entity badges

### 19.3 EmbeddingDetail.tsx
- Model name (Titan Embed V2)
- Dimensions (1024)
- Text length processed
- Grid display

### 19.4 IntentDetail.tsx
- Intent classification result with confidence progress bar
- Intent metadata (description, template, target nodes)
- Extracted entities (value + type badges)
- Domain badges, complexity badge, cross-domain flag
- Chain visualization: Intent -> Template -> Target Nodes

### 19.5 SearchDetail.tsx
- Strategy pills: vector / graph / hybrid
- Branch indicator (A/B/C) with reason
- Result counts (vector vs graph)
- Entry node ID
- Top 5 results table with scores

### 19.6 ResolveDetail.tsx
- Entry node count
- Master node IDs list (these become traversal start points)

### 19.7 AgentDetail.tsx
- Per-agent status cards: fund_agent, corp_agent, macro_agent
- Status badges: done (green) / error (red) / pending (gray)
- Node/edge counts per agent
- Execution order chain visualization

### 19.8 TraverseDetail.tsx
- Query source path badge: template/comprehensive/LLM dynamic/neighborhood/namespace
- 4-stage cascade visualization showing which step was used
- Expandable Gremlin query list with:
  - Query source badge
  - Template ID
  - Entry node IDs
  - Truncated Gremlin text (expandable)

### 19.9 PruneDetail.tsx
- Nodes before/after with visual progress bar
- Edges after count
- Pruned node count badge
- Note: 80-node limit for LLM context window

### 19.10 GenerateDetail.tsx
- Model (Claude Sonnet), complexity, template
- Context size: nodes/edges in grid
- Streaming indicator (animated)

### 19.11 VerifyDetail.tsx
- Confidence label badge (high=green, medium=yellow, low=red)
- Topological faithfulness score + progress bar
- Final score + progress bar
- Claims breakdown: verified vs unverified counts
- 3-layer verification checklist:
  - Layer 1: Query source flag (template/dynamic/unvalidated)
  - Layer 2: Claim verification coverage ratio
  - Layer 3: Topological faithfulness percentage

---

## 20. Graph Utilities (lib/)

### 20.1 graph-utils.ts
#### Function: toCytoscapeElements(nodes, edges) -> CytoscapeElement[]
- Converts SubgraphNode[] -> Cytoscape node elements with:
  - data.id = node_id
  - data.label = first meaningful property value or node_type
  - data.nodeType = node_type
  - data.isMaster = true for master types (FUND_Product, CORP_Company, MACRO_Indicator)
  - data.size = 50 (master) or 30 (normal)
- Converts SubgraphEdge[] -> Cytoscape edge elements with:
  - data.id = edge_id
  - data.source = source_node_id
  - data.target = target_node_id
  - data.edgeType = edge_type

### 20.2 graph-styles.ts
#### NODE_STYLES: 23 node type styles
- FUND domain (10 types): Various blue/indigo/purple shades, shapes vary (ellipse, diamond, triangle, etc.)
- CORP domain (6 types): Orange/amber/red shades
- MACRO domain (7 types): Green/teal/emerald shades

#### Master Node Definitions
- FUND_Product, CORP_Company, MACRO_Indicator

#### Bridge Edge Types
- REFERS_TO, IMPACTS, MENTIONS, CORRESPONDS_TO, MAPPED_TO

#### Functions
- `getNodeStyle(nodeType) -> { color: string, shape: string }`
- `getEdgeStyle(edgeType) -> { color: string, lineStyle: string }`

### 20.3 graph-animation-events.ts
#### Function: generateAnimationEvents(nodes, edges) -> TraversalEvent[]

#### 4-Phase Animation Generation
1. **Phase 1**: Master nodes activated first (hop 0)
2. **Phase 2**: BFS from master nodes via edges (connected nodes + edges activated)
3. **Phase 3**: Remaining unvisited nodes activated
4. **Phase 4**: Remaining unvisited edges activated
5. **Final**: "traversal_complete" event

#### Timing
- Base delay: 150ms between events
- Edge events: 60% of node delay (90ms)
- Cumulative delay_ms on each event

### 20.4 useGraphAnimation.ts (Custom Hook)
#### Input
- events: TraversalEvent[]

#### Return Value (UseGraphAnimationReturn)
```typescript
{
  status: AnimationStatus,     // 'idle' | 'playing' | 'paused' | 'complete'
  currentHop: number,
  totalHops: number,
  speed: number,               // 0.5, 1, or 2
  appliedEvents: TraversalEvent[],
  play: () => void,
  pause: () => void,
  nextStep: () => void,
  reset: () => void,
  setSpeed: (speed: number) => void
}
```

#### Logic
- Schedules events based on delay_ms differences between consecutive events
- Applies speed multiplier to delays
- play(): starts/resumes timer
- pause(): stops timer, preserves position
- nextStep(): applies next single event immediately
- reset(): clears all applied events, returns to idle

### 20.5 scenarios.ts

#### SCENARIOS Array (21 entries)
- **Fund** (F01-F10): Performance, fees, holdings, risk, manager, comparison queries
- **Corp** (C01-C07): Financial, credit, structure, industry, overview queries
- **Macro** (M01-M07): Rates, spreads, trends, rating status queries
- **Cross-Domain** (X01-X04): Fund-macro, corp-macro, fund-corp linkage queries
- **Security** (Q01-Q02): Gremlin injection test, RBAC test queries

#### SCENARIO_PERSONA_MAP
- Maps each scenario ID to its required persona (e.g., F01 -> "analyst", Q02 -> "investor")

#### PERSONA_HIDDEN_CATS
- investor: hides ['corp', 'cross_domain']
- compliance: hides ['fund']

#### Category Colors
```typescript
fund: 'blue', corp: 'amber', macro: 'emerald', cross_domain: 'violet', security: 'red'
```

#### Functions
- `getScenariosByCategory() -> Map<ScenarioCategory, Scenario[]>`
- `getScenarioById(id: string) -> Scenario | undefined`

### 20.6 utils.ts
- `cn(...inputs: ClassValue[]) -> string`: clsx + tailwind-merge utility

---

## 21. Error Handling (components/ErrorBoundary.tsx)

#### Type
- React Class Component (ErrorBoundary)

#### Behavior
- Catches render errors in entire subtree
- Displays: Error message + Retry button in centered modal
- Retry: resets error state, re-renders children
- Logs: console.error output
# QA Pipeline SPEC - Part 4: Acceptance Criteria

## 22. Acceptance Criteria - Backend

### AC-B01: Application Startup
- [ ] FastAPI app starts with lifespan context manager
- [ ] All clients initialized in order: Neptune -> Bedrock -> OpenSearch -> Embedding -> S3
- [ ] Orchestrator created with all 10+ dependencies injected
- [ ] `GET /` returns `{"status": "ok"}` for ALB health check
- [ ] CORS allows all origins/methods/headers
- [ ] Shutdown closes Neptune connection

### AC-B02: Configuration
- [ ] All 22 settings loadable from environment variables (no prefix)
- [ ] Pydantic BaseSettings with sensible defaults
- [ ] Settings singleton accessible via `from app.config import settings`

### AC-B03: Security Filter
- [ ] Empty/whitespace input returns INVALID_INPUT
- [ ] Input > 2000 chars returns INPUT_TOO_LONG
- [ ] `g.V()`, `g.E()` root patterns blocked as GREMLIN_INJECTION
- [ ] Dangerous Gremlin patterns (drop, addV, addE, property, sideEffect) blocked ONLY when context markers also present
- [ ] Prompt injection patterns detected (ignore instructions, system role, DAN mode, Korean role-switching)
- [ ] SQL injection patterns detected (DROP TABLE, UNION SELECT, etc.)
- [ ] Normal Korean securities queries pass all checks
- [ ] Returns SecurityCheckResult with passed, blocked_reason, detail

### AC-B04: Glossary Expander
- [ ] Abbreviations expanded (e.g., "ETF" -> "상장지수펀드")
- [ ] Synonyms collected for BM25 and embedding
- [ ] Embedding text capped at 3x original query length
- [ ] Returns ExpandedQuery with all 5 fields populated
- [ ] Loads from securities_glossary.json (11 abbreviations, 20+ synonyms)

### AC-B05: Intent Classifier
- [ ] Tier 1 keyword match covers all 20 intent types
- [ ] Confidence >= 0.5 threshold for keyword match acceptance
- [ ] Tier 1.5 disambiguation resolves ambiguous matches (8 rules)
- [ ] Tier 2 cross-domain detection for 2+ domain prefixes (3 combinations)
- [ ] Tier 3 LLM fallback invokes Bedrock Sonnet with structured response
- [ ] LLM response parsed as LLMIntentResponse (Pydantic)
- [ ] Fallback to FUND_OVERVIEW on all failures
- [ ] Entity extraction: fund names, company names, indicators via regex
- [ ] Korean particle stripping on entity values
- [ ] Intent includes: type, confidence, domains, entities, complexity, is_cross_domain

### AC-B06: Hybrid Searcher
- [ ] Branch A triggered when entities present (fund_name or company_name)
- [ ] Branch A: entity search -> results at front of list
- [ ] Branch B triggered when no entities but valid BM25 keywords exist
- [ ] Branch B: intent-driven node type filter + BM25 + kNN + RRF fusion (k=60)
- [ ] Branch C triggered when no keywords pass stop-word filter (88 Korean particles)
- [ ] Branch C: pure kNN search with top_k results
- [ ] Results capped at vector_search_top_k (default 5)
- [ ] SearchResult includes branch, branch_reason, search_meta

### AC-B07: Entry Resolver
- [ ] Converts entry nodes to master_node_ids
- [ ] Uses master_node_id field when present, else node_id
- [ ] Deduplicates master IDs
- [ ] Returns updated SearchResult with populated master_node_ids

### AC-B08: Template Router
- [ ] 25 templates mapped to 20 intent types
- [ ] INTENT_TO_TEMPLATE mapping covers all IntentType values
- [ ] Special fallback routes for: macro_rating_status, macro_spread, macro_trend, corp_industry
- [ ] {master_ids} placeholder correctly substituted
- [ ] escape_gremlin_param() protects against injection in parameters
- [ ] Returns list[TemplateExecution] with template_id, gremlin_query, params, entry_node_ids

### AC-B09: Query Generator (Self-Healing)
- [ ] Generates Gremlin via LLM with T-Box context (EDGE_DEFINITIONS, DOMAIN_NODE_TYPES)
- [ ] Entry node IDs escaped with escape_gremlin_param()
- [ ] Enforces explicit Step format (outE().inV() not out())
- [ ] SchemaValidator validates generated query
- [ ] On violation: injects feedback into next prompt, retries up to 2 times
- [ ] Returns query_source "dynamic_validated" on success
- [ ] Returns query_source "dynamic_unvalidated" if all retries fail

### AC-B10: Schema Validator
- [ ] R1: hasLabel() values validated against NodeType enum (30 types)
- [ ] R2: outE/inE/bothE types validated against EdgeType enum (34 types)
- [ ] R3: Namespace isolation enforced (no cross-namespace except bridge edges)
- [ ] R4: Node ID format validated as NodeType#suffix
- [ ] R5: Explicit step format required (no shorthand out/in/both)
- [ ] Returns ValidationResult with valid flag, violations list, validated_query

### AC-B11: Traversal Engine
- [ ] Executes TemplateExecution list on Neptune
- [ ] Parses elementMap() path responses from GraphSON v3
- [ ] Handles g:Path, g:Map, g:List, g:Int64, g:Double unwrapping
- [ ] Deduplicates nodes by node_id, edges by edge_id
- [ ] Error tracking with TraversalEvent per query
- [ ] Returns TraversalResult with nodes, edges, events

### AC-B12: Domain Agents

#### FundAgent
- [ ] 5-step cascade: template -> comprehensive -> dynamic+healing -> neighborhood -> namespace
- [ ] Falls to next step on failure or empty results
- [ ] RelayContext extracted from cross-agent tasks
- [ ] Node deduplication across steps
- [ ] Returns AgentResult with subgraph, gremlin_queries, traversal_events, error

#### CorpAgent
- [ ] 3-step cascade: template -> comprehensive -> neighborhood
- [ ] No dynamic LLM generation step
- [ ] RelayContext handling for cross-domain chains

#### MacroAgent
- [ ] 3-step cascade: template -> comprehensive -> neighborhood
- [ ] Same pattern as CorpAgent

#### Common Agent Behavior
- [ ] _filter_entry_nodes() filters by namespace prefix
- [ ] _build_namespace_query() creates union identity + neighbor Gremlin
- [ ] _build_edge_query() creates inter-node edge Gremlin
- [ ] Errors encapsulated in AgentResult.error (no exception propagation)

### AC-B13: Orchestrator - Non-Streaming (run)
- [ ] Stage 0: Security check, immediate return if blocked
- [ ] Phase 1: S0(security) -> S1(glossary) -> S2(embedding) -> S3(intent) -> S4(search) -> S4.5(resolve)
- [ ] Phase 2: Agent chain built from intent (single or cross-domain)
- [ ] Cross-domain chains: CROSS_FUND_MACRO->[MACRO,FUND], CROSS_CORP_MACRO->[MACRO,CORP], CROSS_FUND_CORP->[CORP,FUND]
- [ ] RBAC 1st defense: filter_agent_chain before execution
- [ ] Sequential agent execution with RelayContext passing
- [ ] Early termination on agent error
- [ ] Phase 3: merge -> RBAC filter -> prune -> generate -> verify
- [ ] All StageEvents populated with timing (ms) and detail JSON
- [ ] Returns OrchestratorResult with all fields

### AC-B14: Orchestrator - Streaming (run_stream)
- [ ] Yields ("stage", StageEvent) for each pipeline stage
- [ ] Yields ("agent", str) for each agent used
- [ ] Yields ("answer_chunk", str) for LLM text chunks
- [ ] Yields ("done", dict) with sources, subgraph, rbac_scope, hallucination_result
- [ ] Pre-answer stage events yielded before answer chunks
- [ ] Generate/verify StageEvents yielded after streaming completes

### AC-B15: Subgraph Pruning
- [ ] Intent-based node limits applied (15-63 depending on intent type, default 50)
- [ ] Hub nodes prioritized (FUND_Product, FUND_ProductFamily, CORP_Company, MACRO_WeeklyReport, MACRO_Sector)
- [ ] Relevance scoring: hub(10000) > priority(5000) > entity(1000) > keyword(100) > base(1)
- [ ] Korean text processing: 20 trailing particles stripped, 28 stop words removed
- [ ] Dynamic priority for macro_trend sub-focus (Strategy, RatingChange, InvestorFlow)
- [ ] Edges pruned: only edges with both endpoints surviving kept

### AC-B16: Answer Generator
- [ ] generate() returns (answer, sources, claims) tuple
- [ ] generate_stream() yields string chunks
- [ ] _parse_response() extracts CITE tags and JSON citation blocks
- [ ] Property filtering: 57 whitelisted properties, 500/1500 char truncation
- [ ] System prompt: 14 rules for evidence-based Korean answers
- [ ] Error fallback: "답변 생성 중 오류가 발생했습니다" message

### AC-B17: Hallucination Validator
- [ ] Layer 1: Source penalty (template=0.0, dynamic_unvalidated=0.30)
- [ ] Layer 2: Claim coverage ratio (verified/total)
- [ ] Layer 3: Topological faithfulness (connected node pairs in subgraph)
- [ ] Final score = 0.3*source + 0.3*coverage + 0.4*topo
- [ ] Pass threshold >= 0.90
- [ ] Confidence labels: high(>=0.95), medium(>=0.85), low(<0.85)

### AC-B18: RBAC Filter
- [ ] 4 personas: analyst(all), investor(FUND_+MACRO_ only, 17 types), compliance(all), presenter(all, no trace/sources)
- [ ] Phase 2 defense: filter_agent_chain removes inaccessible domain agents
- [ ] Phase 3 defense: filter_subgraph removes inaccessible node types
- [ ] get_scope() returns correct RbacScope per persona

### AC-B19: Chat API
- [ ] POST /v1/chat accepts ChatRequest {messages, persona, rag_mode}
- [ ] Extracts last user message from messages array (reverse iteration)
- [ ] Returns StreamingResponse with text/event-stream content type
- [ ] SSE format: `data: {JSON}\n\n`
- [ ] Stage events: `{"type":"stage","stage":"...","status":"...","ms":N,"detail":"..."}`
- [ ] Agent events: `{"type":"agent","agent":"...","status":"start"|"done"}`
- [ ] Answer chunks: `{"type":"answer","content":"..."}` with CITE tags stripped
- [ ] Done event: `{"type":"done","sources":[...],"subgraph":{...}}`
- [ ] Headers: Cache-Control: no-cache, X-Accel-Buffering: no

### AC-B20: Data Models
- [ ] All Pydantic v2 BaseModel classes with correct field types
- [ ] NodeType enum: 30 types (14 FUND + 7 CORP + 9 MACRO)
- [ ] EdgeType enum: 34 types (13 FUND + 7 CORP + 8 MACRO + 6 cross)
- [ ] EDGE_DEFINITIONS maps all 34 EdgeTypes to (source, target) tuples
- [ ] IntentType enum: 20 types (7 FUND + 5 CORP + 5 MACRO + 3 cross)
- [ ] All models serializable via model_dump() / model_dump_json()

### AC-B21: Infrastructure Clients
- [ ] BedrockClient: invoke_with_retry with exponential backoff [0.1, 0.2, 0.4]s
- [ ] BedrockClient: invoke_stream_with_retry for streaming
- [ ] EmbeddingClient: 1024-D vectors, LRU cache (default 256)
- [ ] NeptuneClient: IAM SigV4 auth, HTTPS, 30s timeout, GraphSON v3 unwrap
- [ ] NeptuneClient: execute_batch for concurrent queries
- [ ] OpenSearchClient: AOSS IAM auth, Nori analyzer, k-NN (HNSW/Faiss, L2)
- [ ] OpenSearchClient: search_knn, search_text, search_by_entity_name, RRF fusion
- [ ] S3Client: read/write for JSON, bytes, text with NoSuchKey -> None

---

## 23. Acceptance Criteria - Frontend

### AC-F01: App Layout
- [ ] DualPanelLayout: 45% left (chat) / 55% right (graph)
- [ ] Right panel hidden on small screens (max-lg:hidden)
- [ ] Header with title, footer with persona switcher
- [ ] ErrorBoundary wraps entire app

### AC-F02: State Management
- [ ] AppContext provides all 7 state variables + setters
- [ ] Persona change resets: subgraph, stages, rbacScope, tab -> 'graph'
- [ ] useAppContext() hook accessible in all components

### AC-F03: API Route (Backend Bridge)
- [ ] POST /api/chat forwards to BACKEND_URL/v1/chat
- [ ] Request body: {messages, persona, rag_mode: 'graphrag'}
- [ ] SSE transformation: answer -> `0:"text"\n`, stage -> `2:[...]\n`, done -> `8:[...]\n`
- [ ] Error handling: returns error stream on backend failure

### AC-F04: Chat Panel
- [ ] Uses useChat hook from @ai-sdk/react
- [ ] Passes persona in request body
- [ ] Auto-resets messages on persona change
- [ ] Auto-sends query on scenarioId change (via append)
- [ ] Extracts pipeline stages from data annotations (finds latest "security" boundary)
- [ ] Extracts subgraph/sources/rbac from message annotations
- [ ] Updates context: activeSubgraph, pipelineStages, rbacScope
- [ ] Auto-switches rightPanelTab to 'pipeline' on new stages
- [ ] Auto-scrolls to bottom on new messages

### AC-F05: Chat Input
- [ ] Enter sends message, Shift+Enter adds newline
- [ ] Disabled while loading
- [ ] Empty/whitespace input prevented

### AC-F06: Chat Message
- [ ] User: white bubble, right-aligned
- [ ] Assistant: gray bubble, left-aligned with MarkdownContent
- [ ] Hallucination badge: high(green), medium(yellow), low(red) with score %
- [ ] MessageTrace shown when sources exist
- [ ] Citation click triggers source highlighting

### AC-F07: Markdown Content
- [ ] Strips <<CITE:...>> tags and JSON citation blocks
- [ ] Converts [출처: ...] to clickable citation buttons
- [ ] Tables wrapped in horizontal scroll container
- [ ] Standard + GitHub-flavored markdown rendering

### AC-F08: Message Trace
- [ ] Hidden when rbacScope.can_view_sources === false
- [ ] Expandable/collapsible source list
- [ ] JSON source text rendered as key-value badge pairs
- [ ] Highlighted source auto-scrolls into view
- [ ] Highlight auto-clears after 3 seconds

### AC-F09: Persona Switcher
- [ ] 4 persona buttons: analyst, investor, compliance, presenter
- [ ] Active persona visually distinguished (primary color)
- [ ] Click updates persona in context

### AC-F10: Scenario Presets
- [ ] 21 scenarios across 5 categories
- [ ] Two-level UI: category chips -> scenario chips
- [ ] Persona filtering: investor hides corp/cross_domain; compliance hides fund
- [ ] Auto-persona: clicking scenario switches to required persona
- [ ] Category colors: fund(blue), corp(amber), macro(emerald), cross_domain(violet), security(red)

### AC-F11: Graph Panel
- [ ] Tab bar: "Knowledge Graph" + "Pipeline Explorer"
- [ ] Pipeline tab hidden when rbacScope.can_view_trace === false
- [ ] Graph tab: shows GraphVisualizer when data exists, GraphPlaceholder when empty
- [ ] AnimationController overlay when animation events exist
- [ ] Graph remounts (key change) on subgraph change
- [ ] GraphVisualizer loaded via dynamic import (CSR only, no SSR)

### AC-F12: Graph Visualizer
- [ ] Cytoscape with fcose layout, padding 30
- [ ] 23 node types styled with unique color + shape
- [ ] Master nodes: 50x50, normal: 35x35
- [ ] Bridge edges: dashed gray
- [ ] Animation classes applied: glow (yellow), shake (red), highlight (yellow thick), merge-fade (green)
- [ ] User zoom/pan enabled

### AC-F13: Animation System
- [ ] generateAnimationEvents: 4-phase (masters -> BFS -> remaining nodes -> remaining edges)
- [ ] Base delay 150ms, edge delay 90ms (60% of node)
- [ ] useGraphAnimation hook: play/pause/nextStep/reset/setSpeed controls
- [ ] Speed options: 0.5x, 1x, 2x
- [ ] Status transitions: idle -> playing -> paused/complete

### AC-F14: Pipeline Explorer
- [ ] 11 stage badges in order: security through verify
- [ ] Status colors: pending(gray), pass(emerald), active(blue pulsing), blocked(red)
- [ ] Duration shown for done/blocked stages
- [ ] Click selects stage, shows detail in DetailPanel
- [ ] DefaultOverview shown when no stage selected

### AC-F15: Stage Detail Components (11 total)
- [ ] SecurityDetail: pass/block badge, checklist, persona, domains
- [ ] GlossaryDetail: original vs expanded, synonyms table, entity badges
- [ ] EmbeddingDetail: model, dimensions, text length grid
- [ ] IntentDetail: classification + confidence bar, entities, domains, complexity, chain visualization
- [ ] SearchDetail: strategy pills, branch indicator, top 5 results with scores
- [ ] ResolveDetail: entry count, master node ID list
- [ ] AgentDetail: per-agent status cards with node/edge counts, execution order chain
- [ ] TraverseDetail: query source badge, 4-stage cascade visualization, expandable Gremlin queries
- [ ] PruneDetail: before/after progress bar, edges, pruned count
- [ ] GenerateDetail: model, complexity, context size grid, streaming indicator
- [ ] VerifyDetail: confidence badge, topo/final score bars, claims breakdown, 3-layer checklist

---

## 24. Acceptance Criteria - Integration

### AC-I01: End-to-End Flow
- [ ] User sends query via ChatInput
- [ ] Backend receives POST /v1/chat with messages + persona
- [ ] 10-stage pipeline executes: security -> glossary -> embedding -> intent -> search -> resolve -> agent -> traverse -> prune -> generate -> verify
- [ ] SSE events stream back through API route transformation
- [ ] Chat panel displays answer with markdown + citations
- [ ] Graph panel shows subgraph visualization
- [ ] Pipeline explorer shows all stage details

### AC-I02: Cross-Domain Query
- [ ] Query triggering CROSS_FUND_MACRO routes through [MACRO, FUND] agents sequentially
- [ ] RelayContext passes MACRO agent's node IDs to FUND agent
- [ ] Merged subgraph contains nodes from both domains
- [ ] Pipeline explorer shows both agents in execution order

### AC-I03: RBAC Enforcement
- [ ] Investor persona: only FUND_ and MACRO_ agents execute, CORP_ nodes filtered
- [ ] Presenter persona: trace and sources hidden in UI
- [ ] Compliance persona: full access to all domains
- [ ] Persona change resets all state

### AC-I04: Security Blocking
- [ ] Gremlin injection query returns blocked response immediately
- [ ] Pipeline explorer shows security stage as "blocked" with reason
- [ ] No graph data returned for blocked queries

### AC-I05: Streaming
- [ ] Stage events appear in pipeline explorer in real-time
- [ ] Answer text streams token-by-token in chat bubble
- [ ] Graph appears after "done" event with complete subgraph
- [ ] Animation plays after graph renders

### AC-I06: Error Resilience
- [ ] Agent error: chain terminates early, partial results returned
- [ ] Answer generation error: fallback message displayed
- [ ] Hallucination validation error: verify stage shows "skipped"
- [ ] Backend unreachable: frontend shows error message

---

## 25. Acceptance Criteria - Testing

### AC-T01: Backend Unit Tests
- [ ] SecurityFilter: injection detection for Gremlin, prompt, SQL; normal queries pass
- [ ] GlossaryExpander: abbreviation expansion, synonym collection, length limiting
- [ ] IntentClassifier: all 20 intent types via keyword; disambiguation rules; LLM fallback
- [ ] HybridSearcher: Branch A/B/C routing; RRF fusion; stop-word filtering
- [ ] EntryResolver: master node dedup; self-reference for master types
- [ ] TemplateRouter: all 25 templates mapped; fallback routes; parameter escaping
- [ ] QueryGenerator: LLM generation; self-healing retry; schema violation feedback
- [ ] SchemaValidator: all 5 rules (R1-R5)
- [ ] TraversalEngine: Neptune execution; GraphSON v3 parsing; deduplication
- [ ] AnswerGenerator: property filtering; citation parsing; streaming
- [ ] HallucinationValidator: 3-layer scoring; threshold; confidence labels
- [ ] RbacFilter: 4 personas; agent chain filter; subgraph filter
- [ ] Orchestrator: 3-phase pipeline; cross-domain chains; relay context; merge/prune
- [ ] Domain Agents: cascade fallback; namespace filtering; error encapsulation

### AC-T02: Frontend Unit Tests
- [ ] ChatPanel: useChat integration, persona passing, scenario auto-send
- [ ] ChatMessage: rendering, confidence badges, citation highlighting
- [ ] ChatInput: submission, disabled state
- [ ] GraphPanel: tab switching, graph/pipeline conditional rendering
- [ ] PersonaSwitcher: selection, active state
- [ ] ScenarioPresets: category expansion, persona filtering, auto-persona
- [ ] Context: state management, persona reset behavior
- [ ] useGraphAnimation: play/pause/reset state transitions
- [ ] graph-utils: node/edge conversion
- [ ] graph-styles: color/shape mapping
- [ ] API route: SSE transformation, error handling

### AC-T03: Evaluation Scenarios
- [ ] 82 evaluation scenarios across 17 categories
- [ ] Each scenario validates: intent classification, vector search, template selection, subgraph completeness, answer correctness
- [ ] Test data: 3 fund products, 38 companies, 10 macro indicators, 4 personas
- [ ] Difficulty levels: Basic, Intermediate, Advanced

---

## 26. Deployment & Infrastructure

### AC-D01: Docker
- [ ] Backend: python:3.12-slim, pip install, uvicorn on port 8000
- [ ] Frontend: Next.js standalone output mode
- [ ] Both images pushed to ECR

### AC-D02: Environment Variables
- [ ] Backend: 22 config parameters via env vars (see Section 2.2)
- [ ] Frontend: BACKEND_URL (default http://localhost:8000)

### AC-D03: Local Development
- [ ] Backend: `pip install -e . && uvicorn app.main:app --reload --port 8000`
- [ ] Frontend: `npm install && npm run dev` on port 3000
- [ ] Browser access: http://localhost:3000

---

## 27. File Structure Reference

```
backend-app/
  app/
    __init__.py
    main.py                    # FastAPI app + lifespan
    config.py                  # Settings (pydantic_settings)
    dependencies.py            # DI functions
    api/
      __init__.py
      chat.py                  # POST /v1/chat (SSE streaming)
      pipeline.py              # Pipeline management endpoints
    agents/
      __init__.py
      base_agent.py            # ABC for domain agents
      fund_agent.py            # FUND_ domain (5-step cascade)
      corp_agent.py            # CORP_ domain (3-step cascade)
      macro_agent.py           # MACRO_ domain (3-step cascade)
    clients/
      __init__.py
      bedrock_client.py        # LLM invocation with retry
      embedding_client.py      # Titan Embed v2 (1024-D)
      neptune_client.py        # Gremlin execution (SigV4)
      opensearch_client.py     # AOSS vector/text search
      s3_client.py             # S3 read/write
    core/
      __init__.py
      orchestrator.py          # 3-phase pipeline orchestration
      security_filter.py       # 5-tier injection detection
      glossary_expander.py     # Abbreviation/synonym expansion
      intent_classifier.py     # 3-tier intent classification
      hybrid_searcher.py       # 3-branch search (A/B/C)
      entry_resolver.py        # Master node dedup
      template_router.py       # 25 Gremlin templates
      query_generator.py       # LLM Gremlin generation + healing
      schema_validator.py      # T-Box 5-rule validation
      traversal_engine.py      # Neptune execution + parsing
      answer_generator.py      # LLM answer + citations
      hallucination_validator.py  # 3-layer validation
      rbac_filter.py           # Role-based access control
      subgraph_pruner.py       # BFS connectivity pruning
    models/
      __init__.py
      tbox.py                  # NodeType(30), EdgeType(34), EDGE_DEFINITIONS
      intent.py                # IntentType(20), Entity, Intent
      query.py                 # ExpandedQuery, SearchResult, EntryNode
      agent.py                 # AgentType, AgentTask, AgentResult, RelayContext
      traversal.py             # SubgraphNode, SubgraphEdge, Subgraph
      response.py              # StageEvent, SourceReference, OrchestratorResult
      security.py              # SecurityCheckResult, RbacScope, Persona
      template.py              # GremlinTemplate, TemplateExecution, ValidationResult
      validation.py            # VerifiedClaim, HallucinationResult
      document.py              # Pipeline document models
    data/
      securities_glossary.json # 11 abbreviations, 20+ synonyms
  tests/
    unit2/                     # Query preprocessing tests
    unit3/                     # Orchestrator & agent tests
    unit4/                     # Self-healing query tests
    evaluation/                # 82 evaluation scenarios
  pyproject.toml               # Python 3.12+, FastAPI, Pydantic, boto3

frontend-app/
  app/
    page.tsx                   # Main page (DualPanelLayout)
    layout.tsx                 # Root layout (ErrorBoundary + AppProvider)
    globals.css                # Tailwind base styles
    api/chat/route.ts          # Backend bridge (SSE transformation)
  components/
    ErrorBoundary.tsx          # React error boundary
    chat/
      ChatPanel.tsx            # Main chat interface (useChat)
      ChatInput.tsx            # Query input (Enter/Shift+Enter)
      ChatMessage.tsx          # Message bubble (markdown + citations)
      MarkdownContent.tsx      # Markdown renderer (citation links)
      MessageTrace.tsx         # Source trace (expandable, RBAC-aware)
    controls/
      PersonaSwitcher.tsx      # 4-persona buttons
      ScenarioPresets.tsx      # 21 scenarios, 5 categories
    graph/
      GraphPanel.tsx           # Tab panel (Graph + Pipeline)
      GraphVisualizer.tsx      # Cytoscape graph (fcose, animation)
      GraphPlaceholder.tsx     # Empty state placeholder
      AnimationController.tsx  # Play/pause/speed controls
      DefaultOverview.tsx      # Ontology statistics
      PipelineExplorer.tsx     # Stage exploration layout
      PipelineTrack.tsx        # 11-stage badge track
      DetailPanel.tsx          # Stage detail routing
      cytoscape-stylesheet.ts  # Cytoscape styles (23 types + animation)
      stage-details/
        SecurityDetail.tsx
        GlossaryDetail.tsx
        EmbeddingDetail.tsx
        IntentDetail.tsx
        SearchDetail.tsx
        ResolveDetail.tsx
        AgentDetail.tsx
        TraverseDetail.tsx
        PruneDetail.tsx
        GenerateDetail.tsx
        VerifyDetail.tsx
    layout/
      DualPanelLayout.tsx      # 45/55 split layout
    ui/
      badge.tsx, button.tsx, scroll-area.tsx, select.tsx,
      separator.tsx, tabs.tsx, tooltip.tsx
  lib/
    context.tsx                # AppContext (7 state vars)
    types.ts                   # All TypeScript types
    scenarios.ts               # 21 scenarios + persona mapping
    graph-utils.ts             # toCytoscapeElements()
    graph-styles.ts            # NODE_STYLES (23 types)
    graph-animation-events.ts  # generateAnimationEvents()
    useGraphAnimation.ts       # Animation hook
    utils.ts                   # cn() utility
  __tests__/                   # Jest test suite
  package.json                 # Next 15, React 19, AI SDK, Cytoscape
  next.config.ts               # standalone output
  tailwind.config.ts           # animate + typography plugins
  tsconfig.json                # strict, ES2017, @/* alias
  types/modules.d.ts           # Cytoscape module declarations
```
