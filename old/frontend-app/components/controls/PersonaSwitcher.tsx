'use client';

import React from 'react';
import { cn } from '@/lib/utils';
import { useAppContext } from '@/lib/context';
import type { PersonaInfo } from '@/lib/types';

const PERSONAS: PersonaInfo[] = [
  { id: 'analyst',    label: '애널리스트',     description: '전체 노드 접근' },
  { id: 'investor',   label: '투자자',         description: 'FUND+MACRO만 접근' },
  { id: 'compliance', label: '컴플라이언스',   description: '전체 + 추적' },
  { id: 'presenter',  label: '발표자',         description: '전체 + 추적' },
];

export function PersonaSwitcher() {
  const { persona, setPersona } = useAppContext();

  return (
    <div className="flex gap-1.5">
      {PERSONAS.map((p) => (
        <button
          key={p.id}
          data-testid={`persona-${p.id}`}
          data-active={persona === p.id ? 'true' : 'false'}
          title={p.description}
          className={cn(
            'rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
            persona === p.id
              ? 'bg-primary text-primary-foreground shadow-sm'
              : 'bg-secondary text-secondary-foreground hover:bg-secondary/80'
          )}
          onClick={() => setPersona(p.id)}
        >
          {p.label}
        </button>
      ))}
    </div>
  );
}
