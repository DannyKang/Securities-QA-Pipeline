'use client';

import React from 'react';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

export function GenerateDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">답변 생성 대기 중...</div>;

  const data = parseDetail(event.detail);
  const model = (data.model as string) ?? '';
  const complexity = (data.complexity as string) ?? '';
  const contextNodes = (data.context_nodes as number) ?? 0;
  const contextEdges = (data.context_edges as number) ?? 0;
  const templateUsed = (data.template as string) ?? '';
  const isStreaming = event.status === 'streaming' || event.status === 'active';

  return (
    <div className="space-y-3 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold flex items-center gap-2">✍️ Response Generation</h3>
        {isStreaming && (
          <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-blue-100 text-blue-700 animate-pulse">
            Streaming...
          </span>
        )}
      </div>

      {(model || complexity) && (
        <div className="rounded-md border p-3 space-y-1.5">
          {model && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">모델:</span>
              <span className="rounded bg-violet-50 border border-violet-200 px-1.5 py-0.5 font-medium text-violet-700">
                {model}
              </span>
            </div>
          )}
          {complexity && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">복잡도:</span>
              <span className="font-medium">{complexity}</span>
            </div>
          )}
          {templateUsed && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">템플릿:</span>
              <span className="font-mono text-[10px]">{templateUsed}</span>
            </div>
          )}
        </div>
      )}

      {(contextNodes > 0 || contextEdges > 0) && (
        <div className="rounded-md border p-3 space-y-1.5">
          <div className="text-xs font-medium text-muted-foreground">컨텍스트 윈도우</div>
          <div className="grid grid-cols-2 gap-2">
            <div className="text-center">
              <div className="text-lg font-bold text-blue-600">{contextNodes}</div>
              <div className="text-[10px] text-muted-foreground">노드</div>
            </div>
            <div className="text-center">
              <div className="text-lg font-bold text-emerald-600">{contextEdges}</div>
              <div className="text-[10px] text-muted-foreground">관계</div>
            </div>
          </div>
        </div>
      )}

      {!model && !complexity && contextNodes === 0 && contextEdges === 0 && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '답변 생성 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
