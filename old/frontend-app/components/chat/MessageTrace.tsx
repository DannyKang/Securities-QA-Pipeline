'use client';

import React, { useState, useEffect, useRef } from 'react';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';
import type { SourceReference, RbacScope } from '@/lib/types';

interface MessageTraceProps {
  sources: SourceReference[];
  rbacScope?: RbacScope | null;
  highlightedSource?: string | null;
  onHighlightClear?: () => void;
}

/** Try to parse text as JSON. Returns key-value pairs or null. */
function tryParseJSON(text: string): Record<string, unknown> | null {
  try {
    const parsed = JSON.parse(text);
    if (typeof parsed === 'object' && parsed !== null && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
    return null;
  } catch {
    return null;
  }
}

function SourceText({ text }: { text: string }) {
  const parsed = tryParseJSON(text);
  if (parsed) {
    return (
      <div className="flex flex-wrap gap-1 mt-1">
        {Object.entries(parsed).map(([key, val]) => (
          <span key={key} className="inline-flex items-center gap-1 text-xs">
            <Badge variant="outline" className="text-xs px-1.5 py-0">
              {key}
            </Badge>
            <span className="text-muted-foreground">{String(val)}</span>
          </span>
        ))}
      </div>
    );
  }
  return <p className="text-xs text-muted-foreground mt-0.5">{text}</p>;
}

export function MessageTrace({ sources, rbacScope, highlightedSource, onHighlightClear }: MessageTraceProps) {
  const [expanded, setExpanded] = useState(true);
  const highlightRef = useRef<HTMLDivElement>(null);

  if (rbacScope && !rbacScope.can_view_sources) return null;

  if (sources.length === 0) {
    return <div className="text-xs text-muted-foreground p-2">출처 없음</div>;
  }

  // Auto-expand when a citation is clicked and matches a source
  useEffect(() => {
    if (highlightedSource) {
      const hasMatch = sources.some(
        (s) => s.node_id === highlightedSource || s.node_type === highlightedSource || s.text.includes(highlightedSource),
      );
      if (hasMatch) {
        setExpanded(true);
      }
    }
  }, [highlightedSource, sources]);

  // Scroll highlighted source into view
  useEffect(() => {
    if (highlightedSource && expanded && highlightRef.current) {
      highlightRef.current.scrollIntoView?.({
        behavior: 'smooth',
        block: 'nearest',
      });
    }
  }, [highlightedSource, expanded]);

  // Auto-clear highlight after 3 seconds
  useEffect(() => {
    if (highlightedSource) {
      const timer = setTimeout(() => {
        onHighlightClear?.();
      }, 3000);
      return () => clearTimeout(timer);
    }
  }, [highlightedSource, onHighlightClear]);

  const isSourceHighlighted = (src: SourceReference) => {
    if (!highlightedSource) return false;
    return src.node_id === highlightedSource || src.node_type === highlightedSource || src.text.includes(highlightedSource);
  };

  return (
    <div className="mt-2 rounded-md border text-sm">
      <button
        className="flex w-full items-center justify-between px-3 py-2 hover:bg-muted/50 transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        <span className="font-medium text-xs">
          {expanded ? '▼' : '▶'} 근거 보기 ({sources.length})
        </span>
      </button>

      {expanded && (
        <div className="border-t px-3 py-2 space-y-2">
          {sources.map((src) => {
            const isHighlighted = isSourceHighlighted(src);
            return (
              <div
                key={src.node_id}
                ref={isHighlighted ? highlightRef : undefined}
                className={cn(
                  'rounded-md bg-muted/30 p-2.5 transition-all duration-300',
                  isHighlighted && 'ring-2 ring-primary bg-primary/5',
                )}
              >
                <div className="flex items-center gap-2">
                  <Badge variant="secondary" className="text-xs">{src.node_type}</Badge>
                  <span className="font-medium text-xs">{src.node_label}</span>
                </div>
                <SourceText text={src.text} />
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
