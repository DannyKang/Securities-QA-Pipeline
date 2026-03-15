"use client";

import React, { createContext, useContext, useState, useCallback } from "react";
import type { Subgraph, StageEvent } from "./types";

interface AppState {
  scenarioId: string | null;
  activeSubgraph: Subgraph;
  pipelineStages: StageEvent[];
  executedQueries: string[];
  rightPanelTab: "graph" | "pipeline" | "queries";
}

interface AppContextValue extends AppState {
  setScenarioId: (id: string | null) => void;
  setActiveSubgraph: (sg: Subgraph) => void;
  setPipelineStages: (stages: StageEvent[]) => void;
  addPipelineStage: (stage: StageEvent) => void;
  setExecutedQueries: (queries: string[]) => void;
  setRightPanelTab: (tab: "graph" | "pipeline" | "queries") => void;
  resetAll: () => void;
}

const emptySubgraph: Subgraph = { nodes: [], edges: [] };

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [scenarioId, setScenarioId] = useState<string | null>(null);
  const [activeSubgraph, setActiveSubgraph] = useState<Subgraph>(emptySubgraph);
  const [pipelineStages, setPipelineStages] = useState<StageEvent[]>([]);
  const [executedQueries, setExecutedQueries] = useState<string[]>([]);
  const [rightPanelTab, setRightPanelTab] = useState<"graph" | "pipeline" | "queries">("graph");

  const addPipelineStage = useCallback((stage: StageEvent) => {
    setPipelineStages((prev) => [...prev, stage]);
  }, []);

  const resetAll = useCallback(() => {
    setScenarioId(null);
    setActiveSubgraph(emptySubgraph);
    setPipelineStages([]);
    setExecutedQueries([]);
    setRightPanelTab("graph");
  }, []);

  return (
    <AppContext.Provider
      value={{
        scenarioId,
        activeSubgraph,
        pipelineStages,
        executedQueries,
        rightPanelTab,
        setScenarioId,
        setActiveSubgraph,
        setPipelineStages,
        addPipelineStage,
        setExecutedQueries,
        setRightPanelTab,
        resetAll,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppContext must be used within AppProvider");
  return ctx;
}
