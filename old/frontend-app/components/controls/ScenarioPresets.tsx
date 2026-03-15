'use client';

import React, { useState } from 'react';
import { cn } from '@/lib/utils';
import { useAppContext } from '@/lib/context';
import { SCENARIOS, SCENARIO_PERSONA_MAP, CATEGORY_LABELS, CATEGORY_ORDER, getScenariosByCategory } from '@/lib/scenarios';
import type { ScenarioCategory } from '@/lib/types';

const CATEGORY_COLORS: Partial<Record<ScenarioCategory, string>> = {
  fund: 'bg-blue-100 text-blue-800 border-blue-300',
  corp: 'bg-amber-100 text-amber-800 border-amber-300',
  cross_domain: 'bg-violet-100 text-violet-800 border-violet-300',
  security: 'bg-red-100 text-red-800 border-red-300',
  macro: 'bg-emerald-100 text-emerald-800 border-emerald-300',
};

const CATEGORY_ACTIVE_COLORS: Partial<Record<ScenarioCategory, string>> = {
  fund: 'bg-blue-600 text-white border-blue-600',
  corp: 'bg-amber-600 text-white border-amber-600',
  cross_domain: 'bg-violet-600 text-white border-violet-600',
  security: 'bg-red-600 text-white border-red-600',
  macro: 'bg-emerald-600 text-white border-emerald-600',
};

/** Persona → 접근 불가 카테고리 (investor: CORP_ 불가, compliance: FUND_ 불가). */
const PERSONA_HIDDEN_CATS: Partial<Record<string, Set<ScenarioCategory>>> = {
  investor: new Set(['corp', 'cross_domain']),
  compliance: new Set(['fund']),
};

export function ScenarioPresets() {
  const { persona, setPersona, setScenarioId } = useAppContext();
  const [activeCategory, setActiveCategory] = useState<ScenarioCategory | null>(null);

  const hiddenCats = PERSONA_HIDDEN_CATS[persona];
  const personaScenarios = hiddenCats
    ? SCENARIOS.filter((s) => !hiddenCats.has(s.category))
    : SCENARIOS;

  const categoryMap = new Map<ScenarioCategory, typeof SCENARIOS>();
  for (const s of personaScenarios) {
    const list = categoryMap.get(s.category) ?? [];
    list.push(s);
    categoryMap.set(s.category, list);
  }

  function handleScenarioSelect(scenarioId: string) {
    const requiredPersona = SCENARIO_PERSONA_MAP[scenarioId];
    if (requiredPersona && persona !== requiredPersona) {
      setPersona(requiredPersona);
    }
    setScenarioId(scenarioId);
  }

  const handleCategoryClick = (cat: ScenarioCategory) => {
    setActiveCategory((prev) => (prev === cat ? null : cat));
  };

  // Reset active category if it's now hidden
  const effectiveCategory = activeCategory && categoryMap.has(activeCategory) ? activeCategory : null;

  // Collapsed by default: only show scenarios when a category is selected
  const visibleScenarios = effectiveCategory
    ? personaScenarios.filter((s) => s.category === effectiveCategory)
    : [];

  return (
    <div className="space-y-2">
      {/* Level 1: Category chips */}
      <div className="flex flex-wrap gap-1.5">
        {CATEGORY_ORDER.map((cat) => {
          const items = categoryMap.get(cat);
          if (!items) return null;
          const isActive = effectiveCategory === cat;
          const baseColor = CATEGORY_COLORS[cat] ?? 'bg-gray-100 text-gray-700 border-gray-300';
          const activeColor = CATEGORY_ACTIVE_COLORS[cat] ?? 'bg-gray-800 text-white border-gray-800';

          return (
            <button
              key={cat}
              className={cn(
                'rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors',
                isActive ? activeColor : baseColor,
                'hover:opacity-80',
              )}
              onClick={() => handleCategoryClick(cat)}
            >
              {CATEGORY_LABELS[cat]} {items.length}
            </button>
          );
        })}
      </div>

      {/* Level 2: Scenario chips */}
      <div className="flex flex-wrap gap-1.5">
        {visibleScenarios.map((s) => (
          <button
            key={s.id}
            className={cn(
              'flex items-center gap-1.5 rounded-lg border border-input bg-background px-2.5 py-1.5 text-xs transition-colors',
              'hover:bg-accent hover:text-accent-foreground',
            )}
            onClick={() => handleScenarioSelect(s.id)}
          >
            <span className="font-mono text-[10px] text-muted-foreground">{s.id}</span>
            <span className="font-medium">{s.label}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
