export interface SubgraphNode {
  node_id: string;
  labels: string[];
  properties: Record<string, unknown>;
}

export interface SubgraphEdge {
  edge_id: string;
  edge_type: string;
  source_id: string;
  target_id: string;
  properties: Record<string, unknown>;
}

export interface Subgraph {
  nodes: SubgraphNode[];
  edges: SubgraphEdge[];
}

export interface StageEvent {
  stage: string;
  status: string;
  ms: number;
  detail?: string;
  evidence?: Record<string, unknown>;
}

export interface SourceReference {
  source_type: string;
  node_id?: string;
  table_name?: string;
  text: string;
  confidence?: number;
}

export interface HallucinationResult {
  source_trust_score: number;
  claim_coverage: number;
  numeric_accuracy: number;
  final_score: number;
  confidence_label: string;
  passed: boolean;
}

export interface DonePayload {
  sources: SourceReference[];
  subgraph: Subgraph;
  validation: HallucinationResult | null;
  data_sources_used: string[];
  stage_events?: StageEvent[];
  executed_queries?: string[];
}

export interface SSEEvent {
  type: string;
  [key: string]: unknown;
}

export interface Scenario {
  id: string;
  category: "etf" | "graph" | "fund" | "bond";
  label: string;
  query: string;
}
