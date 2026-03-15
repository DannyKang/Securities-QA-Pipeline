/**
 * Component 13: Integration Tests.
 */
import React from 'react';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { AppProvider, useAppContext } from '@/lib/context';
import { ScenarioPresets } from '@/components/controls/ScenarioPresets';
import { ChatMessage } from '@/components/chat/ChatMessage';
import { PersonaSwitcher } from '@/components/controls/PersonaSwitcher';
import { GraphPanel } from '@/components/graph/GraphPanel';
import type { MessageAnnotation } from '@/lib/types';

// Mock useChat for ChatPanel
jest.mock('@ai-sdk/react', () => ({
  useChat: jest.fn(() => ({
    messages: [], append: jest.fn(), setMessages: jest.fn(), data: [], isLoading: false,
  })),
}));

function ContextReader({ onRead }: { onRead: (ctx: ReturnType<typeof useAppContext>) => void }) {
  const ctx = useAppContext();
  React.useEffect(() => { onRead(ctx); });
  return null;
}

// ── Integration 13-2: 페르소나 변경 → RBAC UI 제어 ──

describe('Integration — Persona → RBAC UI', () => {
  it('investor persona → pipeline tab visible (null rbacScope allows all)', () => {
    render(
      <AppProvider>
        <PersonaSwitcher />
        <GraphPanel />
      </AppProvider>
    );

    // Default: analyst — pipeline tab should be visible
    expect(screen.getByText(/Pipeline/i)).toBeInTheDocument();

    // Switch to investor
    fireEvent.click(screen.getByText('투자자'));
    // Pipeline tab still visible (rbacScope is null = no restriction)
    expect(screen.getByText(/Pipeline/i)).toBeInTheDocument();
  });
});

// ── Integration 13-3: 시나리오-페르소나 자동전환 E2E ──

describe('Integration — Scenario-Persona Auto-switch', () => {
  it('analyst → F01 → auto-switches to investor', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;

    render(
      <AppProvider>
        <ScenarioPresets />
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );

    // Default: analyst
    expect(ctx!.persona).toBe('analyst');

    // Expand fund category, then click F01 (investor scenario)
    fireEvent.click(screen.getByText(/펀드/));
    fireEvent.click(screen.getByText(/클래스별 수익률/));

    // Should auto-switch to investor
    expect(ctx!.persona).toBe('investor');
  });

  it('C01 on analyst → no switch (already correct)', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;

    render(
      <AppProvider>
        <ScenarioPresets />
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );

    // Expand corp category, then click C01
    fireEvent.click(screen.getByText(/기업/));
    fireEvent.click(screen.getByText(/대한항공 매출액/));
    expect(ctx!.persona).toBe('analyst');
  });
});

// ── Integration 13-4: ConfidenceBadge E2E ──

describe('Integration — ConfidenceBadge', () => {
  it('assistant message with hallucination_result → shows badge', () => {
    const annotation: MessageAnnotation = {
      hallucination_result: { confidence_label: 'high', final_score: 0.92 },
    };

    render(
      <ChatMessage
        role="assistant"
        content="테스트 응답"
        annotation={annotation}
      />
    );

    expect(screen.getByTestId('confidence-badge')).toBeInTheDocument();
    expect(screen.getByText(/high/i)).toBeInTheDocument();
    expect(screen.getByText(/92%/)).toBeInTheDocument();
  });

  it('assistant message without annotation → no badge', () => {
    render(<ChatMessage role="assistant" content="답변" />);
    expect(screen.queryByTestId('confidence-badge')).not.toBeInTheDocument();
  });
});
