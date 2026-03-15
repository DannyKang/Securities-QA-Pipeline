import React from 'react';
import type { StageEvent } from '@/lib/types';
import { SecurityDetail } from './stage-details/SecurityDetail';
import { GlossaryDetail } from './stage-details/GlossaryDetail';
import { EmbeddingDetail } from './stage-details/EmbeddingDetail';
import { IntentDetail } from './stage-details/IntentDetail';
import { SearchDetail } from './stage-details/SearchDetail';
import { ResolveDetail } from './stage-details/ResolveDetail';
import { AgentDetail } from './stage-details/AgentDetail';
import { TraverseDetail } from './stage-details/TraverseDetail';
import { PruneDetail } from './stage-details/PruneDetail';
import { GenerateDetail } from './stage-details/GenerateDetail';
import { VerifyDetail } from './stage-details/VerifyDetail';
import { DefaultOverview } from './DefaultOverview';

interface DetailPanelProps {
  selectedStage: string | null;
  stages: StageEvent[];
}

const DETAIL_MAP: Record<string, React.ComponentType<{ event?: StageEvent }>> = {
  security: SecurityDetail,
  glossary: GlossaryDetail,
  embedding: EmbeddingDetail,
  intent: IntentDetail,
  search: SearchDetail,
  resolve: ResolveDetail,
  agent: AgentDetail,
  traverse: TraverseDetail,
  prune: PruneDetail,
  generate: GenerateDetail,
  verify: VerifyDetail,
};

export function DetailPanel({ selectedStage, stages }: DetailPanelProps) {
  if (!selectedStage) {
    return <DefaultOverview />;
  }

  const Component = DETAIL_MAP[selectedStage];
  if (!Component) {
    return <div className="text-sm text-muted-foreground p-2">{selectedStage} 상세 정보</div>;
  }

  // Use findLast to get the most recent event for this stage (latest query's data)
  const event = [...stages].reverse().find((s) => s.stage === selectedStage);
  return <Component event={event} />;
}
