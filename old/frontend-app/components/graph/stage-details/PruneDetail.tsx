'use client';

import React from 'react';
import { cn } from '@/lib/utils';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

export function PruneDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">서브그래프 정제 대기 중...</div>;

  const data = parseDetail(event.detail);
  const nodesBefore = (data.nodes_before as number) ?? 0;
  const nodesAfter = (data.nodes_after as number) ?? 0;
  const edgesAfter = (data.edges_after as number) ?? 0;
  const pruned = nodesBefore > nodesAfter;
  const prunedCount = nodesBefore - nodesAfter;

  return (
    <div className="space-y-3 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold flex items-center gap-2">✂️ Subgraph Prune</h3>
        <span
          className={cn(
            'text-xs font-medium px-2 py-0.5 rounded-full',
            pruned ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700',
          )}
        >
          {pruned ? `${prunedCount}개 제거` : '전체 유지'}
        </span>
      </div>

      {nodesBefore > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">노드 변화</div>
          <div className="flex items-center gap-3">
            <div className="text-center flex-1">
              <div className="text-lg font-bold text-muted-foreground">{nodesBefore}</div>
              <div className="text-[10px] text-muted-foreground">정제 전</div>
            </div>
            <span className="text-muted-foreground">→</span>
            <div className="text-center flex-1">
              <div className={cn('text-lg font-bold', pruned ? 'text-amber-600' : 'text-emerald-600')}>
                {nodesAfter}
              </div>
              <div className="text-[10px] text-muted-foreground">정제 후</div>
            </div>
          </div>
          {nodesBefore > 0 && (
            <div className="h-2 rounded-full bg-muted overflow-hidden">
              <div
                className={cn('h-full rounded-full transition-all', pruned ? 'bg-amber-500' : 'bg-emerald-500')}
                style={{ width: `${Math.round((nodesAfter / nodesBefore) * 100)}%` }}
              />
            </div>
          )}
        </div>
      )}

      {edgesAfter > 0 && (
        <div className="rounded-md border p-3">
          <div className="flex items-center gap-2 text-xs">
            <span className="text-muted-foreground">유지된 관계:</span>
            <span className="font-bold text-blue-600">{edgesAfter}</span>
          </div>
        </div>
      )}

      {nodesBefore > 80 && (
        <div className="text-[10px] text-muted-foreground">
          BFS 기반 프루닝: 진입 노드 기준 최대 80개 노드로 제한하여 LLM 컨텍스트 윈도우를 최적화합니다
        </div>
      )}

      {nodesBefore === 0 && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '서브그래프 정제 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
