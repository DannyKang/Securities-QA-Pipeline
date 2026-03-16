"use client";

import { useAppContext } from "@/lib/context";

const QUERY_TYPE_CONFIG: Record<string, { label: string; color: string }> = {
  SQL: { label: "SQL", color: "text-blue-600 bg-blue-50" },
  Cypher: { label: "Cypher", color: "text-purple-600 bg-purple-50" },
  "Vector kNN": { label: "Vector kNN", color: "text-teal-600 bg-teal-50" },
  BM25: { label: "BM25 Keyword", color: "text-amber-600 bg-amber-50" },
};

function detectQueryType(query: string): { type: string; body: string } {
  if (query.startsWith("[SQL]")) return { type: "SQL", body: query.slice(5).trim() };
  if (query.startsWith("[Cypher]")) return { type: "Cypher", body: query.slice(8).trim() };
  if (query.startsWith("[Vector kNN]")) return { type: "Vector kNN", body: query.slice(12).trim() };
  if (query.startsWith("[BM25]")) return { type: "BM25", body: query.slice(6).trim() };
  // Legacy: untagged queries are Cypher (from agent traverse_graph)
  if (query.includes("MATCH") || query.includes("RETURN")) return { type: "Cypher", body: query };
  return { type: "SQL", body: query };
}

export function QueryViewer() {
  const { executedQueries } = useAppContext();

  if (!executedQueries.length) {
    return (
      <div className="flex h-full items-center justify-center text-gray-400">
        <div className="text-center space-y-2">
          <div className="text-3xl">📝</div>
          <p className="text-sm font-medium text-gray-500">Executed Queries</p>
          <p className="text-xs text-gray-400">
            질문을 입력하면 실행된 쿼리가 표시됩니다
          </p>
        </div>
      </div>
    );
  }

  // Group queries by type
  const parsed = executedQueries.map((q) => detectQueryType(q));
  const typeCounts: Record<string, number> = {};
  for (const p of parsed) {
    typeCounts[p.type] = (typeCounts[p.type] || 0) + 1;
  }

  return (
    <div className="flex flex-col h-full p-4 space-y-3">
      <div className="flex items-center gap-2 shrink-0 flex-wrap">
        <span className="text-sm font-semibold text-gray-700">
          📝 Executed Queries
        </span>
        <span className="text-[10px] text-gray-400 font-medium">
          {executedQueries.length}건
        </span>
        {Object.entries(typeCounts).map(([type, count]) => {
          const cfg = QUERY_TYPE_CONFIG[type] || { label: type, color: "text-gray-600 bg-gray-50" };
          return (
            <span key={type} className={`text-[10px] font-medium px-1.5 py-0.5 rounded ${cfg.color}`}>
              {cfg.label} {count}
            </span>
          );
        })}
      </div>

      <div className="flex-1 overflow-auto space-y-3">
        {parsed.map(({ type, body }, idx) => {
          const cfg = QUERY_TYPE_CONFIG[type] || { label: type, color: "text-gray-600 bg-gray-50" };
          return (
            <div key={idx} className="rounded-lg border border-slate-200 bg-white shadow-sm">
              <div className="flex items-center gap-2 px-3 py-1.5 border-b border-slate-100 bg-slate-50 rounded-t-lg">
                <span className="text-[10px] font-bold text-indigo-500 bg-indigo-50 px-1.5 py-0.5 rounded">
                  #{idx + 1}
                </span>
                <span className={`text-[10px] font-medium px-1.5 py-0.5 rounded ${cfg.color}`}>
                  {cfg.label}
                </span>
              </div>
              <pre className="p-3 text-xs font-mono text-slate-700 whitespace-pre-wrap break-all leading-relaxed overflow-x-auto">
                {type === "Cypher" ? formatCypher(body) : formatSQL(body)}
              </pre>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function formatCypher(query: string): string {
  return query
    .replace(/\s+(MATCH|WHERE|RETURN|LIMIT|AND|OR|WITH|ORDER BY|OPTIONAL MATCH)\s+/g, "\n$1 ")
    .trim();
}

function formatSQL(query: string): string {
  return query
    .replace(/\s+(SELECT|FROM|WHERE|ORDER BY|LIMIT|AND|OR|JOIN|LEFT JOIN|INNER JOIN|GROUP BY|HAVING)\s+/gi, "\n$1 ")
    .trim();
}
