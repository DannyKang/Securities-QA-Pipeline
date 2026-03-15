/** Cytoscape.js stylesheet builder for securities ontology graph. */
import { NODE_STYLES, MASTER_NODE_TYPES, BRIDGE_EDGE_TYPES } from '@/lib/graph-styles';

export interface CytoscapeStyleEntry {
  selector: string;
  style: Record<string, unknown>;
}

export function buildCytoscapeStylesheet(): CytoscapeStyleEntry[] {
  const styles: CytoscapeStyleEntry[] = [];

  // Base node style
  styles.push({
    selector: 'node',
    style: {
      'label': 'data(label)',
      'text-valign': 'center',
      'text-halign': 'center',
      'font-size': 11,
      'color': '#1e293b',
      'text-wrap': 'ellipsis',
      'text-max-width': '80px',
      'background-color': '#94A3B8',
      'shape': 'ellipse',
      'width': 40,
      'height': 40,
      'border-width': 2,
      'border-color': '#e2e8f0',
    },
  });

  // Per-type node styles for all 23 securities node types
  for (const [type, ns] of Object.entries(NODE_STYLES)) {
    const isMaster = MASTER_NODE_TYPES.includes(type);
    const size = isMaster ? 50 : 35;
    styles.push({
      selector: `node[nodeType="${type}"]`,
      style: {
        'background-color': ns.color,
        'shape': ns.shape,
        'width': size,
        'height': size,
        'color': '#ffffff',
        'border-color': ns.color,
      },
    });
  }

  // Base edge style
  styles.push({
    selector: 'edge',
    style: {
      'width': 1,
      'line-color': '#94A3B8',
      'target-arrow-color': '#94A3B8',
      'target-arrow-shape': 'triangle',
      'curve-style': 'bezier',
      'arrow-scale': 1.2,
      'label': 'data(edgeType)',
      'font-size': 9,
      'color': '#64748b',
      'text-rotation': 'autorotate',
      'text-margin-y': -8,
    },
  });

  // Bridge edge dashed style
  for (const edgeType of BRIDGE_EDGE_TYPES) {
    styles.push({
      selector: `edge[edgeType="${edgeType}"]`,
      style: {
        'line-style': 'dashed',
        'line-color': '#D1D5DB',
        'target-arrow-color': '#D1D5DB',
        'width': 1.5,
      },
    });
  }

  // Domain-specific edge coloring
  styles.push({
    selector: 'edge[edgeType ^= "HAS_"], edge[edgeType ^= "IS_"]',
    style: {
      'line-color': '#93C5FD',
      'target-arrow-color': '#93C5FD',
    },
  });

  // Animation class: node glow (activated)
  styles.push({
    selector: 'node.glow',
    style: {
      'border-width': 4,
      'border-color': '#facc15',
      'background-opacity': 1,
      'overlay-color': '#facc15',
      'overlay-padding': 6,
      'overlay-opacity': 0.2,
    },
  });

  // Animation class: node shake (blocked)
  styles.push({
    selector: 'node.shake',
    style: {
      'border-width': 4,
      'border-color': '#EF4444',
      'overlay-color': '#EF4444',
      'overlay-padding': 8,
      'overlay-opacity': 0.3,
    },
  });

  // Animation class: edge highlight (traversed)
  styles.push({
    selector: 'edge.highlight',
    style: {
      'width': 3,
      'line-color': '#facc15',
      'target-arrow-color': '#facc15',
      'overlay-color': '#facc15',
      'overlay-padding': 3,
      'overlay-opacity': 0.15,
    },
  });

  // Animation class: merge-fade (node injected)
  styles.push({
    selector: 'node.merge-fade',
    style: {
      'border-width': 3,
      'border-color': '#10b981',
      'overlay-color': '#10b981',
      'overlay-padding': 6,
      'overlay-opacity': 0.15,
    },
  });

  return styles;
}
