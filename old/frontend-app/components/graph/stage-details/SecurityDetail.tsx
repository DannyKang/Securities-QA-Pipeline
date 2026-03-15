'use client';

import React from 'react';
import { cn } from '@/lib/utils';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

const CHECKS = [
  { key: 'gremlin_injection', label: 'Gremlin Injection 검사' },
  { key: 'prompt_injection', label: 'Prompt Injection 검사' },
  { key: 'rbac_validation', label: 'RBAC 권한 검증' },
];

export function SecurityDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">보안 검사 대기 중...</div>;

  const data = parseDetail(event.detail);
  const isBlocked = event.status === 'blocked';
  const persona = (data.persona as string) ?? '';
  const domains = (data.accessible_domains as string[]) ?? [];

  return (
    <div className="space-y-3 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold flex items-center gap-2">🛡️ Security Gate</h3>
        <span
          className={cn(
            'text-xs font-medium px-2 py-0.5 rounded-full',
            isBlocked ? 'bg-red-100 text-red-700' : 'bg-emerald-100 text-emerald-700',
          )}
        >
          {isBlocked ? '차단됨' : '통과'}
        </span>
      </div>

      {isBlocked && Boolean(data.reason) && (
        <div className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-700">
          차단 사유: {String(data.reason ?? '')}
        </div>
      )}

      <div className="rounded-md border p-3 space-y-1.5">
        <div className="text-xs font-medium text-muted-foreground">보안 체크리스트</div>
        {CHECKS.map((check) => (
          <div key={check.key} className="flex items-center gap-2 text-xs">
            <span className={isBlocked && data.failed_check === check.key ? 'text-red-600' : 'text-emerald-600'}>
              {isBlocked && data.failed_check === check.key ? '❌' : '✅'}
            </span>
            <span>{check.label}</span>
          </div>
        ))}
      </div>

      {persona && (
        <div className="rounded-md border p-3 space-y-1.5">
          <div className="text-xs font-medium text-muted-foreground">페르소나 정보</div>
          <div className="text-xs">
            <span className="rounded bg-blue-50 border border-blue-200 px-1.5 py-0.5 font-medium text-blue-700">
              {persona}
            </span>
          </div>
          {domains.length > 0 && (
            <div className="flex gap-1 flex-wrap mt-1">
              {domains.map((d) => (
                <span key={d} className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                  {d}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
