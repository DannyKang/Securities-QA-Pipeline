'use client';

import React from 'react';
import { cn } from '@/lib/utils';
import type { StageEvent } from '@/lib/types';

function parseDetail(detail?: string | null): Record<string, unknown> {
  if (!detail) return {};
  try { return JSON.parse(detail); } catch { return {}; }
}

const AGENT_ICONS: Record<string, string> = {
  fund_agent: '💰',
  corp_agent: '🏢',
  macro_agent: '📈',
};

const AGENT_LABELS: Record<string, string> = {
  fund_agent: 'Fund Agent',
  corp_agent: 'Corp Agent',
  macro_agent: 'Macro Agent',
};

interface AgentStatus {
  status: string;
  nodes?: number;
  edges?: number;
}

export function AgentDetail({ event }: { event?: StageEvent }) {
  if (!event) return <div className="text-sm text-muted-foreground p-4">에이전트 실행 대기 중...</div>;

  const data = parseDetail(event.detail);
  const agentStatuses = (data.agents as Record<string, AgentStatus>) ?? {};
  const executionOrder = (data.execution_order as string[]) ?? [];
  const totalAgents = (data.total_agents as number) ?? 0;

  // Show agents from executionOrder (backend-driven), falling back to all known agents
  const agentIds = executionOrder.length > 0
    ? executionOrder
    : Object.keys(agentStatuses);

  return (
    <div className="space-y-3 p-4">
      <h3 className="text-sm font-semibold flex items-center gap-2">🤖 Multi-Agent Orchestration</h3>

      <div className="rounded-md border p-3 space-y-2">
        <div className="text-xs font-medium text-muted-foreground">에이전트 상태</div>
        <div className="space-y-1.5">
          {agentIds.map((agentId) => {
            const status = agentStatuses[agentId];
            const isDone = status?.status === 'done';
            const isError = status?.status === 'error';

            return (
              <div key={agentId} className="flex items-center gap-2 text-xs">
                <span>{AGENT_ICONS[agentId] ?? '🤖'}</span>
                <span className="font-medium flex-1">{AGENT_LABELS[agentId] ?? agentId}</span>
                <span
                  className={cn(
                    'rounded-full px-2 py-0.5 text-[10px] font-medium',
                    isDone && 'bg-emerald-100 text-emerald-700',
                    isError && 'bg-red-100 text-red-700',
                    !isDone && !isError && 'bg-muted text-muted-foreground',
                  )}
                >
                  {isDone ? '완료' : isError ? '오류' : '대기'}
                </span>
                {status && (
                  <span className="text-muted-foreground text-right">
                    {status.nodes !== undefined && `${status.nodes}N`}
                    {status.edges !== undefined && ` ${status.edges}E`}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {executionOrder.length > 0 && (
        <div className="rounded-md border p-3 space-y-2">
          <div className="text-xs font-medium text-muted-foreground">실행 순서</div>
          <div className="flex items-center gap-1 flex-wrap text-xs">
            {executionOrder.map((agentId, i) => (
              <span key={i} className="inline-flex items-center gap-1">
                {i > 0 && <span className="text-muted-foreground">→</span>}
                <span className="rounded bg-blue-50 border border-blue-200 px-1.5 py-0.5 font-medium text-blue-700">
                  {AGENT_LABELS[agentId] ?? agentId}
                </span>
              </span>
            ))}
          </div>
        </div>
      )}

      {totalAgents > 0 && (
        <div className="text-xs text-muted-foreground">
          총 {totalAgents}개 에이전트 실행
        </div>
      )}

      {Object.keys(agentStatuses).length === 0 && executionOrder.length === 0 && (
        <div className="rounded-md border p-3 text-xs text-muted-foreground">
          {event.detail ?? '에이전트 실행 완료'}
        </div>
      )}

      {event.ms !== undefined && (
        <div className="text-right text-xs text-muted-foreground">{event.ms}ms</div>
      )}
    </div>
  );
}
