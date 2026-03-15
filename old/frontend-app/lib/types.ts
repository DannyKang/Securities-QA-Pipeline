/** 증권 온톨로지 GraphRAG — Frontend 타입 정의. */

// --- Graph ---

export interface SubgraphNode {
  node_id: string;
  node_type: string;
  properties?: Record<string, unknown>;
}

export interface SubgraphEdge {
  edge_id: string;
  edge_type: string;
  source_node_id: string;
  target_node_id: string;
}

// --- Pipeline ---

export interface StageEvent {
  stage: string;
  status: string;
  ms: number;
  detail?: string | null;
}

// --- RBAC ---

export interface RbacScope {
  accessible_node_types: string[];
  accessible_domains: string[];
  can_view_trace: boolean;
  can_view_sources: boolean;
}

// --- Hallucination ---

export type ConfidenceLabel = 'high' | 'medium' | 'low';

export interface HallucinationResult {
  confidence_label: ConfidenceLabel;
  final_score: number;
}

// --- Sources ---

export interface SourceReference {
  node_id: string;
  node_type: string;
  node_label: string;
  text: string;
}

// --- Scenarios ---

export type ScenarioCategory = 'fund' | 'corp' | 'macro' | 'cross_domain' | 'security';

export interface Scenario {
  id: string;
  persona: string;
  category: ScenarioCategory;
  query: string;
  label: string;
}

// --- Persona ---

export type PersonaId = 'analyst' | 'investor' | 'compliance' | 'presenter';

export interface PersonaInfo {
  id: PersonaId;
  label: string;
  description: string;
}

// --- Traversal Animation ---

export interface TraversalEvent {
  type: 'node_activated' | 'edge_traversed' | 'constraint_blocked' | 'constraint_opened' | 'merge_node_added' | 'traversal_complete';
  hop: number;
  delay_ms: number;
  data: {
    node_id?: string;
    node_type?: string;
    edge_type?: string;
    edge_style?: string;
    blocked_reason?: string;
  };
}

// --- Message Annotation (from backend done event) ---

export interface MessageAnnotation {
  sources?: SourceReference[];
  subgraph?: { nodes: SubgraphNode[]; edges: SubgraphEdge[] };
  rbac_scope?: RbacScope;
  hallucination_result?: HallucinationResult;
}
