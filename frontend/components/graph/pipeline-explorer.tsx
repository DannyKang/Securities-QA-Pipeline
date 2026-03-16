"use client";

import { useState } from "react";
import { useAppContext } from "@/lib/context";
import type { StageEvent } from "@/lib/types";

const STAGE_ORDER = [
  "security",
  "glossary",
  "embedding",
  "intent_routing",
  "multi_search",
  "fusion",
  "agent",
  "refine",
  "generate",
  "verify",
];

const STAGE_CONFIG: Record<string, { label: string; emoji: string; description: string }> = {
  security: { label: "Security", emoji: "🛡️", description: "보안 필터 (Injection 탐지)" },
  glossary: { label: "Glossary", emoji: "📖", description: "용어 확장 + 동의어 수집" },
  embedding: { label: "Embedding", emoji: "🧬", description: "질의 벡터화 (Titan Embed v2)" },
  intent_routing: { label: "Intent+Routing", emoji: "🎯", description: "의도 분류 + 데이터소스 라우팅" },
  multi_search: { label: "Multi-Search", emoji: "🔎", description: "다중 소스 검색 (RDB/Graph/Vector/BM25)" },
  fusion: { label: "Fusion", emoji: "🔗", description: "RDB 우선 결과 통합 + RRF" },
  agent: { label: "Agent", emoji: "🤖", description: "도메인 에이전트 실행" },
  refine: { label: "Refine", emoji: "✨", description: "컨텍스트 정제 + 크기 제한" },
  generate: { label: "Generate", emoji: "💬", description: "LLM 답변 생성 (스트리밍)" },
  verify: { label: "Verify", emoji: "✅", description: "환각 검증 (3계층)" },
};

const statusStyles: Record<string, string> = {
  done: "bg-emerald-500 text-white shadow-sm",
  pass: "bg-emerald-500 text-white shadow-sm",
  blocked: "bg-red-500 text-white shadow-sm",
  fail: "bg-red-500 text-white shadow-sm",
  active: "bg-indigo-500 text-white animate-pulse shadow-md",
  pending: "bg-gray-100 text-gray-400 border border-gray-200",
};

export function PipelineExplorer() {
  const { pipelineStages } = useAppContext();
  const [selectedStage, setSelectedStage] = useState<string | null>(null);

  const stageMap = new Map<string, StageEvent>();
  for (const s of pipelineStages) {
    stageMap.set(s.stage, s);
  }

  const selectedEvent = selectedStage ? stageMap.get(selectedStage) : null;
  const totalMs = pipelineStages.reduce((sum, s) => sum + (s.ms || 0), 0);

  return (
    <div className="flex flex-col h-full p-4">
      {/* Pipeline track */}
      <div className="shrink-0 mb-4">
        <div className="flex items-center gap-2 mb-3">
          <span className="text-sm font-semibold text-gray-700">Pipeline</span>
          {pipelineStages.length > 0 && (
            <span className="text-[10px] text-gray-400 font-medium">
              {pipelineStages.length}/10 · {totalMs}ms
            </span>
          )}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {STAGE_ORDER.map((stage, idx) => {
            const event = stageMap.get(stage);
            const status = event?.status || "pending";
            const style = statusStyles[status] || statusStyles.pending;
            const config = STAGE_CONFIG[stage];
            const clickable = event && (status === "done" || status === "pass" || status === "blocked" || status === "fail");

            return (
              <div key={stage} className="flex items-center">
                <button
                  onClick={() => clickable && setSelectedStage(selectedStage === stage ? null : stage)}
                  disabled={!clickable}
                  className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition-all ${style} ${
                    clickable ? "cursor-pointer hover:opacity-80 hover:scale-[1.02]" : "cursor-default"
                  } ${selectedStage === stage ? "ring-2 ring-indigo-400 ring-offset-1" : ""}`}
                >
                  <span className="mr-0.5">{config.emoji}</span>
                  {config.label}
                  {event?.ms !== undefined && (status === "done" || status === "blocked") && (
                    <span className="ml-1 opacity-60 text-[10px]">{event.ms}ms</span>
                  )}
                </button>
                {idx < STAGE_ORDER.length - 1 && (
                  <span className="mx-0.5 text-gray-300 text-[10px]">&rsaquo;</span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Detail panel */}
      <div className="flex-1 overflow-auto rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
        {selectedEvent ? (
          <StageDetail stage={selectedStage!} event={selectedEvent} />
        ) : pipelineStages.length > 0 ? (
          <div className="space-y-3">
            <p className="text-sm font-medium text-gray-700">
              파이프라인 실행 완료
            </p>
            <p className="text-xs text-gray-500">
              총 {pipelineStages.length}개 단계 · {totalMs}ms 소요
            </p>
            <p className="text-xs text-gray-400">
              단계를 클릭하면 근거 데이터를 볼 수 있습니다.
            </p>
            <div className="grid grid-cols-2 gap-2 mt-3">
              {pipelineStages.map((s) => {
                const config = STAGE_CONFIG[s.stage];
                return (
                  <button
                    key={s.stage}
                    onClick={() => setSelectedStage(s.stage)}
                    className="flex items-center gap-2 rounded-lg border border-gray-100 p-2 text-left hover:bg-gray-50 transition-colors"
                  >
                    <span className="text-base">{config?.emoji}</span>
                    <div>
                      <div className="text-xs font-medium text-gray-700">{config?.label}</div>
                      <div className="text-[10px] text-gray-400">{s.ms}ms</div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="text-center mt-12 space-y-2">
            <div className="text-3xl">🔬</div>
            <p className="text-sm text-gray-500 font-medium">Pipeline Explorer</p>
            <p className="text-xs text-gray-400">
              질문을 입력하면 10단계 파이프라인 실행 과정이 표시됩니다
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

/* ================================================================== */
/* Stage Detail with Evidence                                         */
/* ================================================================== */

function StageDetail({ stage, event }: { stage: string; event: StageEvent }) {
  const config = STAGE_CONFIG[stage];
  const ev = (event.evidence || {}) as Record<string, unknown>;

  return (
    <div className="space-y-3 text-sm">
      {/* Header */}
      <div className="flex items-center gap-2">
        <span className="text-lg">{config?.emoji}</span>
        <span className="font-semibold text-gray-800">{config?.label || stage}</span>
        <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
          event.status === "done" || event.status === "pass"
            ? "bg-emerald-50 text-emerald-700"
            : event.status === "blocked" || event.status === "fail"
              ? "bg-red-50 text-red-700"
              : "bg-gray-100 text-gray-500"
        }`}>
          {event.status === "done" ? "완료" : event.status === "blocked" ? "차단" : event.status}
        </span>
        <span className="text-gray-400 text-xs">{event.ms}ms</span>
      </div>
      <p className="text-xs text-gray-500">{config?.description}</p>

      {/* Stage-specific evidence */}
      {stage === "security" && <SecurityEvidence ev={ev} />}
      {stage === "glossary" && <GlossaryEvidence ev={ev} />}
      {stage === "embedding" && <EmbeddingEvidence ev={ev} />}
      {stage === "intent_routing" && <IntentEvidence ev={ev} />}
      {stage === "multi_search" && <SearchEvidence ev={ev} />}
      {stage === "fusion" && <FusionEvidence ev={ev} />}
      {stage === "agent" && <AgentEvidence ev={ev} />}
      {stage === "refine" && <RefineEvidence ev={ev} />}
      {stage === "generate" && <GenerateEvidence ev={ev} />}
      {stage === "verify" && <VerifyEvidence ev={ev} />}

      {/* Fallback: raw detail */}
      {!event.evidence && event.detail && (
        <pre className="rounded-lg bg-slate-50 border border-slate-100 p-3 text-xs font-mono whitespace-pre-wrap text-slate-600">
          {event.detail}
        </pre>
      )}
    </div>
  );
}

/* ================================================================== */
/* Per-stage Evidence Components                                      */
/* ================================================================== */

function EvidenceSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg bg-slate-50 border border-slate-100 p-3 space-y-1.5">
      <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">{title}</div>
      {children}
    </div>
  );
}

function KVRow({ label, value, mono }: { label: string; value: string | number | undefined | null; mono?: boolean }) {
  if (value === undefined || value === null || value === "") return null;
  return (
    <div className="flex gap-2 text-xs">
      <span className="text-slate-500 shrink-0 w-24">{label}</span>
      <span className={`text-slate-700 break-all ${mono ? "font-mono text-[11px]" : ""}`}>{String(value)}</span>
    </div>
  );
}

function TagList({ items, color = "indigo" }: { items: string[]; color?: string }) {
  if (!items.length) return <span className="text-xs text-gray-400">-</span>;
  const cls = color === "emerald" ? "bg-emerald-50 text-emerald-700 border-emerald-200"
    : color === "amber" ? "bg-amber-50 text-amber-700 border-amber-200"
    : "bg-indigo-50 text-indigo-700 border-indigo-200";
  return (
    <div className="flex flex-wrap gap-1">
      {items.map((t, i) => (
        <span key={i} className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${cls}`}>{t}</span>
      ))}
    </div>
  );
}

/* ---- Security ---- */
function SecurityEvidence({ ev }: { ev: Record<string, unknown> }) {
  const checks = (ev.checks as string[]) || [];
  return (
    <EvidenceSection title="Security Check">
      <KVRow label="입력 쿼리" value={ev.input_query as string} />
      <KVRow label="입력 길이" value={`${ev.input_length}자`} />
      <KVRow label="결과" value={ev.result as string} />
      <KVRow label="사유" value={ev.reason as string} />
      <div className="flex gap-2 text-xs mt-1">
        <span className="text-slate-500 shrink-0 w-24">검사 항목</span>
        <TagList items={checks} color="emerald" />
      </div>
    </EvidenceSection>
  );
}

/* ---- Glossary ---- */
function GlossaryEvidence({ ev }: { ev: Record<string, unknown> }) {
  const synonyms = (ev.synonyms_applied as string[]) || [];
  const bm25 = (ev.bm25_synonyms as string[]) || [];
  return (
    <div className="space-y-2">
      <EvidenceSection title="Query Expansion">
        <KVRow label="원본 쿼리" value={ev.original_query as string} />
        <KVRow label="확장 쿼리" value={ev.expanded_query as string} mono />
      </EvidenceSection>
      {synonyms.length > 0 && (
        <EvidenceSection title="Synonyms Applied">
          <TagList items={synonyms} />
        </EvidenceSection>
      )}
      {bm25.length > 0 && (
        <EvidenceSection title="BM25 Synonyms">
          <TagList items={bm25} color="amber" />
        </EvidenceSection>
      )}
    </div>
  );
}

/* ---- Embedding ---- */
function EmbeddingEvidence({ ev }: { ev: Record<string, unknown> }) {
  const sample = (ev.vector_sample as (number | string)[]) || [];
  return (
    <EvidenceSection title="Vector Embedding">
      <KVRow label="모델" value={ev.model as string} />
      <KVRow label="입력 텍스트" value={ev.input_text as string} />
      <KVRow label="차원" value={ev.dimension as number} />
      <KVRow label="벡터 샘플" value={`[${sample.join(", ")}]`} mono />
    </EvidenceSection>
  );
}

/* ---- Intent + Routing ---- */

const ROUTE_COLORS: Record<string, string> = {
  sql_only:               "bg-blue-100 text-blue-700 border-blue-200",
  vector_only:            "bg-purple-100 text-purple-700 border-purple-200",
  graph_only:             "bg-amber-100 text-amber-700 border-amber-200",
  sql_then_vector:        "bg-teal-100 text-teal-700 border-teal-200",
  graph_then_vector:      "bg-orange-100 text-orange-700 border-orange-200",
  parallel_all:           "bg-indigo-100 text-indigo-700 border-indigo-200",
  clarify_or_top2_fanout: "bg-red-100 text-red-700 border-red-200",
};

const ROUTE_LABELS: Record<string, string> = {
  sql_only:               "SQL Only",
  vector_only:            "Vector Only",
  graph_only:             "Graph Only",
  sql_then_vector:        "SQL → Vector",
  graph_then_vector:      "Graph → Vector",
  parallel_all:           "Parallel All",
  clarify_or_top2_fanout: "Clarify / Fan-out",
};

const METHOD_COLORS: Record<string, string> = {
  semantic_router: "bg-emerald-100 text-emerald-700 border-emerald-200",
  llm_judge:       "bg-violet-100 text-violet-700 border-violet-200",
  rule_fallback:   "bg-gray-100 text-gray-600 border-gray-200",
};

const NEEDS_CONFIG: Record<string, { label: string; cls: string }> = {
  exact_value:        { label: "RDB 정형 데이터",  cls: "bg-blue-50 text-blue-700 border-blue-200" },
  semantic_context:   { label: "Vector 문서 검색",  cls: "bg-purple-50 text-purple-700 border-purple-200" },
  relation_traversal: { label: "Graph 관계 탐색",   cls: "bg-amber-50 text-amber-700 border-amber-200" },
};

function RouteBadge({ route }: { route: string }) {
  const cls = ROUTE_COLORS[route] || "bg-gray-100 text-gray-600 border-gray-200";
  const label = ROUTE_LABELS[route] || route;
  return <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${cls}`}>{label}</span>;
}

function IntentEvidence({ ev }: { ev: Record<string, unknown> }) {
  const entities = (ev.entities as Array<{ name: string; type: string; confidence: number }>) || [];
  const matched = (ev.matched_keywords as string[]) || [];
  const route = ev.route as string | undefined;
  const family = ev.intent_family as string | undefined;
  const confidence = (ev.confidence as number) ?? 0;
  const method = ev.classification_method as string | undefined;
  const reason = ev.routing_reason as string | undefined;
  const needs = (ev.needs as Record<string, boolean>) || {};
  const fallback = (ev.fallback as Record<string, unknown>) || {};
  const fbStrategy = fallback.strategy as string | undefined;
  const fbSecondary = fallback.secondary_route as string | undefined;

  const confPct = confidence * 100;
  const barColor = confPct >= 85 ? "bg-emerald-500" : confPct >= 65 ? "bg-amber-500" : "bg-red-500";

  const activeNeeds = Object.entries(needs).filter(([, v]) => v);
  const showFallback = fbStrategy && fbStrategy !== "none";

  return (
    <div className="space-y-2">
      {/* Routing Decision (new) */}
      {route && (
        <EvidenceSection title="Routing Decision">
          <div className="flex gap-2 text-xs items-center">
            <span className="text-slate-500 shrink-0 w-24">Route</span>
            <RouteBadge route={route} />
          </div>
          {family && (
            <div className="flex gap-2 text-xs items-center">
              <span className="text-slate-500 shrink-0 w-24">Intent Family</span>
              <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">{family}</span>
            </div>
          )}
          <div className="flex gap-2 text-xs items-center">
            <span className="text-slate-500 shrink-0 w-24">Confidence</span>
            <div className="flex-1 h-2 rounded-full bg-gray-200 overflow-hidden max-w-[120px]">
              <div className={`h-full rounded-full ${barColor}`} style={{ width: `${confPct}%` }} />
            </div>
            <span className="font-mono text-[11px] text-slate-700 font-semibold">{confPct.toFixed(0)}%</span>
          </div>
          {method && (
            <div className="flex gap-2 text-xs items-center">
              <span className="text-slate-500 shrink-0 w-24">Method</span>
              <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${METHOD_COLORS[method] || "bg-gray-100 text-gray-600 border-gray-200"}`}>
                {method}
              </span>
            </div>
          )}
          {reason && <KVRow label="Reason" value={reason} />}
        </EvidenceSection>
      )}

      {/* Data Needs */}
      {activeNeeds.length > 0 && (
        <EvidenceSection title="Data Needs">
          <div className="flex flex-wrap gap-1">
            {activeNeeds.map(([key]) => {
              const cfg = NEEDS_CONFIG[key];
              return cfg ? (
                <span key={key} className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${cfg.cls}`}>{cfg.label}</span>
              ) : null;
            })}
          </div>
        </EvidenceSection>
      )}

      {/* Fallback Strategy */}
      {showFallback && (
        <EvidenceSection title="Fallback Strategy">
          <div className="flex gap-2 text-xs items-center">
            <span className="text-slate-500 shrink-0 w-24">Strategy</span>
            <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
              fbStrategy === "top2_fanout" ? "bg-amber-100 text-amber-700 border-amber-200"
                : "bg-red-100 text-red-700 border-red-200"
            }`}>
              {fbStrategy}
            </span>
          </div>
          {fbSecondary && (
            <div className="flex gap-2 text-xs items-center">
              <span className="text-slate-500 shrink-0 w-24">Secondary</span>
              <RouteBadge route={fbSecondary} />
            </div>
          )}
        </EvidenceSection>
      )}

      {/* Legacy Intent Classification */}
      <EvidenceSection title="Intent Classification">
        <KVRow label="Legacy Intent" value={ev.intent_type as string} />
        <KVRow label="복잡도" value={ev.complexity as string} />
        <KVRow label="Retrieval Plan" value={ev.retrieval_plan as string} />
        {matched.length > 0 && (
          <div className="flex gap-2 text-xs mt-1">
            <span className="text-slate-500 shrink-0 w-24">매칭 키워드</span>
            <TagList items={matched} color="amber" />
          </div>
        )}
      </EvidenceSection>

      {/* Entity Extraction */}
      {entities.length > 0 && (
        <EvidenceSection title="Entity Extraction">
          {entities.map((e, i) => (
            <div key={i} className="flex gap-2 text-xs">
              <span className="rounded bg-indigo-100 text-indigo-700 px-1.5 py-0.5 text-[10px] font-mono">{e.type}</span>
              <span className="font-medium text-slate-700">{e.name}</span>
              <span className="text-slate-400">({(e.confidence * 100).toFixed(0)}%)</span>
            </div>
          ))}
        </EvidenceSection>
      )}
    </div>
  );
}

/* ---- Multi-Search ---- */
const QUERY_TYPE_COLORS: Record<string, string> = {
  sql: "bg-blue-50 text-blue-600",
  cypher: "bg-purple-50 text-purple-600",
  vector_knn: "bg-teal-50 text-teal-600",
  bm25_keyword: "bg-amber-50 text-amber-600",
};
const QUERY_TYPE_LABELS: Record<string, string> = {
  sql: "SQL",
  cypher: "Cypher",
  vector_knn: "Vector kNN",
  bm25_keyword: "BM25",
};

function SearchEvidence({ ev }: { ev: Record<string, unknown> }) {
  const rdb = (ev.rdb as Record<string, unknown>) || {};
  const kw = (ev.keyword as Record<string, unknown>) || {};
  const vec = (ev.vector as Record<string, unknown>) || {};
  const graph = (ev.graph as Record<string, unknown>) || {};
  const queries = (ev.executed_queries as Array<{ type: string; query: string; source: string }>) || [];

  return (
    <div className="space-y-2">
      <EvidenceSection title="Retrieval Plan">
        <KVRow label="Plan" value={ev.retrieval_plan as string} />
      </EvidenceSection>
      <SearchSourceBlock title="RDB" count={rdb.count as number} tables={(rdb.tables as string[]) || []} samples={(rdb.sample as Record<string, string>[]) || []} />
      <SearchSourceBlock title="Keyword (BM25)" count={kw.count as number} topScores={(kw.top_scores as Array<{ score: number; content: string }>) || []} />
      <SearchSourceBlock title="Vector (kNN)" count={vec.count as number} topScores={(vec.top_scores as Array<{ score: number; content: string }>) || []} />
      <SearchSourceBlock title="Graph" count={graph.count as number} graphSamples={(graph.sample as string[]) || []} />
      {queries.length > 0 && (
        <EvidenceSection title={`Executed Queries (${queries.length}건)`}>
          <div className="space-y-1.5">
            {queries.map((q, i) => (
              <div key={i} className="rounded border border-slate-100 bg-white p-1.5">
                <div className="flex items-center gap-1.5 mb-1">
                  <span className={`text-[9px] font-medium px-1 py-0.5 rounded ${QUERY_TYPE_COLORS[q.type] || "bg-gray-50 text-gray-500"}`}>
                    {QUERY_TYPE_LABELS[q.type] || q.type}
                  </span>
                  {q.source && <span className="text-[9px] text-slate-400">{q.source}</span>}
                </div>
                <pre className="text-[10px] font-mono text-slate-600 whitespace-pre-wrap break-all leading-relaxed">{q.query}</pre>
              </div>
            ))}
          </div>
        </EvidenceSection>
      )}
    </div>
  );
}

function SearchSourceBlock({ title, count, tables, topScores, samples, graphSamples }: {
  title: string; count?: number; tables?: string[];
  topScores?: Array<{ score: number; content: string }>;
  samples?: Record<string, string>[]; graphSamples?: string[];
}) {
  return (
    <EvidenceSection title={`${title} (${count ?? 0}건)`}>
      {tables && tables.length > 0 && (
        <div className="flex gap-2 text-xs">
          <span className="text-slate-500 shrink-0 w-16">테이블</span>
          <TagList items={tables} color="emerald" />
        </div>
      )}
      {samples && samples.length > 0 && (
        <div className="space-y-1 mt-1">
          {samples.map((s, i) => (
            <pre key={i} className="text-[10px] font-mono text-slate-600 bg-white rounded p-1.5 border border-slate-100 whitespace-pre-wrap break-all">
              {Object.entries(s).map(([k, v]) => `${k}: ${v}`).join("\n")}
            </pre>
          ))}
        </div>
      )}
      {topScores && topScores.length > 0 && (
        <div className="space-y-1 mt-1">
          {topScores.map((h, i) => (
            <div key={i} className="flex gap-2 text-[11px]">
              <span className="shrink-0 rounded bg-blue-50 text-blue-600 px-1 py-0.5 font-mono text-[10px]">{h.score.toFixed(3)}</span>
              <span className="text-slate-600 break-all">{h.content}</span>
            </div>
          ))}
        </div>
      )}
      {graphSamples && graphSamples.length > 0 && (
        <div className="space-y-1 mt-1">
          {graphSamples.map((s, i) => (
            <div key={i} className="text-[11px] text-slate-600 break-all">{s}</div>
          ))}
        </div>
      )}
      {(!count || count === 0) && <span className="text-[11px] text-gray-400">해당 없음 (검색 안 함)</span>}
    </EvidenceSection>
  );
}

/* ---- Fusion ---- */
function FusionEvidence({ ev }: { ev: Record<string, unknown> }) {
  const topRanked = (ev.top_ranked as Array<{ source: string; score: number; content: string }>) || [];
  return (
    <div className="space-y-2">
      <EvidenceSection title="Fusion Strategy">
        <KVRow label="전략" value={ev.strategy as string} />
        <KVRow label="dedup 전" value={`${ev.total_before_dedup}건`} />
        <KVRow label="dedup 후" value={`${ev.after_dedup}건`} />
        <KVRow label="RDB 레코드" value={`${ev.rdb_records}건`} />
      </EvidenceSection>
      {topRanked.length > 0 && (
        <EvidenceSection title="Top Ranked Items">
          {topRanked.map((h, i) => (
            <div key={i} className="flex gap-2 text-[11px] items-start">
              <span className="shrink-0 rounded bg-slate-200 text-slate-600 px-1 py-0.5 font-mono text-[10px]">#{i + 1}</span>
              <span className="shrink-0 rounded bg-blue-50 text-blue-600 px-1 py-0.5 font-mono text-[10px]">{h.source}</span>
              <span className="shrink-0 rounded bg-emerald-50 text-emerald-600 px-1 py-0.5 font-mono text-[10px]">{h.score.toFixed(4)}</span>
              <span className="text-slate-600 break-all">{h.content}</span>
            </div>
          ))}
        </EvidenceSection>
      )}
    </div>
  );
}

/* ---- Agent ---- */
function AgentEvidence({ ev }: { ev: Record<string, unknown> }) {
  const agents = (ev.agents as Array<Record<string, unknown>>) || [];
  return (
    <div className="space-y-2">
      <EvidenceSection title="Agent Execution">
        <KVRow label="에이전트 수" value={ev.agent_count as number} />
      </EvidenceSection>
      {agents.map((a, i) => (
        <EvidenceSection key={i} title={`${(a.type as string) || "unknown"}_agent`}>
          <div className="flex gap-2 text-xs">
            <span className="text-slate-500 shrink-0 w-20">사용 도구</span>
            <TagList items={(a.tools_used as string[]) || []} color="indigo" />
          </div>
          <KVRow label="RDB 레코드" value={`${a.rdb_records}건`} />
          <KVRow label="Graph 노드" value={`${a.graph_nodes}개`} />
          <KVRow label="Graph 엣지" value={`${a.graph_edges}개`} />
          {(a.tool_calls as Array<Record<string, unknown>>)?.map((tc, j) => (
            <pre key={j} className="text-[10px] font-mono text-slate-600 bg-white rounded p-1.5 border border-slate-100 whitespace-pre-wrap break-all mt-1">
              {`${tc.tool}(${JSON.stringify(tc.input)})`}
            </pre>
          ))}
          {((a.executed_queries as string[]) || []).length > 0 && (
            <div className="mt-1 space-y-1">
              <div className="text-[10px] font-bold text-slate-400">Executed Queries (sample)</div>
              {((a.executed_queries as string[]) || []).slice(0, 4).map((q, k) => {
                const isSql = typeof q === "string" && q.startsWith("[SQL]");
                const isVector = typeof q === "string" && q.startsWith("[Vector");
                const isBm25 = typeof q === "string" && q.startsWith("[BM25");
                const bgColor = isSql ? "text-blue-700 bg-blue-50 border-blue-100"
                  : isVector ? "text-teal-700 bg-teal-50 border-teal-100"
                  : isBm25 ? "text-amber-700 bg-amber-50 border-amber-100"
                  : "text-indigo-700 bg-indigo-50 border-indigo-100";
                return (
                  <pre key={k} className={`text-[10px] font-mono rounded p-1.5 border whitespace-pre-wrap break-all ${bgColor}`}>
                    {q}
                  </pre>
                );
              })}
            </div>
          )}
          {typeof a.error === "string" && <div className="text-xs text-red-600 mt-1">Error: {a.error}</div>}
        </EvidenceSection>
      ))}
    </div>
  );
}

/* ---- Refine ---- */
function RefineEvidence({ ev }: { ev: Record<string, unknown> }) {
  const ctxSize = (ev.context_size as Record<string, number>) || {};
  const topNodes = (ev.top_nodes as Array<{ labels: string[]; value: string }>) || [];
  const chunks = (ev.chunk_preview as string[]) || [];
  return (
    <div className="space-y-2">
      <EvidenceSection title="Context Size">
        <KVRow label="RDB 레코드" value={`${ctxSize.rdb_records ?? 0}건`} />
        <KVRow label="Graph 노드" value={`${ctxSize.nodes ?? 0}개`} />
        <KVRow label="Graph 엣지" value={`${ctxSize.edges ?? 0}개`} />
        <KVRow label="텍스트 청크" value={`${ctxSize.chunks ?? 0}개`} />
      </EvidenceSection>
      {topNodes.length > 0 && (
        <EvidenceSection title="Top Graph Nodes">
          {topNodes.map((n, i) => (
            <div key={i} className="flex gap-2 text-[11px] items-center">
              <TagList items={n.labels.map(l => l.replace(/__/g, ""))} color="amber" />
              <span className="text-slate-700 break-all">{n.value}</span>
            </div>
          ))}
        </EvidenceSection>
      )}
      {chunks.length > 0 && (
        <EvidenceSection title="Text Chunk Preview">
          {chunks.map((c, i) => (
            <div key={i} className="text-[11px] text-slate-600 bg-white rounded p-1.5 border border-slate-100 break-all">{c}</div>
          ))}
        </EvidenceSection>
      )}
    </div>
  );
}

/* ---- Generate ---- */
function GenerateEvidence({ ev }: { ev: Record<string, unknown> }) {
  const ctx = (ev.context_sent as Record<string, number>) || {};
  return (
    <EvidenceSection title="LLM Generation">
      <KVRow label="모델" value={ev.model as string} />
      <KVRow label="답변 길이" value={`${ev.answer_length}자`} />
      <div className="mt-1 text-[10px] font-bold text-slate-400">LLM에 전달된 컨텍스트</div>
      <KVRow label="RDB 레코드" value={`${ctx.rdb_records ?? 0}건`} />
      <KVRow label="Graph 노드" value={`${ctx.graph_nodes ?? 0}개`} />
      <KVRow label="Graph 엣지" value={`${ctx.graph_edges ?? 0}개`} />
      <KVRow label="텍스트 청크" value={`${ctx.text_chunks ?? 0}개`} />
    </EvidenceSection>
  );
}

/* ---- Verify ---- */
function VerifyEvidence({ ev }: { ev: Record<string, unknown> }) {
  const score = (ev.final_score as number) ?? 0;
  const label = (ev.confidence_label as string) || "";
  const barColor = score >= 0.8 ? "bg-emerald-500" : score >= 0.5 ? "bg-amber-500" : "bg-red-500";
  return (
    <div className="space-y-2">
      <EvidenceSection title="Hallucination Validation">
        <div className="flex items-center gap-2 mb-2">
          <div className="flex-1 h-2 rounded-full bg-gray-200 overflow-hidden">
            <div className={`h-full rounded-full ${barColor}`} style={{ width: `${score * 100}%` }} />
          </div>
          <span className="text-xs font-bold text-slate-700">{(score * 100).toFixed(0)}%</span>
          <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
            label === "high" ? "bg-emerald-50 text-emerald-700" : label === "medium" ? "bg-amber-50 text-amber-700" : "bg-red-50 text-red-700"
          }`}>{label.toUpperCase()}</span>
        </div>
        <KVRow label="수식" value={ev.formula as string} mono />
      </EvidenceSection>
      <EvidenceSection title="Score Breakdown">
        <ScoreBar label="Source Trust" value={ev.source_trust_score as number} weight="x0.3" reason={ev.source_trust_reason as string} />
        <ScoreBar label="Claim Coverage" value={ev.claim_coverage as number} weight="x0.4" />
        <ScoreBar label="Numeric Accuracy" value={ev.numeric_accuracy as number} weight="x0.3" />
      </EvidenceSection>
    </div>
  );
}

function ScoreBar({ label, value, weight, reason }: { label: string; value?: number; weight: string; reason?: string }) {
  const v = value ?? 0;
  const color = v >= 0.8 ? "bg-emerald-400" : v >= 0.5 ? "bg-amber-400" : "bg-red-400";
  return (
    <div className="space-y-0.5">
      <div className="flex items-center gap-2 text-xs">
        <span className="text-slate-600 w-28 shrink-0">{label}</span>
        <div className="flex-1 h-1.5 rounded-full bg-gray-200 overflow-hidden">
          <div className={`h-full rounded-full ${color}`} style={{ width: `${v * 100}%` }} />
        </div>
        <span className="font-mono text-[10px] text-slate-500 w-10 text-right">{(v * 100).toFixed(0)}%</span>
        <span className="text-[10px] text-slate-400">{weight}</span>
      </div>
      {reason && <div className="text-[10px] text-slate-500 ml-[7.5rem]">{reason}</div>}
    </div>
  );
}
