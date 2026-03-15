/** SubgraphNode/Edge → Cytoscape ElementDefinition 변환. */
import type { SubgraphNode, SubgraphEdge } from './types';
import { getNodeStyle, getEdgeStyle, MASTER_NODE_TYPES } from './graph-styles';

export interface CytoscapeElement {
  group: 'nodes' | 'edges';
  data: Record<string, unknown>;
}

const MASTER_SIZE = 50;
const NORMAL_SIZE = 30;

export function toCytoscapeElements(
  nodes: SubgraphNode[],
  edges: SubgraphEdge[]
): CytoscapeElement[] {
  const nodeElements: CytoscapeElement[] = nodes.map((n) => {
    const style = getNodeStyle(n.node_type);
    const isMaster = MASTER_NODE_TYPES.includes(n.node_type);
    return {
      group: 'nodes' as const,
      data: {
        id: n.node_id,
        nodeType: n.node_type,
        label: n.properties?.name ?? n.node_id,
        color: style.color,
        shape: style.shape,
        size: isMaster ? MASTER_SIZE : NORMAL_SIZE,
        properties: n.properties,
      },
    };
  });

  const edgeElements: CytoscapeElement[] = edges.map((e) => {
    const style = getEdgeStyle(e.edge_type);
    return {
      group: 'edges' as const,
      data: {
        id: e.edge_id,
        source: e.source_node_id,
        target: e.target_node_id,
        edgeType: e.edge_type,
        color: style.color,
        lineStyle: style.lineStyle,
      },
    };
  });

  return [...nodeElements, ...edgeElements];
}
