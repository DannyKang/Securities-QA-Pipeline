'use client';

import React, { useEffect, useRef, useCallback } from 'react';
import { useChat } from '@ai-sdk/react';
import { useAppContext } from '@/lib/context';
import { ChatInput } from './ChatInput';
import { ChatMessage } from './ChatMessage';
import { getScenarioById } from '@/lib/scenarios';
import type { MessageAnnotation, StageEvent } from '@/lib/types';

export function ChatPanel() {
  const {
    persona,
    scenarioId,
    setScenarioId,
    setActiveSubgraph,
    setPipelineStages,
    setRbacScope,
    setRightPanelTab,
  } = useAppContext();

  const { messages, append, setMessages, data, isLoading, error } = useChat({
    api: '/api/chat',
    body: { persona },
  });

  const prevPersonaRef = useRef(persona);
  const appendRef = useRef(append);
  appendRef.current = append;
  const scrollRef = useRef<HTMLDivElement>(null);

  // Persona change → reset chat
  useEffect(() => {
    if (prevPersonaRef.current !== persona) {
      setMessages([]);
      prevPersonaRef.current = persona;
    }
  }, [persona, setMessages]);

  // Scenario auto-send
  useEffect(() => {
    if (scenarioId) {
      const scenario = getScenarioById(scenarioId);
      if (scenario) {
        setPipelineStages([]);
        appendRef.current({ role: 'user', content: scenario.query });
      }
      setScenarioId(undefined);
    }
  }, [scenarioId, setScenarioId, setPipelineStages]);

  // Process streamed data for pipeline stages — extract only the LATEST query's stages.
  // The AI SDK `data` array accumulates ALL data annotations across the conversation,
  // so we take only stages after the last "security" event (which marks a new query).
  useEffect(() => {
    if (data && Array.isArray(data)) {
      const allStages: StageEvent[] = [];
      for (const item of data) {
        if (item && typeof item === 'object' && 'stage' in (item as Record<string, unknown>)) {
          allStages.push(item as unknown as StageEvent);
        }
      }
      if (allStages.length > 0) {
        // Find last "security" event index — marks start of the latest query's pipeline
        let lastSecurityIdx = -1;
        for (let i = allStages.length - 1; i >= 0; i--) {
          if (allStages[i].stage === 'security') {
            lastSecurityIdx = i;
            break;
          }
        }
        const latestStages = lastSecurityIdx >= 0
          ? allStages.slice(lastSecurityIdx)
          : allStages;
        setPipelineStages(latestStages);
        setRightPanelTab('pipeline');
      }
    }
  }, [data, setPipelineStages, setRightPanelTab]);

  // Extract annotations from last assistant message
  useEffect(() => {
    const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant');
    if (lastAssistant?.annotations) {
      const ann = lastAssistant.annotations[0] as MessageAnnotation | undefined;
      if (ann?.subgraph) setActiveSubgraph(ann.subgraph);
      if (ann?.rbac_scope) setRbacScope(ann.rbac_scope);
    }
  }, [messages, setActiveSubgraph, setRbacScope]);

  // Auto-scroll on new messages
  useEffect(() => {
    if (scrollRef.current?.scrollTo) {
      scrollRef.current.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
    }
  }, [messages, isLoading]);

  const handleSend = useCallback(
    (content: string) => {
      setPipelineStages([]);
      append({ role: 'user', content });
    },
    [append, setPipelineStages],
  );

  return (
    <div className="flex h-full flex-col">
      <div ref={scrollRef} className="flex-1 min-h-0 overflow-y-auto p-4 space-y-3">
        {messages.map((msg) => (
          <ChatMessage
            key={msg.id}
            role={msg.role as 'user' | 'assistant'}
            content={msg.content}
            annotation={
              msg.role === 'assistant' && msg.annotations
                ? (msg.annotations[0] as MessageAnnotation)
                : undefined
            }
          />
        ))}
        {error && (
          <div className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-700">
            오류가 발생했습니다. 다시 시도해주세요.
          </div>
        )}
        {isLoading && (
          <div className="flex justify-start">
            <div className="bg-muted rounded-lg px-4 py-3 text-sm text-muted-foreground">
              <span className="inline-flex items-center gap-1">
                <span className="animate-pulse">●</span>
                <span className="animate-pulse" style={{ animationDelay: '0.2s' }}>●</span>
                <span className="animate-pulse" style={{ animationDelay: '0.4s' }}>●</span>
                <span className="ml-2 text-xs">응답 생성 중...</span>
              </span>
            </div>
          </div>
        )}
      </div>
      <div className="shrink-0">
        <ChatInput onSend={handleSend} isLoading={isLoading} />
      </div>
    </div>
  );
}
