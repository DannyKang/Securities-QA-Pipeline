/**
 * Component 8 — Behavior 8-2: ScenarioPresets + 페르소나 자동전환 + RBAC 필터링.
 */
import React from 'react';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { AppProvider, useAppContext } from '@/lib/context';
import { ScenarioPresets } from '@/components/controls/ScenarioPresets';

/** Helper to read/set context. */
function ContextHelper({ onRead }: { onRead: (ctx: ReturnType<typeof useAppContext>) => void }) {
  const ctx = useAppContext();
  React.useEffect(() => { onRead(ctx); });
  return <span data-testid="persona-value">{ctx.persona}</span>;
}

describe('ScenarioPresets', () => {
  it('scenarios are collapsed by default — only category chips visible', () => {
    render(
      <AppProvider>
        <ScenarioPresets />
        <ContextHelper onRead={() => {}} />
      </AppProvider>
    );
    // Category chips visible
    expect(screen.getByText(/펀드/)).toBeInTheDocument();
    expect(screen.getByText(/기업/)).toBeInTheDocument();
    // Scenario chips NOT visible (collapsed)
    expect(screen.queryByText(/클래스별 수익률/)).not.toBeInTheDocument();
    expect(screen.queryByText(/대한항공 매출액/)).not.toBeInTheDocument();
  });

  it('clicking category expands its scenarios', () => {
    render(
      <AppProvider>
        <ScenarioPresets />
        <ContextHelper onRead={() => {}} />
      </AppProvider>
    );
    // Click "펀드" category
    fireEvent.click(screen.getByText(/펀드/));
    // Fund scenarios visible
    expect(screen.getByText(/클래스별 수익률/)).toBeInTheDocument();
    // Corp scenarios still hidden
    expect(screen.queryByText(/대한항공 매출액/)).not.toBeInTheDocument();
  });

  it('investor hides corp and cross_domain category chips', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ScenarioPresets />
        <ContextHelper onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );

    act(() => { ctx!.setPersona('investor'); });

    // Fund and macro category chips visible
    expect(screen.getByText(/펀드/)).toBeInTheDocument();
    expect(screen.getByText(/매크로/)).toBeInTheDocument();

    // Corp and cross category chips hidden
    expect(screen.queryByText(/^기업/)).not.toBeInTheDocument();
    expect(screen.queryByText(/크로스/)).not.toBeInTheDocument();
  });

  it('compliance hides fund category chip', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ScenarioPresets />
        <ContextHelper onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );

    act(() => { ctx!.setPersona('compliance'); });

    // Corp and macro category chips visible
    expect(screen.getByText(/기업/)).toBeInTheDocument();
    expect(screen.getByText(/매크로/)).toBeInTheDocument();

    // Fund category chip hidden
    expect(screen.queryByText(/펀드/)).not.toBeInTheDocument();
  });

  it('F01 auto-switches persona to investor', () => {
    render(
      <AppProvider>
        <ScenarioPresets />
        <ContextHelper onRead={() => {}} />
      </AppProvider>
    );

    expect(screen.getByTestId('persona-value')).toHaveTextContent('analyst');
    // Expand fund category, then click F01
    fireEvent.click(screen.getByText(/펀드/));
    fireEvent.click(screen.getByText(/클래스별 수익률/));
    expect(screen.getByTestId('persona-value')).toHaveTextContent('investor');
  });

  it('does not switch when already correct persona', () => {
    render(
      <AppProvider>
        <ScenarioPresets />
        <ContextHelper onRead={() => {}} />
      </AppProvider>
    );

    // Expand corp category, then click C01
    fireEvent.click(screen.getByText(/기업/));
    fireEvent.click(screen.getByText(/대한항공 매출액/));
    expect(screen.getByTestId('persona-value')).toHaveTextContent('analyst');
  });
});
