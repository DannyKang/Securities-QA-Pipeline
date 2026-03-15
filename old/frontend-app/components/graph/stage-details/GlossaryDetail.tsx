'use client';

import React from 'react';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

export function GlossaryDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">용어 확장 대기 중...</div>;

  const data = parseDetail(event.detail);
  const originalQuery = (data.original_query as string) ?? '';
  const expandedQuery = (data.expanded_query as string) ?? '';
  const synonyms = (data.synonyms as Record<string, string>) ?? {};
  const entities = (data.entities as string[]) ?? [];

  return (
    <div className="space-y-3 p-4">
      <h3 className="text-sm font-semibold flex items-center gap-2">📖 Glossary Expansion</h3>

      {(originalQuery || expandedQuery) && (
        <div className="rounded-md border p-3 space-y-2">
          {originalQuery && (
            <div className="text-xs">
              <span className="text-muted-foreground">원본 쿼리: </span>
              <span className="font-medium">{originalQuery}</span>
            </div>
          )}
          {expandedQuery && (
            <div className="text-xs">
              <span className="text-muted-foreground">확장 쿼리: </span>
              <span className="font-medium text-blue-700">{expandedQuery}</span>
            </div>
          )}
        </div>
      )}

      {Object.keys(synonyms).length > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">동의어 매핑</div>
          <div className="flex gap-1.5 flex-wrap">
            {Object.entries(synonyms).map(([from, to]) => (
              <div key={from} className="inline-flex items-center gap-1 text-[10px]">
                <span className="rounded bg-muted px-1.5 py-0.5 font-medium">{from}</span>
                <span className="text-muted-foreground">→</span>
                <span className="rounded bg-blue-50 border border-blue-200 px-1.5 py-0.5 font-medium text-blue-700">{String(to)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {entities.length > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">추출 엔티티</div>
          <div className="flex gap-1 flex-wrap">
            {entities.map((e) => (
              <span key={e} className="rounded bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 text-xs font-medium text-emerald-700">
                {e}
              </span>
            ))}
          </div>
        </div>
      )}

      {!originalQuery && !expandedQuery && Object.keys(synonyms).length === 0 && entities.length === 0 && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '용어 확장 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
