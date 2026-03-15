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
