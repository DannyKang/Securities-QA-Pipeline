/**
 * Component 2 — Behavior 2-3: toCytoscapeElements TDD.
 */
import { toCytoscapeElements } from '@/lib/graph-utils';
import type { SubgraphNode, SubgraphEdge } from '@/lib/types';

describe('toCytoscapeElements', () => {
  it('converts nodes and edges to Cytoscape elements', () => {
    const nodes: SubgraphNode[] = [
      { node_id: 'fp1', node_type: 'FUND_Product' },
      { node_id: 'fc1', node_type: 'FUND_Class' },
    ];
    const edges: SubgraphEdge[] = [
      { edge_id: 'e1', edge_type: 'HAS_CLASS', source_node_id: 'fp1', target_node_id: 'fc1' },
    ];

    const elements = toCytoscapeElements(nodes, edges);
    const nodeElements = elements.filter((e) => e.group === 'nodes');
    const edgeElements = elements.filter((e) => e.group === 'edges');

    expect(nodeElements).toHaveLength(2);
    expect(edgeElements).toHaveLength(1);
    expect(nodeElements[0].data.id).toBe('fp1');
    expect(nodeElements[0].data.nodeType).toBe('FUND_Product');
    expect(edgeElements[0].data.source).toBe('fp1');
    expect(edgeElements[0].data.target).toBe('fc1');
  });

  it('returns empty array for empty input', () => {
    const elements = toCytoscapeElements([], []);
    expect(elements).toHaveLength(0);
  });

  it('master nodes get larger size', () => {
    const nodes: SubgraphNode[] = [
      { node_id: 'fp1', node_type: 'FUND_Product' },
      { node_id: 'fc1', node_type: 'FUND_Class' },
    ];
    const elements = toCytoscapeElements(nodes, []);
    const masterEl = elements.find((e) => e.data.id === 'fp1');
    const normalEl = elements.find((e) => e.data.id === 'fc1');

    expect(masterEl!.data.size as number).toBeGreaterThan(normalEl!.data.size as number);
  });

  it('preserves node properties', () => {
    const nodes: SubgraphNode[] = [
      { node_id: 'fp1', node_type: 'FUND_Product', properties: { name: '테스트' } },
    ];
    const elements = toCytoscapeElements(nodes, []);
    expect((elements[0].data.properties as Record<string, unknown>)?.name).toBe('테스트');
  });
});
