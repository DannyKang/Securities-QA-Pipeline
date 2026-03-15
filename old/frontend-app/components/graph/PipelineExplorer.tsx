'use client';

import React, { useState } from 'react';
import type { StageEvent } from '@/lib/types';
import { PipelineTrack } from './PipelineTrack';
import { DetailPanel } from './DetailPanel';

interface PipelineExplorerProps {
  stages: StageEvent[];
}

export function PipelineExplorer({ stages }: PipelineExplorerProps) {
  const [selectedStage, setSelectedStage] = useState<string | null>(null);

  return (
    <div className="flex h-full flex-col">
      <div className="shrink-0 border-b">
        <PipelineTrack
          stages={stages}
          onStageSelect={setSelectedStage}
          selectedStage={selectedStage}
        />
      </div>
      <div className="flex-1 min-h-0 overflow-y-auto">
        <DetailPanel selectedStage={selectedStage} stages={stages} />
      </div>
    </div>
  );
}
