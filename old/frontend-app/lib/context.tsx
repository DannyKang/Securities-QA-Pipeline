'use client';

import React, { createContext, useContext, useState, useCallback } from 'react';
import type { SubgraphNode, SubgraphEdge, StageEvent, RbacScope } from './types';

interface Subgraph {
  nodes: SubgraphNode[];
  edges: SubgraphEdge[];
}

interface AppContextValue {
  persona: string;
  setPersona: (p: string) => void;

  scenarioId: string | undefined;
  setScenarioId: (id: string | undefined) => void;

  activeSubgraph: Subgraph | undefined;
  setActiveSubgraph: (sg: Subgraph | undefined) => void;

  activeTraversalEvents: unknown[] | undefined;
  setActiveTraversalEvents: (events: unknown[] | undefined) => void;

  pipelineStages: StageEvent[];
  setPipelineStages: (stages: StageEvent[]) => void;

  rbacScope: RbacScope | null;
  setRbacScope: (scope: RbacScope | null) => void;

  rightPanelTab: 'graph' | 'pipeline';
  setRightPanelTab: (tab: 'graph' | 'pipeline') => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [persona, setPersonaRaw] = useState<string>('analyst');
  const [scenarioId, setScenarioId] = useState<string | undefined>(undefined);
  const [activeSubgraph, setActiveSubgraph] = useState<Subgraph | undefined>(undefined);
  const [activeTraversalEvents, setActiveTraversalEvents] = useState<unknown[] | undefined>(undefined);
  const [pipelineStages, setPipelineStages] = useState<StageEvent[]>([]);
  const [rbacScope, setRbacScope] = useState<RbacScope | null>(null);
  const [rightPanelTab, setRightPanelTab] = useState<'graph' | 'pipeline'>('graph');

  const setPersona = useCallback((p: string) => {
    setPersonaRaw(p);
    // Behavior 3-3: persona 변경 시 리셋
    setScenarioId(undefined);
    setActiveSubgraph(undefined);
    setActiveTraversalEvents(undefined);
    setPipelineStages([]);
    setRbacScope(null);
  }, []);

  const value: AppContextValue = {
    persona, setPersona,
    scenarioId, setScenarioId,
    activeSubgraph, setActiveSubgraph,
    activeTraversalEvents, setActiveTraversalEvents,
    pipelineStages, setPipelineStages,
    rbacScope, setRbacScope,
    rightPanelTab, setRightPanelTab,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useAppContext(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useAppContext must be used within AppProvider');
  return ctx;
}
