"use client";

import dynamic from "next/dynamic";
import { useAppContext } from "@/lib/context";
import { subgraphToElements, cytoscapeStylesheet } from "@/lib/graph-utils";

const CytoscapeComponent = dynamic(
  () =>
    import("cytoscape").then((cytoscapeMod) => {
      const cytoscape = cytoscapeMod.default;
      const fcose = require("cytoscape-fcose");
      cytoscape.use(fcose);
      return import("react-cytoscapejs");
    }),
  { ssr: false },
);

export function GraphVisualizer() {
  const { activeSubgraph } = useAppContext();

  if (!activeSubgraph.nodes.length) {
    return (
      <div className="flex h-full items-center justify-center text-gray-400">
        <div className="text-center space-y-2">
          <div className="text-3xl">🕸️</div>
          <p className="text-sm font-medium text-gray-500">Knowledge Graph</p>
          <p className="text-xs text-gray-400">
            질문을 입력하면 관련 지식 그래프가 표시됩니다
          </p>
        </div>
      </div>
    );
  }

  const elements = subgraphToElements(activeSubgraph);

  return (
    <div className="h-full w-full">
      <CytoscapeComponent
        elements={elements}
        stylesheet={cytoscapeStylesheet as any}
        layout={{
          name: "fcose" as any,
          animate: true,
          animationDuration: 500,
          nodeDimensionsIncludeLabels: true,
        }}
        style={{ width: "100%", height: "100%" }}
        userZoomingEnabled={true}
        userPanningEnabled={true}
        boxSelectionEnabled={false}
      />
    </div>
  );
}
