'use client';

import React from 'react';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

const INTENT_INFO: Record<string, { desc: string; template: string; targets: string[] }> = {
  // FUND_ Domain (7종)
  fund_performance: {
    desc: '펀드 수익률, 벤치마크 대비 성과 조회',
    template: 'performance_traverse',
    targets: ['FUND_Performance', 'FUND_Benchmark'],
  },
  fund_fee: {
    desc: '펀드 보수 및 수수료 구조 조회',
    template: 'fee_lookup',
    targets: ['FUND_Product', 'FUND_Class', 'FUND_Fee'],
  },
  fund_holding: {
    desc: '펀드 보유 종목 및 포트폴리오 분석',
    template: 'holding_traverse',
    targets: ['FUND_Product', 'FUND_Holding', 'CORP_Company'],
  },
  fund_risk: {
    desc: '펀드 위험 등급 및 리스크 분석',
    template: 'risk_lookup',
    targets: ['FUND_Product', 'FUND_Risk'],
  },
  fund_manager: {
    desc: '펀드 운용 매니저 및 운용사 정보',
    template: 'manager_lookup',
    targets: ['FUND_Product', 'FUND_Manager'],
  },
  fund_overview: {
    desc: '펀드 상품 개요 및 기본 정보 조회',
    template: 'fund_overview',
    targets: ['FUND_Product', 'FUND_Class', 'FUND_Strategy'],
  },
  fund_comparison: {
    desc: '복수 펀드 비교 분석',
    template: 'comparison_traverse',
    targets: ['FUND_Product', 'FUND_Performance', 'FUND_Fee'],
  },
  // CORP_ Domain (5종)
  corp_financial: {
    desc: '기업 재무지표 및 실적 분석',
    template: 'financial_traverse',
    targets: ['CORP_Company', 'CORP_FinancialMetric'],
  },
  corp_credit: {
    desc: '기업 신용등급 변동 및 전망 분석',
    template: 'credit_traverse',
    targets: ['CORP_CreditRating', 'CORP_CreditChange'],
  },
  corp_structure: {
    desc: '기업 그룹 구조 및 자회사 분석',
    template: 'structure_traverse',
    targets: ['CORP_Company', 'CORP_Subsidiary'],
  },
  corp_industry: {
    desc: '산업별 기업 분석 및 동종 비교',
    template: 'industry_traverse',
    targets: ['CORP_Company', 'CORP_Industry'],
  },
  corp_overview: {
    desc: '기업 개요 및 기본 정보 조회',
    template: 'corp_overview',
    targets: ['CORP_Company', 'CORP_Industry', 'CORP_CreditRating'],
  },
  // MACRO_ Domain (5종)
  macro_rate: {
    desc: '금리, 기준금리 관련 거시경제 지표',
    template: 'rate_lookup',
    targets: ['MACRO_Indicator', 'MACRO_Trend'],
  },
  macro_event: {
    desc: '거시경제 이벤트 및 정책 변동',
    template: 'event_lookup',
    targets: ['MACRO_Event', 'MACRO_Indicator'],
  },
  macro_spread: {
    desc: '신용스프레드 및 시장 리스크 지표',
    template: 'spread_traverse',
    targets: ['MACRO_CreditSpread', 'MACRO_Sector'],
  },
  macro_trend: {
    desc: '거시경제 추세 및 전망 분석',
    template: 'trend_traverse',
    targets: ['MACRO_Trend', 'MACRO_Indicator'],
  },
  macro_rating_status: {
    desc: '매크로 등급 현황 및 주간 리포트',
    template: 'rating_status_lookup',
    targets: ['MACRO_RatingChange', 'MACRO_WeeklyReport'],
  },
  // Cross-Domain (3종)
  cross_fund_macro: {
    desc: '펀드-매크로 연계 분석 (금리 영향 등)',
    template: 'cross_fund_macro_traverse',
    targets: ['FUND_Product', 'MACRO_Indicator', 'MACRO_Trend'],
  },
  cross_corp_macro: {
    desc: '기업-매크로 연계 분석 (경기 영향 등)',
    template: 'cross_corp_macro_traverse',
    targets: ['CORP_Company', 'MACRO_Indicator', 'MACRO_Event'],
  },
  cross_fund_corp: {
    desc: '펀드-기업 연계 분석 (보유종목 기업 분석)',
    template: 'cross_fund_corp_traverse',
    targets: ['FUND_Holding', 'CORP_Company', 'FUND_Product'],
  },
};

export function IntentDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">의도 분류 대기 중...</div>;

  const data = parseDetail(event.detail);
  const intent = (data.intent as string) ?? '';
  const intentLabel = (data.intent_label as string) ?? intent;
  const confidence = (data.confidence as number) ?? 0;
  const entities = (data.entities as { value: string; type: string }[]) ?? [];
  const domains = (data.domains as string[]) ?? [];
  const complexity = (data.complexity as string) ?? '';
  const isCrossDomain = (data.is_cross_domain as boolean) ?? false;
  const pct = Math.round(confidence * 100);
  const info = INTENT_INFO[intent];

  return (
    <div className="space-y-3 p-4">
      <h3 className="text-sm font-semibold flex items-center gap-2">🎯 Intent Classification</h3>

      <div className="rounded-md border p-3 space-y-2">
        <div className="text-sm font-medium">{intentLabel || '의도 분류 완료'}</div>
        {info && <div className="text-xs text-muted-foreground">{info.desc}</div>}
        {confidence > 0 && (
          <div className="flex items-center gap-2">
            <div className="flex-1 h-2 rounded-full bg-muted overflow-hidden">
              <div
                className="h-full rounded-full bg-emerald-500 transition-all"
                style={{ width: `${pct}%` }}
              />
            </div>
            <span className="text-xs font-medium w-10 text-right">{pct}%</span>
          </div>
        )}
      </div>

      {info && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">다음 단계 연결</div>
          <div className="flex items-center gap-1.5 flex-wrap text-xs">
            <span className="rounded bg-blue-50 border border-blue-200 px-1.5 py-0.5 font-medium text-blue-700">
              {intentLabel}
            </span>
            <span className="text-muted-foreground">→</span>
            <span className="rounded bg-violet-50 border border-violet-200 px-1.5 py-0.5 font-medium text-violet-700">
              {info.template}
            </span>
            <span className="text-muted-foreground">→</span>
            {info.targets.map((t, i) => (
              <span key={t} className="inline-flex items-center gap-1">
                {i > 0 && <span className="text-muted-foreground">,</span>}
                <span className="rounded bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 font-medium text-emerald-700">
                  {t}
                </span>
              </span>
            ))}
          </div>
          <div className="text-[10px] text-muted-foreground">
            의도 분류 결과가 그래프 탐색 템플릿과 조회 대상 노드를 결정합니다
          </div>
        </div>
      )}

      {entities.length > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">추출된 엔티티</div>
          <div className="space-y-1.5">
            {entities.map((e, i) => (
              <div key={i} className="flex items-start gap-2">
                <span className="inline-flex items-center gap-1 rounded-md bg-blue-50 border border-blue-200 px-2 py-0.5 text-xs shrink-0">
                  <span className="font-medium">{e.value}</span>
                  <span className="text-blue-400">|</span>
                  <span className="text-muted-foreground">{e.type}</span>
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {(domains.length > 0 || complexity || isCrossDomain) && (
        <div className="rounded-md border p-3 space-y-1.5">
          <div className="text-xs font-medium text-muted-foreground">분류 속성</div>
          {domains.length > 0 && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">도메인:</span>
              <div className="flex gap-1">
                {domains.map((d) => (
                  <span key={d} className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium">{d}</span>
                ))}
              </div>
            </div>
          )}
          {complexity && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">복잡도:</span>
              <span className="font-medium">{complexity}</span>
            </div>
          )}
          {isCrossDomain && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-amber-600">⚡</span>
              <span className="font-medium text-amber-700">크로스 도메인 쿼리</span>
            </div>
          )}
        </div>
      )}

      {!info && !entities.length && !domains.length && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '의도 분류 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
