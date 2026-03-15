'use client';

import { DualPanelLayout } from '@/components/layout/DualPanelLayout';
import { ChatPanel } from '@/components/chat/ChatPanel';
import { GraphPanel } from '@/components/graph/GraphPanel';
import { PersonaSwitcher } from '@/components/controls/PersonaSwitcher';
import { ScenarioPresets } from '@/components/controls/ScenarioPresets';
import { Badge } from '@/components/ui/badge';
import { useAppContext } from '@/lib/context';

const PERSONA_LABELS: Record<string, string> = {
  analyst: '애널리스트',
  investor: '투자자',
  compliance: '컴플라이언스',
  presenter: '발표자',
};

export default function Home() {
  const { persona } = useAppContext();

  return (
    <DualPanelLayout
      header={
        <div className="flex items-center justify-between gap-3">
          <h1 className="text-lg font-semibold whitespace-nowrap">Securities Ontology GraphRAG</h1>
          <PersonaSwitcher />
        </div>
      }
      leftPanel={
        <div className="flex h-full flex-col">
          <div className="border-b p-3 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium">시나리오 (4)</span>
              <Badge variant="default">GraphRAG</Badge>
            </div>
            <ScenarioPresets />
          </div>
          <div className="flex-1 min-h-0">
            <ChatPanel />
          </div>
        </div>
      }
      rightPanel={<GraphPanel />}
      footer={
        <div className="flex items-center gap-4 text-xs">
          <Badge variant="default">GraphRAG</Badge>
          <Badge className="bg-emerald-600 text-white hover:bg-emerald-700">
            Persona: {PERSONA_LABELS[persona] ?? persona}
          </Badge>
          <span className="text-muted-foreground">증권 온톨로지 QA</span>
          <span className="ml-auto">v0.1.0</span>
        </div>
      }
    />
  );
}
