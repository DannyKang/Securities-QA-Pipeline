"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useState } from "react";
import { ChevronDown, ChevronUp, ShieldCheck, AlertTriangle, XCircle } from "lucide-react";
import type { DonePayload, SourceReference } from "@/lib/types";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  done?: DonePayload;
}

const validationConfig: Record<string, { color: string; icon: React.ReactNode; emoji: string }> = {
  high: {
    color: "bg-emerald-50 text-emerald-700 border border-emerald-200",
    icon: <ShieldCheck size={13} />,
    emoji: "✅",
  },
  medium: {
    color: "bg-amber-50 text-amber-700 border border-amber-200",
    icon: <AlertTriangle size={13} />,
    emoji: "⚠️",
  },
  low: {
    color: "bg-red-50 text-red-700 border border-red-200",
    icon: <XCircle size={13} />,
    emoji: "❌",
  },
  skipped: {
    color: "bg-gray-50 text-gray-500 border border-gray-200",
    icon: null,
    emoji: "⏭️",
  },
};

const sourceTypeConfig: Record<string, { color: string; emoji: string; label: string }> = {
  rdb: { color: "bg-blue-50 text-blue-700 border-blue-200", emoji: "🗄️", label: "RDB" },
  graph: { color: "bg-purple-50 text-purple-700 border-purple-200", emoji: "🕸️", label: "Graph" },
  vector: { color: "bg-teal-50 text-teal-700 border-teal-200", emoji: "🔍", label: "Vector" },
};

export function MessageBubble({ message }: { message: ChatMessage }) {
  const [tracesOpen, setTracesOpen] = useState(false);

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] rounded-2xl rounded-br-md bg-indigo-500 text-white px-4 py-2.5 text-sm shadow-sm">
          {message.content}
        </div>
      </div>
    );
  }

  const validation = message.done?.validation;
  const sources = message.done?.sources || [];
  const dataSources = message.done?.data_sources_used || [];

  return (
    <div className="flex justify-start gap-2">
      {/* Avatar */}
      <div className="shrink-0 w-7 h-7 rounded-full bg-gradient-to-br from-slate-600 to-slate-800 flex items-center justify-center text-white text-xs mt-0.5">
        🤖
      </div>

      <div className="max-w-[88%] rounded-2xl rounded-bl-md bg-white border border-gray-100 px-4 py-3 text-sm shadow-sm space-y-2">
        {/* Loading state */}
        {!message.content && !message.done && (
          <div className="flex items-center gap-1.5 py-1">
            <span className="loading-dot" />
            <span className="loading-dot" />
            <span className="loading-dot" />
          </div>
        )}

        {/* Markdown answer */}
        {message.content && (
          <div className="md-body">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                table: ({ children }) => (
                  <div className="md-table-wrap">
                    <table>{children}</table>
                  </div>
                ),
              }}
            >
              {cleanCiteTags(message.content)}
            </ReactMarkdown>
          </div>
        )}

        {/* Data sources used */}
        {dataSources.length > 0 && (
          <div className="flex items-center gap-1.5 flex-wrap pt-1">
            {dataSources.map((ds) => {
              const cfg = sourceTypeConfig[ds] || { color: "bg-gray-50 text-gray-600 border-gray-200", emoji: "📦", label: ds };
              return (
                <span
                  key={ds}
                  className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${cfg.color}`}
                >
                  {cfg.emoji} {cfg.label}
                </span>
              );
            })}
          </div>
        )}

        {/* Validation badge */}
        {validation && (
          <div className="flex items-center gap-2 pt-1">
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                validationConfig[validation.confidence_label]?.color || validationConfig.skipped.color
              }`}
            >
              {validationConfig[validation.confidence_label]?.emoji}{" "}
              신뢰도: {validation.confidence_label.toUpperCase()} (
              {(validation.final_score * 100).toFixed(0)}%)
            </span>
          </div>
        )}

        {/* Sources toggle */}
        {sources.length > 0 && (
          <div className="pt-1">
            <button
              onClick={() => setTracesOpen(!tracesOpen)}
              className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-600 transition-colors"
            >
              {tracesOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
              📋 출처 ({sources.length})
            </button>
            {tracesOpen && (
              <div className="mt-2 space-y-1.5">
                {sources.map((src, idx) => (
                  <SourceCard key={idx} source={src} />
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function SourceCard({ source }: { source: SourceReference }) {
  const cfg = sourceTypeConfig[source.source_type] || { color: "bg-gray-50 text-gray-600 border-gray-200", emoji: "📦", label: source.source_type };
  const isRdb = source.source_type === "rdb";

  return (
    <div className="rounded-lg border border-gray-100 p-2 text-xs bg-gray-50/50">
      <div className="flex items-center gap-1.5 mb-1">
        <span className={`inline-flex items-center gap-0.5 rounded-full border px-1.5 py-0.5 font-medium text-[10px] ${cfg.color}`}>
          {cfg.emoji} {cfg.label}
        </span>
        {isRdb && (
          <span className="inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 font-medium text-[10px] bg-blue-50 text-blue-600 border border-blue-200">
            ⭐ Source of Truth
          </span>
        )}
        {source.table_name && (
          <span className="text-gray-400 text-[10px]">{source.table_name}</span>
        )}
      </div>
      <p className="text-gray-500 line-clamp-2 leading-relaxed">{source.text}</p>
    </div>
  );
}

function cleanCiteTags(text: string): string {
  return text
    .replace(/<<CITE:.*?>>/g, "")
    .replace(/\[출처:\s*([^\]]+)\]/g, "**[📌 출처: $1]**");
}
