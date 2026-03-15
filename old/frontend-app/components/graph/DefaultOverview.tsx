'use client';

import { cn } from '@/lib/utils';

/** T-Box v3 — 30 NodeTypes from tbox.py, counts from Neptune (live). */
const NODE_TYPES = [
  // FUND_ Domain (14 types, 132 nodes)
  { type: 'FUND_Product', count: 3, desc: '펀드 상품', primary: true, domain: 'fund' },
  { type: 'FUND_Class', count: 6, desc: '클래스 (수수료 구조별)', domain: 'fund' },
  { type: 'FUND_Fee', count: 29, desc: '수수료/보수', domain: 'fund' },
  { type: 'FUND_Performance', count: 37, desc: '기간별 수익률', domain: 'fund' },
  { type: 'FUND_Holding', count: 17, desc: '보유 종목', domain: 'fund' },
  { type: 'FUND_RiskFactor', count: 9, desc: '위험 요인 상세', domain: 'fund' },
  { type: 'FUND_Strategy', count: 7, desc: '투자 전략', domain: 'fund' },
  { type: 'FUND_Classification', count: 6, desc: '상품 유형 분류', domain: 'fund' },
  { type: 'FUND_Benchmark', count: 5, desc: '벤치마크 지수', domain: 'fund' },
  { type: 'FUND_CostProjection', count: 4, desc: '비용 추정', domain: 'fund' },
  { type: 'FUND_ProductFamily', count: 3, desc: '상품 라인업', domain: 'fund' },
  { type: 'FUND_Risk', count: 2, desc: '위험등급', domain: 'fund' },
  { type: 'FUND_HedgePolicy', count: 2, desc: '환헤지 정책', domain: 'fund' },
  { type: 'FUND_Manager', count: 2, desc: '운용 인력', domain: 'fund' },
  // CORP_ Domain (7 types, 420 nodes)
  { type: 'CORP_FinancialMetric', count: 336, desc: '재무지표', domain: 'corp' },
  { type: 'CORP_Company', count: 59, desc: '발행사/편입 기업', primary: true, domain: 'corp' },
  { type: 'CORP_Industry', count: 8, desc: '산업/업종', domain: 'corp' },
  { type: 'CORP_OperationalMetric', count: 7, desc: '운영 지표 (항공기 등)', domain: 'corp' },
  { type: 'CORP_Subsidiary', count: 5, desc: '자회사', domain: 'corp' },
  { type: 'CORP_CreditChange', count: 4, desc: '등급 변동 이력', domain: 'corp' },
  { type: 'CORP_CreditRating', count: 1, desc: '현재 신용등급', domain: 'corp' },
  // MACRO_ Domain (9 types, 537 nodes)
  { type: 'MACRO_Indicator', count: 209, desc: '거시 지표 (금리, GDP)', primary: true, domain: 'macro' },
  { type: 'MACRO_CreditSpread', count: 192, desc: '크레딧 스프레드', domain: 'macro' },
  { type: 'MACRO_InvestorFlow', count: 54, desc: '투자자별 수급', domain: 'macro' },
  { type: 'MACRO_RatingChange', count: 29, desc: '등급 변동 현황', domain: 'macro' },
  { type: 'MACRO_Sector', count: 20, desc: '채권 섹터 (공사채 등)', domain: 'macro' },
  { type: 'MACRO_Event', count: 15, desc: '경제 이벤트', domain: 'macro' },
  { type: 'MACRO_Trend', count: 14, desc: '시장 동향/추세', domain: 'macro' },
  { type: 'MACRO_WeeklyReport', count: 2, desc: '주간 크레딧 리포트', domain: 'macro' },
  { type: 'MACRO_Strategy', count: 2, desc: '투자 전략 권고', domain: 'macro' },
];

/** T-Box v3 — 34 EdgeTypes grouped by domain. */
const EDGE_GROUPS = [
  {
    label: 'FUND_ 도메인 내부',
    color: 'blue',
    edges: [
      { type: 'HAS_CLASS', path: 'Product → Class' },
      { type: 'HAS_FEE', path: 'Class → Fee' },
      { type: 'HAS_PERFORMANCE', path: 'Class → Performance' },
      { type: 'HAS_HOLDING', path: 'Product → Holding' },
      { type: 'HAS_STRATEGY', path: 'Product → Strategy' },
      { type: 'TRACKS_INDEX', path: 'Product → Benchmark' },
      { type: 'HAS_RISK', path: 'Product → Risk' },
      { type: 'HAS_RISK_FACTOR', path: 'Product → RiskFactor' },
      { type: 'HAS_HEDGE_POLICY', path: 'Product → HedgePolicy' },
      { type: 'HAS_COST_PROJECTION', path: 'Class → CostProjection' },
      { type: 'MANAGED_BY', path: 'Product → Manager' },
      { type: 'HAS_CLASSIFICATION', path: 'Product → Classification' },
      { type: 'BELONGS_TO_FAMILY', path: 'Product → ProductFamily' },
    ],
  },
  {
    label: 'CORP_ 도메인 내부',
    color: 'amber',
    edges: [
      { type: 'HAS_METRIC', path: 'Company → FinancialMetric' },
      { type: 'HAS_OPERATIONAL_METRIC', path: 'Company → OperationalMetric' },
      { type: 'HAS_RATING', path: 'Company → CreditRating' },
      { type: 'HAS_CREDIT_CHANGE', path: 'Company → CreditChange' },
      { type: 'HAS_SUBSIDIARY', path: 'Company → Subsidiary' },
      { type: 'BELONGS_TO', path: 'Company → Industry' },
      { type: 'PEER_OF', path: 'Company ↔ Company' },
    ],
  },
  {
    label: 'MACRO_ 도메인 내부',
    color: 'emerald',
    edges: [
      { type: 'HAS_SPREAD', path: 'Sector → CreditSpread' },
      { type: 'CONTAINS_RATING_CHANGE', path: 'WeeklyReport → RatingChange' },
      { type: 'RECOMMENDS_STRATEGY', path: 'WeeklyReport → Strategy' },
      { type: 'HAS_INVESTOR_FLOW', path: 'WeeklyReport → InvestorFlow' },
      { type: 'PUBLISHED_IN', path: 'Indicator/Event → WeeklyReport' },
      { type: 'SHOWS_TREND', path: 'Indicator → Trend' },
      { type: 'TRIGGERS', path: 'Event → Trend' },
    ],
  },
  {
    label: '크로스 도메인 브릿지',
    color: 'violet',
    edges: [
      { type: 'REFERS_TO', path: 'FUND_Holding → CORP_Company' },
      { type: 'CORRESPONDS_TO', path: 'MACRO_RatingChange → CORP_CreditChange' },
      { type: 'MENTIONS', path: 'MACRO_WeeklyReport → CORP_Company' },
      { type: 'IMPACTS', path: 'MACRO_Trend → CORP_Industry' },
      { type: 'MAPPED_TO', path: 'CORP_Industry → MACRO_Sector' },
      { type: 'SUBSIDIARY_HELD_BY', path: 'CORP_Subsidiary → FUND_Holding' },
    ],
  },
];

const DOMAINS = [
  { key: 'fund', label: 'FUND_', color: 'blue', count: 14, nodes: 132 },
  { key: 'corp', label: 'CORP_', color: 'amber', count: 7, nodes: 420 },
  { key: 'macro', label: 'MACRO_', color: 'emerald', count: 9, nodes: 537 },
];

const TOTAL_NODES = 1089;
const TOTAL_EDGES = 1104;
const MAX_COUNT = Math.max(...NODE_TYPES.filter((n) => n.count > 0).map((n) => n.count));

export function DefaultOverview() {
  return (
    <div className="flex h-full flex-col overflow-y-auto p-4 space-y-4">
      <div className="text-center space-y-1">
        <div className="text-sm font-semibold">증권 온톨로지 지식 그래프</div>
        <div className="flex items-center justify-center gap-4 text-xs text-muted-foreground">
          <span><span className="font-medium text-foreground">{TOTAL_NODES}</span> 노드</span>
          <span className="text-border">|</span>
          <span><span className="font-medium text-foreground">{TOTAL_EDGES}</span> 관계</span>
          <span className="text-border">|</span>
          <span><span className="font-medium text-foreground">30</span> 노드타입</span>
          <span className="text-border">|</span>
          <span><span className="font-medium text-foreground">34</span> 관계타입</span>
        </div>
      </div>

      {/* Cross-domain bridge visualization */}
      <div className="rounded-lg border bg-muted/20 p-3 space-y-2.5">
        <div className="text-[10px] font-medium text-muted-foreground text-center">크로스 도메인 탐색 경로</div>
        {/* Fund → Corp bridge */}
        <div className="flex items-center justify-center gap-1 text-[10px] flex-wrap">
          <span className="rounded bg-blue-100 border border-blue-300 px-1.5 py-0.5 font-bold text-blue-800">FUND_Product</span>
          <span className="text-muted-foreground">—HAS_HOLDING→</span>
          <span className="rounded bg-blue-50 border border-blue-200 px-1.5 py-0.5 text-blue-700">FUND_Holding</span>
          <span className="text-violet-500 font-bold">—REFERS_TO→</span>
          <span className="rounded bg-amber-100 border border-amber-300 px-1.5 py-0.5 font-bold text-amber-800">CORP_Company</span>
        </div>
        {/* Corp → Macro bridge */}
        <div className="flex items-center justify-center gap-1 text-[10px] flex-wrap">
          <span className="rounded bg-amber-100 border border-amber-300 px-1.5 py-0.5 font-bold text-amber-800">CORP_Company</span>
          <span className="text-muted-foreground">—HAS_CREDIT_CHANGE→</span>
          <span className="rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-amber-700">CORP_CreditChange</span>
          <span className="text-violet-500 font-bold">—CORRESPONDS_TO→</span>
          <span className="rounded bg-emerald-100 border border-emerald-300 px-1.5 py-0.5 text-emerald-700">MACRO_RatingChange</span>
        </div>
        {/* Macro report hub */}
        <div className="flex items-center justify-center gap-1 text-[10px] flex-wrap">
          <span className="rounded bg-emerald-100 border border-emerald-300 px-1.5 py-0.5 font-bold text-emerald-800">MACRO_WeeklyReport</span>
          <span className="text-violet-500 font-bold">—MENTIONS→</span>
          <span className="rounded bg-amber-100 border border-amber-300 px-1.5 py-0.5 font-bold text-amber-800">CORP_Company</span>
          <span className="text-muted-foreground ml-1">(+CONTAINS_RATING_CHANGE, RECOMMENDS_STRATEGY)</span>
        </div>
      </div>

      {/* Domain node type breakdown */}
      {DOMAINS.map((domain) => {
        const types = NODE_TYPES.filter((n) => n.domain === domain.key);
        const bgClass = domain.color === 'blue' ? 'bg-blue-50' : domain.color === 'amber' ? 'bg-amber-50' : 'bg-emerald-50';
        const barClass = domain.color === 'blue' ? 'bg-blue-500/60' : domain.color === 'amber' ? 'bg-amber-500/60' : 'bg-emerald-500/60';
        const primaryBarClass = domain.color === 'blue' ? 'bg-blue-400' : domain.color === 'amber' ? 'bg-amber-400' : 'bg-emerald-400';

        return (
          <div key={domain.key} className="rounded-lg border p-3 space-y-2">
            <div className="text-xs font-medium text-muted-foreground">{domain.label} 도메인 ({domain.count}종, {domain.nodes}노드)</div>
            <div className="space-y-1">
              {types.map((n) => (
                <div
                  key={n.type}
                  className={cn(
                    'flex items-center gap-2 text-xs rounded-md px-1.5 py-1',
                    n.primary && bgClass,
                    n.primary && 'border',
                  )}
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="font-medium">{n.type}</span>
                      {n.primary && (
                        <span className={cn('rounded px-1 text-[9px] font-medium', bgClass)}>hub</span>
                      )}
                      <span className="text-muted-foreground ml-auto shrink-0">
                        {n.count > 0 ? n.count : ''}
                      </span>
                    </div>
                    <div className="text-[10px] text-muted-foreground truncate">{n.desc}</div>
                  </div>
                  {n.count > 0 && (
                    <div className="w-12 shrink-0">
                      <div className="h-1.5 rounded-full bg-muted overflow-hidden">
                        <div
                          className={cn('h-full rounded-full', n.primary ? primaryBarClass : barClass)}
                          style={{ width: `${(n.count / MAX_COUNT) * 100}%` }}
                        />
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        );
      })}

      {/* Edge types grouped by domain */}
      <div className="rounded-lg border p-3 space-y-3">
        <div className="text-xs font-medium text-muted-foreground">관계 타입 (34종)</div>
        {EDGE_GROUPS.map((g) => {
          const dotClass = g.color === 'blue' ? 'bg-blue-400' : g.color === 'amber' ? 'bg-amber-400' : g.color === 'emerald' ? 'bg-emerald-400' : 'bg-violet-400';
          return (
            <div key={g.label} className="space-y-1">
              <div className="flex items-center gap-1.5 text-[10px] font-medium text-muted-foreground">
                <span className={cn('w-2 h-2 rounded-full', dotClass)} />
                {g.label} ({g.edges.length})
              </div>
              <div className="grid grid-cols-1 gap-y-0.5 pl-3.5">
                {g.edges.map((e) => (
                  <div key={e.type} className="flex items-center gap-1.5 text-[10px]">
                    <span className="font-mono text-muted-foreground">{e.type}</span>
                    <span className="text-muted-foreground/60 truncate">{e.path}</span>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      <div className="rounded-lg bg-muted/30 border p-3 space-y-1 text-center">
        <div className="text-[10px] text-muted-foreground">
          <span className="font-medium text-foreground">Neptune</span>(구조적 관계) +{' '}
          <span className="font-medium text-foreground">OpenSearch Serverless</span>(1,024d 벡터) 이중 저장
        </div>
        <div className="text-[10px] text-muted-foreground">
          Amazon Titan Embed V2 · Claude Sonnet (Bedrock)
        </div>
      </div>
    </div>
  );
}
