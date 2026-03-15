'use client';

import React from 'react';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

export function EmbeddingDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">임베딩 생성 대기 중...</div>;

  const data = parseDetail(event.detail);
  const model = (data.model as string) ?? '';
  const dimensions = (data.dimensions as number) ?? 0;
  const textLength = (data.text_length as number) ?? 0;

  return (
    <div className="space-y-3 p-4">
      <h3 className="text-sm font-semibold flex items-center gap-2">🔢 Embedding</h3>

      {model && (
        <div className="rounded-md border p-3 space-y-1.5">
          <div className="flex items-center gap-2 text-xs">
            <span className="text-muted-foreground">모델:</span>
            <span className="rounded bg-violet-50 border border-violet-200 px-1.5 py-0.5 font-medium text-violet-700">
              {model}
            </span>
          </div>
          {dimensions > 0 && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">차원:</span>
              <span className="font-medium">{dimensions.toLocaleString()}차원</span>
            </div>
          )}
          {textLength > 0 && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">입력 텍스트:</span>
              <span className="font-medium">{textLength}자</span>
            </div>
          )}
        </div>
      )}

      {dimensions > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">벡터 공간</div>
          <div className="grid grid-cols-2 gap-2">
            <div className="text-center">
              <div className="text-lg font-bold text-blue-600">{dimensions.toLocaleString()}</div>
              <div className="text-[10px] text-muted-foreground">차원</div>
            </div>
            <div className="text-center">
              <div className="text-lg font-bold text-emerald-600">{textLength}</div>
              <div className="text-[10px] text-muted-foreground">입력 길이</div>
            </div>
          </div>
          <div className="text-[10px] text-muted-foreground">
            OpenSearch Serverless k-NN 인덱스에서 코사인 유사도 기반 검색에 사용됩니다
          </div>
        </div>
      )}

      {!model && dimensions === 0 && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '임베딩 생성 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
