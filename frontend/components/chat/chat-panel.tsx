"use client";

import { useRef, useEffect, useState, useCallback } from "react";
import { useAppContext } from "@/lib/context";
import { ScenarioSelector } from "./scenario-selector";
import { MessageBubble } from "./message-bubble";
import { ChatInput } from "./chat-input";
import type { StageEvent, DonePayload, SSEEvent } from "@/lib/types";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  done?: DonePayload;
}

export function ChatPanel() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const {
    addPipelineStage,
    setPipelineStages,
    setActiveSubgraph,
    setExecutedQueries,
    setRightPanelTab,
  } = useAppContext();

  const scrollToBottom = useCallback(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  const sendMessage = useCallback(
    async (content: string) => {
      if (!content.trim() || isLoading) return;

      const userMsg: ChatMessage = {
        id: Date.now().toString(),
        role: "user",
        content,
      };
      const assistantMsg: ChatMessage = {
        id: (Date.now() + 1).toString(),
        role: "assistant",
        content: "",
      };

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setIsLoading(true);
      setPipelineStages([]);
      setExecutedQueries([]);

      try {
        const resp = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            messages: [{ role: "user", content }],
            user_id: "user_001",
          }),
        });

        if (!resp.body) return;

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            try {
              const event: SSEEvent = JSON.parse(line.slice(6));

              if (event.type === "stage") {
                const stage: StageEvent = {
                  stage: event.stage as string,
                  status: event.status as string,
                  ms: event.ms as number,
                  detail: event.detail as string | undefined,
                  evidence: event.evidence as Record<string, unknown> | undefined,
                };
                addPipelineStage(stage);
                setRightPanelTab("pipeline");
              } else if (event.type === "answer_chunk") {
                setMessages((prev) =>
                  prev.map((msg, i) =>
                    i === prev.length - 1 && msg.role === "assistant"
                      ? { ...msg, content: msg.content + (event.text as string) }
                      : msg
                  )
                );
              } else if (event.type === "done") {
                const payload = event as unknown as DonePayload & {
                  type: string;
                };
                setMessages((prev) =>
                  prev.map((msg, i) =>
                    i === prev.length - 1 && msg.role === "assistant"
                      ? {
                          ...msg,
                          done: {
                            sources: payload.sources || [],
                            subgraph: payload.subgraph || { nodes: [], edges: [] },
                            validation: payload.validation || null,
                            data_sources_used: payload.data_sources_used || [],
                          },
                        }
                      : msg
                  )
                );
                if (payload.subgraph?.nodes?.length) {
                  setActiveSubgraph(payload.subgraph);
                }
                if (payload.executed_queries?.length) {
                  setExecutedQueries(payload.executed_queries);
                  setRightPanelTab("queries");
                }
              }
            } catch {
              // skip malformed lines
            }
          }
        }
      } catch (error) {
        setMessages((prev) =>
          prev.map((msg, i) =>
            i === prev.length - 1 && msg.role === "assistant"
              ? { ...msg, content: "⚠️ 서버 연결에 실패했습니다. 잠시 후 다시 시도해 주세요." }
              : msg
          )
        );
      } finally {
        setIsLoading(false);
      }
    },
    [
      isLoading,
      addPipelineStage,
      setPipelineStages,
      setActiveSubgraph,
      setExecutedQueries,
      setRightPanelTab,
    ]
  );

  return (
    <div className="flex flex-col h-full">
      {/* Scenarios */}
      <div className="shrink-0 border-b p-3 bg-slate-50/80">
        <ScenarioSelector onSelect={sendMessage} />
      </div>

      {/* Messages */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto p-4 space-y-4 bg-gradient-to-b from-gray-50/50 to-white">
        {messages.length === 0 && (
          <div className="text-center text-gray-400 mt-16 space-y-3">
            <div className="text-4xl">💬</div>
            <p className="text-base font-medium text-gray-500">증권 상품에 대해 질문해 보세요</p>
            <p className="text-sm text-gray-400">
              위의 시나리오를 선택하거나, 직접 질문을 입력하세요
            </p>
          </div>
        )}
        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}
      </div>

      {/* Input */}
      <div className="shrink-0 border-t p-3 bg-white">
        <ChatInput onSend={sendMessage} disabled={isLoading} />
      </div>
    </div>
  );
}
