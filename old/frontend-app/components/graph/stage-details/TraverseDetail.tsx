'use client';

import React, { useState } from 'react';
import { cn } from '@/lib/utils';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

const SOURCE_LABELS: Record<string, { label: string; desc: string; color: string }> = {
  template: {
    label: 'Template',
    desc: '사전 정의된 25개 Gremlin 템플릿에서 Intent 기반 매칭',
    color: 'bg-emerald-100 text-emerald-700',
  },
  comprehensive_fallback: {
    label: 'Comprehensive',
    desc: '네임스페이스 전체 탐색 폴백',
    color: 'bg-blue-100 text-blue-700',
  },
  dynamic_validated: {
    label: 'LLM Dynamic (Validated)',
    desc: 'Claude LLM이 T-Box 스키마 기반으로 생성 → 5종 규칙 검증 통과',
    color: 'bg-violet-100 text-violet-700',
  },
  dynamic_unvalidated: {
    label: 'LLM Dynamic (Unvalidated)',
    desc: 'Claude LLM 생성 쿼리 — Self-Healing 재시도 후에도 검증 미통과',
    color: 'bg-amber-100 text-amber-700',
  },
  neighborhood_fallback: {
    label: 'Neighborhood',
    desc: '1-hop 이웃 탐색 폴백 (최후 수단)',
    color: 'bg-orange-100 text-orange-700',
  },
  namespace: {
    label: 'Namespace Query',
    desc: '네임스페이스 격리 기반 직접 쿼리',
    color: 'bg-blue-100 text-blue-700',
  },
};

const CASCADE_STEPS = [
  { id: 'template', label: 'Template Routing', icon: '📋' },
  { id: 'comprehensive_fallback', label: 'Comprehensive', icon: '🔄' },
  { id: 'dynamic', label: 'LLM Generation', icon: '🤖' },
  { id: 'neighborhood_fallback', label: 'Neighborhood', icon: '🏠' },
];

interface QueryInfo {
  agent: string;
  template_id: string;
  query_source: string;
  gremlin: string;
  entry_nodes: string[];
}

export function TraverseDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">Gremlin 쿼리 생성 대기 중...</div>;

  const [expandedQuery, setExpandedQuery] = useState<number | null>(null);

  const data = parseDetail(event.detail);
  const querySource = (data.query_source as string) ?? '';
  const querySources = (data.query_sources as string[]) ?? [];
  const totalQueries = (data.total_queries as number) ?? 0;
  const queries = (data.queries as QueryInfo[]) ?? [];
  const cascadePath = (data.cascade_path as string) ?? '';

  const sourceInfo = SOURCE_LABELS[querySource] ?? SOURCE_LABELS[cascadePath];

  // Determine which cascade step was reached
  const cascadeStepReached = CASCADE_STEPS.findIndex((s) =>
    cascadePath.startsWith(s.id) || querySource.startsWith(s.id),
  );

  return (
    <div className="space-y-3 p-4">
      <h3 className="text-sm font-semibold flex items-center gap-2">⚡ Text-to-Gremlin</h3>

      {/* Query source badge */}
      {sourceInfo && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="flex items-center justify-between">
            <div className="text-xs font-medium text-muted-foreground">쿼리 생성 경로</div>
            <span className={cn('text-xs font-medium px-2 py-0.5 rounded-full', sourceInfo.color)}>
              {sourceInfo.label}
            </span>
          </div>
          <div className="text-[10px] text-muted-foreground">{sourceInfo.desc}</div>
        </div>
      )}

      {/* 4-stage cascade visualization */}
      <div className="rounded-md border p-3 space-y-2">
        <div className="text-xs font-medium text-muted-foreground">4단계 캐스케이드</div>
        <div className="space-y-1">
          {CASCADE_STEPS.map((step, idx) => {
            const isReached = idx <= cascadeStepReached;
            const isUsed = cascadePath.startsWith(step.id) || querySource.startsWith(step.id);
            return (
              <div key={step.id} className="flex items-center gap-2 text-xs">
                <span className={cn(
                  'w-4 h-4 flex items-center justify-center rounded-full text-[10px] font-bold',
                  isUsed ? 'bg-emerald-500 text-white' :
                  isReached ? 'bg-muted text-muted-foreground line-through' :
                  'bg-muted/50 text-muted-foreground/50',
                )}>
                  {idx + 1}
                </span>
                <span>{step.icon}</span>
                <span className={cn(
                  'font-medium',
                  isUsed ? 'text-emerald-700' :
                  isReached ? 'text-muted-foreground line-through' :
                  'text-muted-foreground/50',
                )}>
                  {step.label}
                </span>
                {isUsed && (
                  <span className="text-emerald-600 text-[10px]">← 선택됨</span>
                )}
                {isReached && !isUsed && (
                  <span className="text-muted-foreground text-[10px]">결과 없음</span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Generated queries */}
      {queries.length > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">
            실행된 Gremlin 쿼리 ({totalQueries}건)
          </div>
          <div className="space-y-2">
            {queries.map((q, i) => (
              <div key={i} className="rounded border bg-muted/30 overflow-hidden">
                <button
                  onClick={() => setExpandedQuery(expandedQuery === i ? null : i)}
                  className="w-full flex items-center gap-2 px-2 py-1.5 text-xs hover:bg-muted/50 transition-colors"
                >
                  <span className="text-muted-foreground shrink-0">#{i + 1}</span>
                  <span className="font-medium truncate flex-1 text-left">{q.template_id}</span>
                  <span className={cn(
                    'rounded-full px-1.5 py-0.5 text-[9px] font-medium shrink-0',
                    SOURCE_LABELS[q.query_source]?.color ?? 'bg-muted text-muted-foreground',
                  )}>
                    {SOURCE_LABELS[q.query_source]?.label ?? q.query_source}
                  </span>
                  <span className="text-muted-foreground text-[10px] shrink-0">
                    {expandedQuery === i ? '▲' : '▼'}
                  </span>
                </button>
                {expandedQuery === i && q.gremlin && (
                  <div className="border-t px-2 py-2">
                    <pre className="text-[10px] font-mono text-foreground/80 whitespace-pre-wrap break-all leading-relaxed">
                      {q.gremlin}
                    </pre>
                    {q.entry_nodes && q.entry_nodes.length > 0 && (
                      <div className="mt-1.5 flex gap-1 flex-wrap">
                        {q.entry_nodes.map((n) => (
                          <span key={n} className="rounded bg-amber-50 border border-amber-200 px-1 py-0.5 text-[9px] font-mono text-amber-700">
                            {n}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {queries.length === 0 && !sourceInfo && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? 'Gremlin 쿼리 생성 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
