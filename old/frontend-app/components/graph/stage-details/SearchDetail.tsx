'use client';

import React from 'react';
import { cn } from '@/lib/utils';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

export function SearchDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">하이브리드 검색 대기 중...</div>;

  const data = parseDetail(event.detail);
  const strategy = (data.strategy as string) ?? 'hybrid';
  const vectorResults = (data.vector_results as number) ?? 0;
  const graphResults = (data.graph_results as number) ?? 0;
  const topResults = (data.top_results as { node_type: string; label: string; score: number }[]) ?? [];
  const entryNode = (data.entry_node as string) ?? '';

  return (
    <div className="space-y-3 p-4">
      <h3 className="text-sm font-semibold flex items-center gap-2">🔍 Hybrid Search</h3>

      <div className="rounded-md border p-3 space-y-2">
        <div className="text-xs font-medium text-muted-foreground">검색 전략</div>
        <div className="flex gap-2">
          {['vector', 'graph', 'hybrid'].map((s) => (
            <span
              key={s}
              className={cn(
                'rounded-full px-2 py-0.5 text-xs font-medium',
                strategy === s
                  ? 'bg-primary text-primary-foreground'
                  : 'bg-muted text-muted-foreground',
              )}
            >
              {s === 'vector' ? '벡터' : s === 'graph' ? '그래프' : '하이브리드'}
            </span>
          ))}
        </div>
      </div>

      {(vectorResults > 0 || graphResults > 0) && (
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded-md border p-3 text-center">
            <div className="text-lg font-bold text-blue-600">{vectorResults}</div>
            <div className="text-[10px] text-muted-foreground">벡터 검색 결과</div>
          </div>
          <div className="rounded-md border p-3 text-center">
            <div className="text-lg font-bold text-emerald-600">{graphResults}</div>
            <div className="text-[10px] text-muted-foreground">그래프 검색 결과</div>
          </div>
        </div>
      )}

      {entryNode && (
        <div className="rounded-md border p-3 space-y-1">
          <div className="text-xs font-medium text-muted-foreground">진입 노드</div>
          <span className="rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-xs font-medium text-amber-700">
            {entryNode}
          </span>
        </div>
      )}

      {topResults.length > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">상위 결과</div>
          <div className="space-y-1">
            {topResults.slice(0, 5).map((r, i) => (
              <div key={i} className="flex items-center gap-2 text-xs">
                <span className="text-muted-foreground w-4 text-right shrink-0">{i + 1}</span>
                <span className="rounded bg-muted px-1 py-0.5 text-[10px] font-mono shrink-0">{r.node_type}</span>
                <span className="flex-1 truncate font-medium">{r.label}</span>
                <span className="text-muted-foreground shrink-0">{(r.score * 100).toFixed(0)}%</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {!vectorResults && !graphResults && topResults.length === 0 && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '검색 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
