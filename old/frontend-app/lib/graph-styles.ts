/** 증권 3-도메인 23종 노드 스타일 + 엣지 스타일. */

export const NODE_STYLES: Record<string, { color: string; shape: string }> = {
  // FUND_ (10종) — blue 계열
  FUND_Product:        { color: '#2563EB', shape: 'ellipse' },
  FUND_Class:          { color: '#3B82F6', shape: 'round-rectangle' },
  FUND_Fee:            { color: '#60A5FA', shape: 'diamond' },
  FUND_Risk:           { color: '#93C5FD', shape: 'triangle' },
  FUND_Benchmark:      { color: '#3B82F6', shape: 'hexagon' },
  FUND_Strategy:       { color: '#60A5FA', shape: 'round-rectangle' },
  FUND_Holding:        { color: '#2563EB', shape: 'octagon' },
  FUND_Performance:    { color: '#93C5FD', shape: 'round-rectangle' },
  FUND_Manager:        { color: '#60A5FA', shape: 'ellipse' },
  FUND_Classification: { color: '#93C5FD', shape: 'round-rectangle' },

  // CORP_ (6종) — amber 계열
  CORP_Company:        { color: '#D97706', shape: 'ellipse' },
  CORP_Industry:       { color: '#F59E0B', shape: 'hexagon' },
  CORP_CreditRating:   { color: '#FBBF24', shape: 'diamond' },
  CORP_CreditChange:   { color: '#FCD34D', shape: 'triangle' },
  CORP_FinancialMetric:{ color: '#F59E0B', shape: 'round-rectangle' },
  CORP_Subsidiary:     { color: '#FBBF24', shape: 'round-rectangle' },

  // MACRO_ (7종) — emerald 계열
  MACRO_Indicator:     { color: '#059669', shape: 'ellipse' },
  MACRO_Trend:         { color: '#10B981', shape: 'round-rectangle' },
  MACRO_Event:         { color: '#34D399', shape: 'diamond' },
  MACRO_CreditSpread:  { color: '#6EE7B7', shape: 'hexagon' },
  MACRO_Sector:        { color: '#10B981', shape: 'round-rectangle' },
  MACRO_RatingChange:  { color: '#34D399', shape: 'triangle' },
  MACRO_WeeklyReport:  { color: '#059669', shape: 'octagon' },
};

const DEFAULT_NODE_STYLE = { color: '#9CA3AF', shape: 'ellipse' };

/** 브릿지 엣지 타입 (크로스 도메인). */
export const BRIDGE_EDGE_TYPES = [
  'REFERS_TO',
  'IMPACTS',
  'MENTIONS',
  'CORRESPONDS_TO',
  'MAPPED_TO',
];

/** 마스터 노드 (크기 확대 대상). */
export const MASTER_NODE_TYPES = ['FUND_Product', 'CORP_Company', 'MACRO_Indicator'];

export function getNodeStyle(nodeType: string): { color: string; shape: string } {
  return NODE_STYLES[nodeType] ?? DEFAULT_NODE_STYLE;
}

export function getEdgeStyle(edgeType: string): { color: string; lineStyle: string } {
  const isBridge = BRIDGE_EDGE_TYPES.includes(edgeType);
  const domain = edgeType.startsWith('HAS_') || edgeType.startsWith('IS_')
    ? '#93C5FD'
    : isBridge
      ? '#D1D5DB'
      : '#9CA3AF';

  return {
    color: domain,
    lineStyle: isBridge ? 'dashed' : 'solid',
  };
}
