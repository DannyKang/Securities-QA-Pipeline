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
