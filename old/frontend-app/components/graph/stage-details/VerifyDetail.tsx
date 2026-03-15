'use client';

import React from 'react';
import { cn } from '@/lib/utils';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

const LABEL_STYLES: Record<string, string> = {
  high: 'bg-emerald-100 text-emerald-700',
  medium: 'bg-amber-100 text-amber-700',
  low: 'bg-red-100 text-red-700',
};

export function VerifyDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">환각 검증 대기 중...</div>;

  const data = parseDetail(event.detail);
  const rawFaithfulness = (data.topo_faithfulness as number) ?? null;
  const validationStatus = (data.validation_status as string) ?? '';
  const confidenceLabel = (data.confidence_label as string) ?? '';
  const finalScore = (data.final_score as number) ?? null;
  const verifiedCount = (data.verified_claims as number) ?? null;
  const unverifiedCount = (data.unverified_claims as number) ?? null;

  const topoFaithfulness = rawFaithfulness ?? 0;
  const pct = Math.round(topoFaithfulness * 100);
  const finalPct = finalScore !== null ? Math.round(finalScore * 100) : null;

  const barColor =
    confidenceLabel === 'high' ? 'bg-emerald-500'
    : confidenceLabel === 'medium' ? 'bg-amber-500'
    : 'bg-red-500';

  return (
    <div className="space-y-3 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold flex items-center gap-2">✅ Verification</h3>
        {confidenceLabel && (
          <span
            className={cn(
              'text-xs font-medium px-2 py-0.5 rounded-full uppercase',
              LABEL_STYLES[confidenceLabel] ?? 'bg-muted text-muted-foreground',
            )}
          >
            {confidenceLabel}
          </span>
        )}
      </div>

      {rawFaithfulness !== null && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="text-muted-foreground">Topological Faithfulness</span>
            <span className="font-mono font-medium">{topoFaithfulness.toFixed(2)}</span>
          </div>
          <div className="h-2 rounded-full bg-muted overflow-hidden">
            <div
              className={cn('h-full rounded-full transition-all', barColor)}
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>
      )}

      {finalPct !== null && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="text-muted-foreground">Final Score</span>
            <span className="font-mono font-medium">{finalPct}%</span>
          </div>
          <div className="h-2 rounded-full bg-muted overflow-hidden">
            <div
              className={cn('h-full rounded-full transition-all', finalPct >= 90 ? 'bg-emerald-500' : finalPct >= 60 ? 'bg-amber-500' : 'bg-red-500')}
              style={{ width: `${finalPct}%` }}
            />
          </div>
        </div>
      )}

      {(verifiedCount !== null || unverifiedCount !== null) && (
        <div className="grid grid-cols-2 gap-2">
          {verifiedCount !== null && (
            <div className="rounded-md border p-3 text-center">
              <div className="text-lg font-bold text-emerald-600">{verifiedCount}</div>
              <div className="text-[10px] text-muted-foreground">검증된 주장</div>
            </div>
          )}
          {unverifiedCount !== null && (
            <div className="rounded-md border p-3 text-center">
              <div className="text-lg font-bold text-red-600">{unverifiedCount}</div>
              <div className="text-[10px] text-muted-foreground">미검증 주장</div>
            </div>
          )}
        </div>
      )}

      {(validationStatus || confidenceLabel) && (
        <div className="rounded-md border p-3 space-y-1.5">
          <div className="text-xs font-medium text-muted-foreground">3중 검증 체크리스트</div>
          {validationStatus && (
            <div className="flex items-center gap-2 text-xs">
              <span className="text-emerald-600">✅</span>
              <span>Layer 1: Query Source Flag — {validationStatus}</span>
            </div>
          )}
          {verifiedCount !== null && (
            <div className="flex items-center gap-2 text-xs">
              <span className={unverifiedCount === 0 ? 'text-emerald-600' : 'text-amber-600'}>
                {unverifiedCount === 0 ? '✅' : '⚠️'}
              </span>
              <span>Layer 2: Claim Verification — {verifiedCount}/{(verifiedCount ?? 0) + (unverifiedCount ?? 0)}</span>
            </div>
          )}
          {rawFaithfulness !== null && (
            <div className="flex items-center gap-2 text-xs">
              <span className={topoFaithfulness >= 0.5 ? 'text-emerald-600' : 'text-red-600'}>
                {topoFaithfulness >= 0.5 ? '✅' : '❌'}
              </span>
              <span>Layer 3: Topological Faithfulness — {pct}%</span>
            </div>
          )}
        </div>
      )}

      {rawFaithfulness === null && !validationStatus && !confidenceLabel && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '검증 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
