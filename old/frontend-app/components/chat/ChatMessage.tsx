import React, { useState, useCallback } from 'react';
import { cn } from '@/lib/utils';
import { MarkdownContent } from './MarkdownContent';
import { MessageTrace } from './MessageTrace';
import type { MessageAnnotation, ConfidenceLabel } from '@/lib/types';

interface ChatMessageProps {
  role: 'user' | 'assistant';
  content: string;
  annotation?: MessageAnnotation;
}

const BADGE_STYLES: Record<ConfidenceLabel, { bg: string; text: string; icon: string }> = {
  high:   { bg: 'bg-emerald-50', text: 'text-emerald-700', icon: '\u{1F7E2}' },
  medium: { bg: 'bg-amber-50',   text: 'text-amber-700',   icon: '\u{1F7E1}' },
  low:    { bg: 'bg-red-50',     text: 'text-red-700',     icon: '\u{1F534}' },
};

function ConfidenceBadge({ label, score }: { label: ConfidenceLabel; score: number }) {
  const style = BADGE_STYLES[label];
  return (
    <span
      data-testid="confidence-badge"
      className={cn('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium', style.bg, style.text)}
    >
      {style.icon} {label} ({(score * 100).toFixed(0)}%)
    </span>
  );
}

export function ChatMessage({ role, content, annotation }: ChatMessageProps) {
  const isUser = role === 'user';
  const hr = annotation?.hallucination_result;
  const hasSources = annotation?.sources && annotation.sources.length > 0;

  const [highlightedSource, setHighlightedSource] = useState<string | null>(null);

  const handleCitationClick = useCallback((articleRef: string) => {
    setHighlightedSource(articleRef);
  }, []);

  const handleHighlightClear = useCallback(() => {
    setHighlightedSource(null);
  }, []);

  return (
    <div className={cn('flex', isUser ? 'justify-end' : 'justify-start')}>
      <div
        className={cn(
          'rounded-lg px-4 py-3 text-sm',
          isUser
            ? 'max-w-[85%] bg-primary text-primary-foreground'
            : 'max-w-[85%] bg-muted text-foreground'
        )}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap">{content}</p>
        ) : (
          <MarkdownContent
            content={content}
            onCitationClick={handleCitationClick}
            className="chat-markdown"
          />
        )}
        {hr && (
          <div className="mt-2">
            <ConfidenceBadge label={hr.confidence_label} score={hr.final_score} />
          </div>
        )}
        {!isUser && hasSources && (
          <MessageTrace
            sources={annotation!.sources!}
            highlightedSource={highlightedSource}
            onHighlightClear={handleHighlightClear}
          />
        )}
      </div>
    </div>
  );
}
