import type { Subgraph } from "./types";
import type { ElementDefinition } from "cytoscape";

const LAYER_COLORS: Record<string, string> = {
  // Neptune Lexical Graph labels (with __ prefix)
  __Entity__: "#F59E0B",
  __Chunk__: "#9CA3AF",
  __Source__: "#3B82F6",
  __Topic__: "#EC4899",
  __Statement__: "#06B6D4",
  __Fact__: "#8B5CF6",
  // Friendly labels (without __)
  Source: "#3B82F6",
  Chunk: "#9CA3AF",
  Entity: "#F59E0B",
  Topic: "#EC4899",
  ETF: "#F97316",
  Stock: "#10B981",
  Index: "#8B5CF6",
  Company: "#06B6D4",
};

const LAYER_SHAPES: Record<string, string> = {
  __Source__: "rectangle",
  __Chunk__: "ellipse",
  __Topic__: "triangle",
  __Entity__: "diamond",
  __Statement__: "round-rectangle",
  __Fact__: "hexagon",
  Source: "rectangle",
  Chunk: "ellipse",
  Topic: "triangle",
};

function nodeColor(labels: string[]): string {
  for (const label of labels) {
    if (LAYER_COLORS[label]) return LAYER_COLORS[label];
  }
  return "#6B7280";
}

function nodeShape(labels: string[]): string {
  for (const label of labels) {
    if (LAYER_SHAPES[label]) return LAYER_SHAPES[label];
  }
  return "diamond";
}

/** Strip Neptune __ prefix/suffix from label for display. */
function friendlyLabel(raw: string): string {
  return raw.replace(/^__/, "").replace(/__$/, "");
}

/** Get a meaningful display label for a node. */
function nodeDisplayLabel(node: { properties: Record<string, unknown>; labels: string[]; node_id: string }): string {
  // Prefer 'value' (Neptune Lexical Graph), then 'name', then 'class'
  const val = (node.properties.value as string) || (node.properties.name as string);
  if (val) {
    // Truncate long labels for readability
    return val.length > 60 ? val.slice(0, 57) + "…" : val;
  }
  // For Chunk/Source nodes, show a snippet of content or the label type
  const content = node.properties.content as string;
  if (content) {
    return content.length > 40 ? content.slice(0, 37) + "…" : content;
  }
  const cls = node.properties.class as string;
  if (cls) return cls;
  // Fallback to friendly label type
  if (node.labels.length > 0) return friendlyLabel(node.labels[0]);
  return node.node_id.slice(-8);
}

/** Get a meaningful display label for an edge. */
function edgeDisplayLabel(edgeType: string): string {
  // Neptune edges like __RELATION__ → "RELATION", or keep as-is if no __ wrapper
  const cleaned = friendlyLabel(edgeType);
  return cleaned || edgeType;
}

export function subgraphToElements(sg: Subgraph): ElementDefinition[] {
  const elements: ElementDefinition[] = [];

  for (const node of sg.nodes) {
    elements.push({
      data: {
        id: node.node_id,
        label: nodeDisplayLabel(node),
        nodeLabels: node.labels,
        color: nodeColor(node.labels),
        shape: nodeShape(node.labels),
        ...node.properties,
      },
    });
  }

  for (const edge of sg.edges) {
    elements.push({
      data: {
        id: edge.edge_id,
        source: edge.source_id,
        target: edge.target_id,
        label: edgeDisplayLabel(edge.edge_type),
        isBridge: edge.edge_type === "BRIDGE",
      },
    });
  }

  return elements;
}

export const cytoscapeStylesheet = [
  {
    selector: "node",
    style: {
      label: "data(label)",
      "background-color": "data(color)",
      shape: "data(shape)",
      width: 45,
      height: 45,
      "font-size": 11,
      "text-valign": "bottom" as const,
      "text-margin-y": 6,
      "text-wrap": "wrap" as const,
      "text-max-width": "120px",
      color: "#1F2937",
    },
  },
  {
    selector: "edge",
    style: {
      label: "data(label)",
      "line-color": "#9CA3AF",
      "target-arrow-color": "#9CA3AF",
      "target-arrow-shape": "triangle" as const,
      "curve-style": "bezier" as const,
      "font-size": 8,
      color: "#6B7280",
      width: 1.5,
    },
  },
  {
    selector: "edge[?isBridge]",
    style: {
      "line-style": "dashed" as const,
      "line-color": "#D1D5DB",
    },
  },
];
