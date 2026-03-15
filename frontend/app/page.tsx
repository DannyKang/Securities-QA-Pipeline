"use client";

import { ChatPanel } from "@/components/chat/chat-panel";
import { GraphVisualizer } from "@/components/graph/graph-visualizer";
import { PipelineExplorer } from "@/components/graph/pipeline-explorer";
import { QueryViewer } from "@/components/graph/query-viewer";
import { useAppContext } from "@/lib/context";
import { Network, GitBranch, FileCode } from "lucide-react";

export default function Home() {
  const { rightPanelTab, setRightPanelTab } = useAppContext();

  return (
    <div className="flex h-screen flex-col">
      {/* Header */}
      <header className="flex h-12 shrink-0 items-center border-b px-4 bg-gradient-to-r from-slate-800 to-slate-700">
        <h1 className="text-base font-semibold text-white flex items-center gap-2">
          <span>📊</span>
          Securities QA Pipeline
        </h1>
        <span className="ml-3 rounded-full bg-slate-600 px-2 py-0.5 text-[10px] text-slate-300 font-medium">
          v2 · GraphRAG
        </span>
      </header>

      {/* Main layout */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left: Chat (45%) */}
        <div className="w-full md:w-[45%] border-r flex flex-col bg-white">
          <ChatPanel />
        </div>

        {/* Right: Graph/Pipeline (55%) – hidden on small screens */}
        <div className="hidden md:flex md:w-[55%] flex-col bg-slate-50">
          {/* Tab switcher */}
          <div className="flex border-b bg-white">
            <button
              onClick={() => setRightPanelTab("graph")}
              className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium transition-colors ${
                rightPanelTab === "graph"
                  ? "border-b-2 border-indigo-500 text-indigo-600"
                  : "text-gray-500 hover:text-gray-700"
              }`}
            >
              <Network size={15} />
              Knowledge Graph
            </button>
            <button
              onClick={() => setRightPanelTab("pipeline")}
              className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium transition-colors ${
                rightPanelTab === "pipeline"
                  ? "border-b-2 border-indigo-500 text-indigo-600"
                  : "text-gray-500 hover:text-gray-700"
              }`}
            >
              <GitBranch size={15} />
              Pipeline Explorer
            </button>
            <button
              onClick={() => setRightPanelTab("queries")}
              className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium transition-colors ${
                rightPanelTab === "queries"
                  ? "border-b-2 border-indigo-500 text-indigo-600"
                  : "text-gray-500 hover:text-gray-700"
              }`}
            >
              <FileCode size={15} />
              Queries
            </button>
          </div>

          {/* Content */}
          <div className="flex-1 overflow-auto">
            {rightPanelTab === "graph" ? (
              <GraphVisualizer />
            ) : rightPanelTab === "queries" ? (
              <QueryViewer />
            ) : (
              <PipelineExplorer />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
