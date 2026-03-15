/**
 * Component 1 — Behavior 1-1: 증권 도메인 타입 정의 TDD.
 */
import type {
  SubgraphNode,
  SubgraphEdge,
  StageEvent,
  RbacScope,
  HallucinationResult,
  SourceReference,
  ScenarioCategory,
} from '@/lib/types';

describe('Types — SubgraphNode', () => {
  it('should define node_id and node_type as required', () => {
    const node: SubgraphNode = { node_id: 'fp1', node_type: 'FUND_Product' };
    expect(node.node_id).toBe('fp1');
    expect(node.node_type).toBe('FUND_Product');
  });

  it('should allow optional properties', () => {
    const node: SubgraphNode = {
      node_id: 'fp1',
      node_type: 'FUND_Product',
      properties: { name: '테스트펀드' },
    };
    expect(node.properties?.name).toBe('테스트펀드');
  });
});

describe('Types — SubgraphEdge', () => {
  it('should define all required fields', () => {
    const edge: SubgraphEdge = {
      edge_id: 'e1',
      edge_type: 'HAS_CLASS',
      source_node_id: 'fp1',
      target_node_id: 'fc1',
    };
    expect(edge.edge_type).toBe('HAS_CLASS');
    expect(edge.source_node_id).toBe('fp1');
  });
});

describe('Types — StageEvent', () => {
  it('should define stage, status, ms', () => {
    const ev: StageEvent = { stage: 'security', status: 'done', ms: 12 };
    expect(ev.stage).toBe('security');
    expect(ev.ms).toBe(12);
  });

  it('should allow optional detail', () => {
    const ev: StageEvent = { stage: 'security', status: 'blocked', ms: 5, detail: 'gremlin_injection' };
    expect(ev.detail).toBe('gremlin_injection');
  });
});

describe('Types — RbacScope', () => {
  it('should define accessible_node_types, accessible_domains, can_view_trace, can_view_sources', () => {
    const scope: RbacScope = {
      accessible_node_types: ['FUND_Product'],
      accessible_domains: ['FUND_'],
      can_view_trace: false,
      can_view_sources: true,
    };
    expect(scope.accessible_domains).toContain('FUND_');
    expect(scope.can_view_trace).toBe(false);
  });
});

describe('Types — HallucinationResult', () => {
  it('should define confidence_label and final_score', () => {
    const result: HallucinationResult = { confidence_label: 'high', final_score: 0.92 };
    expect(result.confidence_label).toBe('high');
    expect(result.final_score).toBeGreaterThan(0);
  });
});

describe('Types — SourceReference', () => {
  it('should define node_id, node_type, node_label, text', () => {
    const src: SourceReference = {
      node_id: 'fp1',
      node_type: 'FUND_Product',
      node_label: '테스트펀드',
      text: '{"fee_type":"총보수","rate":1.42}',
    };
    expect(src.text).toContain('fee_type');
  });
});

describe('Types — ScenarioCategory', () => {
  it('should accept valid categories', () => {
    const cats: ScenarioCategory[] = ['fund', 'corp', 'macro', 'cross_domain', 'security'];
    expect(cats).toHaveLength(5);
  });
});
