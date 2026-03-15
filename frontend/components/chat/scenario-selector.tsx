"use client";

import { useState } from "react";
import { scenarios, categoryLabels, categoryEmojis, categoryColors } from "@/lib/scenarios";

interface ScenarioSelectorProps {
  onSelect: (query: string) => void;
}

export function ScenarioSelector({ onSelect }: ScenarioSelectorProps) {
  const [activeCategory, setActiveCategory] = useState<string | null>(null);
  const categories = [...new Set(scenarios.map((s) => s.category))];

  const filtered = activeCategory
    ? scenarios.filter((s) => s.category === activeCategory)
    : [];

  return (
    <div className="space-y-2">
      {/* Category chips */}
      <div className="flex flex-wrap gap-1.5">
        <span className="text-[10px] text-gray-400 font-medium uppercase tracking-wider self-center mr-1">
          시나리오
        </span>
        {categories.map((cat) => (
          <button
            key={cat}
            onClick={() =>
              setActiveCategory(activeCategory === cat ? null : cat)
            }
            className={`rounded-full border px-3 py-1 text-xs font-medium transition-all ${
              activeCategory === cat
                ? categoryColors[cat]
                : "bg-white text-gray-600 border-gray-200 hover:bg-gray-50 hover:border-gray-300"
            }`}
          >
            {categoryEmojis[cat]} {categoryLabels[cat] || cat}
          </button>
        ))}
      </div>

      {/* Scenario chips */}
      {filtered.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pl-0.5">
          {filtered.map((s) => (
            <button
              key={s.id}
              onClick={() => onSelect(s.query)}
              className="rounded-full border border-gray-200 bg-white px-3 py-1 text-xs text-gray-600 hover:bg-indigo-50 hover:border-indigo-200 hover:text-indigo-700 transition-all shadow-sm"
            >
              {s.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
