'use client';

import React, { useMemo } from 'react';
import dynamic from 'next/dynamic';
import { cn } from '@/lib/utils';
import { useAppContext } from '@/lib/context';
import { toCytoscapeElements } from '@/lib/graph-utils';
import { useGraphAnimation } from '@/lib/useGraphAnimation';
import { generateAnimationEvents } from '@/lib/graph-animation-events';
import { PipelineExplorer } from './PipelineExplorer';
import { GraphPlaceholder } from './GraphPlaceholder';
import { AnimationController } from './AnimationController';
import type { TraversalEvent } from '@/lib/types';

const GraphVisualizer = dynamic(
  () => import('./GraphVisualizer').then((m) => ({ default: m.GraphVisualizer })),
  { ssr: false, loading: () => <div className="flex h-full items-center justify-center text-muted-foreground text-sm">Loading graph...</div> },
);

export function GraphPanel() {
  const {
    rightPanelTab,
    setRightPanelTab,
    pipelineStages,
    rbacScope,
    activeSubgraph,
  } = useAppContext();

  const elements = useMemo(() => {
    if (!activeSubgraph || activeSubgraph.nodes.length === 0) return [];
    return toCytoscapeElements(activeSubgraph.nodes, activeSubgraph.edges);
  }, [activeSubgraph]);

  // Generate animation events from subgraph data
  const animationEvents: TraversalEvent[] = useMemo(() => {
    if (!activeSubgraph || activeSubgraph.nodes.length === 0) return [];
    return generateAnimationEvents(activeSubgraph.nodes, activeSubgraph.edges);
  }, [activeSubgraph]);

  const { status, currentHop, totalHops, speed, appliedEvents, play, pause, nextStep, reset, setSpeed } =
    useGraphAnimation(animationEvents);

  // Force Cytoscape remount when subgraph data changes
  const graphKey = useMemo(() => {
    if (!activeSubgraph) return 'empty';
    return `graph-${activeSubgraph.nodes.length}-${activeSubgraph.edges.length}-${Date.now()}`;
  }, [activeSubgraph]);

  const showPipelineTab = !rbacScope || rbacScope.can_view_trace !== false;
  const hasGraph = elements.length > 0;
  const hasAnimation = animationEvents.length > 0;

  return (
    <div className="flex h-full flex-col">
      {/* Tab bar — underline-style */}
      <div className="flex border-b shrink-0">
        <button
          onClick={() => setRightPanelTab('graph')}
          className={cn(
            'flex-1 px-3 py-2 text-xs font-medium transition-colors',
            rightPanelTab === 'graph'
              ? 'border-b-2 border-foreground text-foreground'
              : 'text-muted-foreground hover:text-foreground',
          )}
        >
          Knowledge Graph
        </button>
        {showPipelineTab && (
          <button
            onClick={() => setRightPanelTab('pipeline')}
            className={cn(
              'flex-1 px-3 py-2 text-xs font-medium transition-colors',
              rightPanelTab === 'pipeline'
                ? 'border-b-2 border-foreground text-foreground'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            Pipeline Explorer
          </button>
        )}
      </div>

      {/* Tab content */}
      <div className="flex-1 min-h-0">
        {rightPanelTab === 'graph' ? (
          <div data-testid="graph-tab" className="flex h-full flex-col">
            <div className="flex-1 min-h-0">
              {hasGraph ? (
                <GraphVisualizer key={graphKey} elements={elements} appliedEvents={appliedEvents} />
              ) : (
                <GraphPlaceholder />
              )}
            </div>
            {hasAnimation && (
              <div className="border-t p-2">
                <AnimationController
                  status={status}
                  currentHop={currentHop}
                  totalHops={totalHops}
                  speed={speed}
                  onPlay={play}
                  onPause={pause}
                  onNextStep={nextStep}
                  onReset={reset}
                  onSpeedChange={setSpeed}
                />
              </div>
            )}
          </div>
        ) : (
          <div data-testid="pipeline-tab" className="h-full">
            <PipelineExplorer stages={pipelineStages} />
          </div>
        )}
      </div>
    </div>
  );
}
