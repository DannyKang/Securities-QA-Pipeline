'use client';

import React from 'react';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

export function ResolveDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">진입점 해석 대기 중...</div>;

  const data = parseDetail(event.detail);
  const masterNodeIds = (data.master_node_ids as string[]) ?? [];
  const entryCount = (data.entry_count as number) ?? 0;

  return (
    <div className="space-y-3 p-4">
      <h3 className="text-sm font-semibold flex items-center gap-2">🔗 Entry Resolve</h3>

      {entryCount > 0 && (
        <div className="rounded-md border p-3 space-y-1.5">
          <div className="flex items-center gap-2 text-xs">
            <span className="text-muted-foreground">진입 노드 수:</span>
            <span className="font-bold text-blue-600">{entryCount}</span>
          </div>
        </div>
      )}

      {masterNodeIds.length > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">마스터 노드 ID</div>
          <div className="space-y-1">
            {masterNodeIds.map((id, i) => (
              <div key={i} className="flex items-center gap-2 text-xs">
                <span className="text-muted-foreground w-4 text-right shrink-0">{i + 1}</span>
                <span className="rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 font-mono text-[10px] text-amber-700 truncate">
                  {id}
                </span>
              </div>
            ))}
          </div>
          <div className="text-[10px] text-muted-foreground">
            검색 결과에서 도출된 마스터 노드가 에이전트 그래프 탐색의 시작점이 됩니다
          </div>
        </div>
      )}

      {masterNodeIds.length === 0 && entryCount === 0 && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '진입점 해석 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
