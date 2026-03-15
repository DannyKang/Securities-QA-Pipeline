"use client";

import { useAppContext } from "@/lib/context";

export function QueryViewer() {
  const { executedQueries } = useAppContext();

  if (!executedQueries.length) {
    return (
      <div className="flex h-full items-center justify-center text-gray-400">
        <div className="text-center space-y-2">
          <div className="text-3xl">📝</div>
          <p className="text-sm font-medium text-gray-500">Executed Queries</p>
          <p className="text-xs text-gray-400">
            질문을 입력하면 실행된 Cypher 쿼리가 표시됩니다
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full p-4 space-y-3">
      <div className="flex items-center gap-2 shrink-0">
        <span className="text-sm font-semibold text-gray-700">
          📝 Executed Cypher Queries
        </span>
        <span className="text-[10px] text-gray-400 font-medium">
          {executedQueries.length}건
        </span>
      </div>

      <div className="flex-1 overflow-auto space-y-3">
        {executedQueries.map((query, idx) => (
          <div key={idx} className="rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center gap-2 px-3 py-1.5 border-b border-slate-100 bg-slate-50 rounded-t-lg">
              <span className="text-[10px] font-bold text-indigo-500 bg-indigo-50 px-1.5 py-0.5 rounded">
                #{idx + 1}
              </span>
              <span className="text-[10px] text-slate-400 font-medium">OpenCypher</span>
            </div>
            <pre className="p-3 text-xs font-mono text-slate-700 whitespace-pre-wrap break-all leading-relaxed overflow-x-auto">
              {formatCypher(query)}
            </pre>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Add line breaks before major Cypher keywords for readability. */
function formatCypher(query: string): string {
  return query
    .replace(/\s+(MATCH|WHERE|RETURN|LIMIT|AND|OR|WITH|ORDER BY|OPTIONAL MATCH)\s+/g, "\n$1 ")
    .trim();
}
