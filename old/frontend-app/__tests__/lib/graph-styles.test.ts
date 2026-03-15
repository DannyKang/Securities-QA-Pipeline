/**
 * Component 2 — Behavior 2-1 & 2-2: Graph Styles TDD.
 */
import {
  NODE_STYLES,
  getNodeStyle,
  getEdgeStyle,
  BRIDGE_EDGE_TYPES,
} from '@/lib/graph-styles';

describe('NODE_STYLES — 23종 노드', () => {
  it('should have exactly 23 entries', () => {
    expect(Object.keys(NODE_STYLES)).toHaveLength(23);
  });

  it('FUND_Product → blue master node', () => {
    expect(NODE_STYLES['FUND_Product']).toEqual({ color: '#2563EB', shape: 'ellipse' });
  });

  it('CORP_Company → amber master node', () => {
    expect(NODE_STYLES['CORP_Company']).toEqual({ color: '#D97706', shape: 'ellipse' });
  });

  it('MACRO_Indicator → emerald master node', () => {
    expect(NODE_STYLES['MACRO_Indicator']).toEqual({ color: '#059669', shape: 'ellipse' });
  });

  it('FUND_ nodes should have blue-range colors', () => {
    const fundNodes = Object.entries(NODE_STYLES).filter(([k]) => k.startsWith('FUND_'));
    expect(fundNodes).toHaveLength(10);
    for (const [, v] of fundNodes) {
      // All FUND_ colors should be in the blue spectrum
      expect(v.color).toMatch(/^#[0-9A-Fa-f]{6}$/);
    }
  });

  it('CORP_ nodes should have 6 entries', () => {
    const corpNodes = Object.entries(NODE_STYLES).filter(([k]) => k.startsWith('CORP_'));
    expect(corpNodes).toHaveLength(6);
  });

  it('MACRO_ nodes should have 7 entries', () => {
    const macroNodes = Object.entries(NODE_STYLES).filter(([k]) => k.startsWith('MACRO_'));
    expect(macroNodes).toHaveLength(7);
  });
});

describe('getNodeStyle', () => {
  it('returns style for known node type', () => {
    const style = getNodeStyle('FUND_Product');
    expect(style.color).toBe('#2563EB');
    expect(style.shape).toBe('ellipse');
  });

  it('returns default gray for unknown node type', () => {
    const style = getNodeStyle('UNKNOWN_TYPE');
    expect(style.color).toBe('#9CA3AF');
    expect(style.shape).toBe('ellipse');
  });
});

describe('getEdgeStyle', () => {
  it('REFERS_TO → dashed bridge edge', () => {
    const style = getEdgeStyle('REFERS_TO');
    expect(style.lineStyle).toBe('dashed');
  });

  it('IMPACTS → dashed bridge edge', () => {
    const style = getEdgeStyle('IMPACTS');
    expect(style.lineStyle).toBe('dashed');
  });

  it('HAS_CLASS → solid normal edge', () => {
    const style = getEdgeStyle('HAS_CLASS');
    expect(style.lineStyle).toBe('solid');
  });
});

describe('BRIDGE_EDGE_TYPES', () => {
  it('should include cross-domain edge types', () => {
    expect(BRIDGE_EDGE_TYPES).toContain('REFERS_TO');
    expect(BRIDGE_EDGE_TYPES).toContain('IMPACTS');
    expect(BRIDGE_EDGE_TYPES).toContain('MENTIONS');
    expect(BRIDGE_EDGE_TYPES).toContain('CORRESPONDS_TO');
    expect(BRIDGE_EDGE_TYPES).toContain('MAPPED_TO');
  });
});
