'use client';

import { useRef, useMemo, useCallback } from 'react';
import CytoscapeComponent from 'react-cytoscapejs';
import cytoscape from 'cytoscape';
import fcose from 'cytoscape-fcose';
import { buildCytoscapeStylesheet } from './cytoscape-stylesheet';
import type { CytoscapeElement } from '@/lib/graph-utils';
import type { TraversalEvent } from '@/lib/types';

// Register fcose layout
try {
  cytoscape.use(fcose);
} catch {
  // Already registered
}

interface GraphVisualizerProps {
  elements: CytoscapeElement[];
  appliedEvents: TraversalEvent[];
}

const LAYOUT_CONFIG = {
  name: 'fcose',
  animate: false,
  quality: 'default' as const,
  randomize: true,
  padding: 30,
  nodeDimensionsIncludeLabels: true,
};

function isEdgeData(data: Record<string, unknown>): boolean {
  return 'source' in data;
}

/**
 * Compute animation classes for elements based on applied traversal events.
 */
function computeAnimatedElements(
  elements: CytoscapeElement[],
  appliedEvents: TraversalEvent[]
): Array<CytoscapeElement & { classes?: string }> {
  const classMap = new Map<string, Set<string>>();

  const addClass = (id: string, cls: string) => {
    if (!classMap.has(id)) classMap.set(id, new Set());
    classMap.get(id)!.add(cls);
  };

  for (const event of appliedEvents) {
    const nodeId = event.data.node_id;

    switch (event.type) {
      case 'node_activated':
        if (nodeId) addClass(nodeId, 'glow');
        break;

      case 'edge_traversed':
        if (nodeId) addClass(nodeId, 'glow');
        if (nodeId && event.data.edge_type) {
          for (const el of elements) {
            if (isEdgeData(el.data) && el.data.target === nodeId && el.data.edgeType === event.data.edge_type) {
              addClass(String(el.data.id), 'highlight');
              if (event.data.edge_style && event.data.edge_style !== 'default') {
                addClass(String(el.data.id), event.data.edge_style);
              }
            }
          }
        }
        break;

      case 'constraint_blocked':
        if (nodeId) addClass(nodeId, 'shake');
        if (nodeId && event.data.edge_style) {
          for (const el of elements) {
            if (isEdgeData(el.data) && el.data.target === nodeId) {
              addClass(String(el.data.id), event.data.edge_style);
            }
          }
        }
        break;

      case 'constraint_opened':
        if (nodeId) addClass(nodeId, 'glow');
        if (nodeId && event.data.edge_style) {
          for (const el of elements) {
            if (isEdgeData(el.data) && el.data.target === nodeId) {
              addClass(String(el.data.id), event.data.edge_style);
            }
          }
        }
        break;

      case 'merge_node_added':
        if (nodeId) addClass(nodeId, 'merge-fade');
        break;
    }
  }

  return elements.map((el) => {
    const id = String(el.data.id);
    const classes = classMap.get(id);
    if (classes && classes.size > 0) {
      return { ...el, classes: Array.from(classes).join(' ') };
    }
    return el;
  });
}

export function GraphVisualizer({ elements, appliedEvents }: GraphVisualizerProps) {
  const cyRef = useRef<cytoscape.Core | null>(null);

  const stylesheet = useMemo(() => buildCytoscapeStylesheet(), []);

  const animatedElements = useMemo(
    () => computeAnimatedElements(elements, appliedEvents),
    [elements, appliedEvents]
  );

  const handleCyRef = useCallback((cy: cytoscape.Core) => {
    cyRef.current = cy;
    // Lock all nodes after layout completes to prevent jitter during animation
    cy.on('layoutstop', () => {
      cy.nodes().lock();
    });
  }, []);

  if (elements.length === 0) {
    return null;
  }

  return (
    <div className="h-full w-full" data-testid="graph-container">
      <CytoscapeComponent
        elements={animatedElements}
        stylesheet={stylesheet}
        layout={LAYOUT_CONFIG}
        cy={handleCyRef}
        style={{ width: '100%', height: '100%' }}
        userZoomingEnabled={true}
        userPanningEnabled={true}
        boxSelectionEnabled={false}
      />
    </div>
  );
}
