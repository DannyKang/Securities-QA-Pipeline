/** Generate synthetic TraversalEvents from subgraph for animation playback. */
import type { SubgraphNode, SubgraphEdge, TraversalEvent } from './types';
import { MASTER_NODE_TYPES } from './graph-styles';

const BASE_DELAY = 150; // ms between events

/**
 * Generate ordered animation events from subgraph data.
 * Order: master nodes first → connected edges → remaining nodes → remaining edges → complete
 */
export function generateAnimationEvents(
  nodes: SubgraphNode[],
  edges: SubgraphEdge[],
): TraversalEvent[] {
  if (nodes.length === 0) return [];

  const events: TraversalEvent[] = [];
  let delay = 0;
  let hop = 0;

  const addedNodes = new Set<string>();
  const addedEdges = new Set<string>();

  // Phase 1: Master nodes
  const masterNodes = nodes.filter((n) => MASTER_NODE_TYPES.includes(n.node_type));
  const regularNodes = nodes.filter((n) => !MASTER_NODE_TYPES.includes(n.node_type));

  for (const node of masterNodes) {
    events.push({
      type: 'node_activated',
      hop: hop++,
      delay_ms: delay,
      data: { node_id: node.node_id, node_type: node.node_type },
    });
    addedNodes.add(node.node_id);
    delay += BASE_DELAY;
  }

  // Phase 2: BFS-like expansion from master nodes via edges
  const nodeQueue = [...masterNodes.map((n) => n.node_id)];
  const nodeMap = new Map(nodes.map((n) => [n.node_id, n]));

  while (nodeQueue.length > 0) {
    const currentId = nodeQueue.shift()!;

    // Find edges from this node
    for (const edge of edges) {
      if (addedEdges.has(edge.edge_id)) continue;

      let targetId: string | null = null;
      if (edge.source_node_id === currentId) targetId = edge.target_node_id;
      else if (edge.target_node_id === currentId) targetId = edge.source_node_id;

      if (!targetId) continue;

      const targetNode = nodeMap.get(targetId);
      if (!targetNode) continue;

      // Activate target node if not already
      if (!addedNodes.has(targetId)) {
        events.push({
          type: 'node_activated',
          hop: hop++,
          delay_ms: delay,
          data: { node_id: targetId, node_type: targetNode.node_type },
        });
        addedNodes.add(targetId);
        nodeQueue.push(targetId);
        delay += BASE_DELAY;
      }

      // Traverse edge
      events.push({
        type: 'edge_traversed',
        hop: hop++,
        delay_ms: delay,
        data: {
          node_id: edge.target_node_id,
          edge_type: edge.edge_type,
        },
      });
      addedEdges.add(edge.edge_id);
      delay += BASE_DELAY * 0.6;
    }
  }

  // Phase 3: Any remaining nodes not reached by BFS
  for (const node of regularNodes) {
    if (addedNodes.has(node.node_id)) continue;
    events.push({
      type: 'node_activated',
      hop: hop++,
      delay_ms: delay,
      data: { node_id: node.node_id, node_type: node.node_type },
    });
    addedNodes.add(node.node_id);
    delay += BASE_DELAY;
  }

  // Phase 4: Any remaining edges
  for (const edge of edges) {
    if (addedEdges.has(edge.edge_id)) continue;
    events.push({
      type: 'edge_traversed',
      hop: hop++,
      delay_ms: delay,
      data: {
        node_id: edge.target_node_id,
        edge_type: edge.edge_type,
      },
    });
    addedEdges.add(edge.edge_id);
    delay += BASE_DELAY * 0.6;
  }

  // Final: traversal complete
  events.push({
    type: 'traversal_complete',
    hop: hop,
    delay_ms: delay + BASE_DELAY,
    data: {},
  });

  return events;
}
