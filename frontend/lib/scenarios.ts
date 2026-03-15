import type { Scenario } from "./types";

export const scenarios: Scenario[] = [
  // ETF
  {
    id: "etf_fee",
    category: "etf",
    label: "💰 수수료 조회",
    query: "TIGER 미국S&P500 수수료 얼마야?",
  },
  {
    id: "etf_performance",
    category: "etf",
    label: "📊 수익률 조회",
    query: "TIGER 미국S&P500 수익률 알려줘",
  },
  {
    id: "etf_holdings",
    category: "etf",
    label: "📋 보유종목 조회",
    query: "TIGER 미국S&P500 보유종목 상위 10개 알려줘",
  },
  {
    id: "etf_strategy",
    category: "etf",
    label: "🎯 운용전략 분석",
    query: "TIGER 미국S&P500 운용전략을 분석해줘",
  },
  {
    id: "etf_compare",
    category: "etf",
    label: "⚖️ 상품 비교",
    query: "TIGER 미국S&P500 vs KODEX 미국S&P500 비교해줘",
  },
  {
    id: "etf_overview",
    category: "etf",
    label: "📄 상품 개요",
    query: "TIGER 미국나스닥100 상품 정보 알려줘",
  },
  // Graph – 운용전략 (GRAPH routing)
  {
    id: "graph_strategy_covered_call",
    category: "graph",
    label: "🕸️ 커버드콜 투자전략",
    query: "TIGER NVDA-UST 커버드콜 ETF는 어떤 투자전략을 사용해?",
  },
  {
    id: "graph_strategy_dividend",
    category: "graph",
    label: "🕸️ 배당 운용전략",
    query: "TIGER 미국배당다우존스 커버드콜 ETF의 운용전략을 설명해줘",
  },
  {
    id: "graph_strategy_consumer",
    category: "graph",
    label: "🕸️ 소비트렌드 섹터",
    query: "TIGER 미국소비트렌드 ETF는 어떤 섹터에 투자해?",
  },
  // Graph – 리스크 (HYBRID routing, includes Graph)
  {
    id: "graph_risk_nvda",
    category: "graph",
    label: "⚠️ 커버드콜 리스크",
    query: "TIGER NVDA-UST 커버드콜 ETF의 주요 위험요인은 뭐야?",
  },
  {
    id: "graph_risk_bond",
    category: "graph",
    label: "⚠️ 회사채 리스크",
    query: "TIGER 26-04 회사채 ETF의 리스크를 알려줘",
  },
  // Graph – 추적지수/비교
  {
    id: "graph_index_tracking",
    category: "graph",
    label: "📐 추적지수 조회",
    query: "TIGER 미국배당다우존스 커버드콜이 추적하는 지수는 뭐야?",
  },
  {
    id: "graph_compare_strategy",
    category: "graph",
    label: "⚖️ 전략 비교",
    query: "TIGER 미국배당다우존스 커버드콜과 TIGER NVDA-UST 커버드콜의 투자전략 차이점은?",
  },
];

export const categoryLabels: Record<string, string> = {
  etf: "ETF",
  graph: "Graph",
  fund: "펀드",
  bond: "채권",
};

export const categoryEmojis: Record<string, string> = {
  etf: "📈",
  graph: "🕸️",
  fund: "💼",
  bond: "🏛️",
};

export const categoryColors: Record<string, string> = {
  etf: "bg-orange-50 text-orange-700 border-orange-300 shadow-sm",
  graph: "bg-purple-50 text-purple-700 border-purple-300 shadow-sm",
  fund: "bg-blue-50 text-blue-700 border-blue-300 shadow-sm",
  bond: "bg-emerald-50 text-emerald-700 border-emerald-300 shadow-sm",
};
