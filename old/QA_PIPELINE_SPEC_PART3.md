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
