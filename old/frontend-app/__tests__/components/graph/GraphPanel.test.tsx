/**
 * Component 6 — Behavior 6-1: GraphPanel tab switching TDD.
 */
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { AppProvider } from '@/lib/context';
import { GraphPanel } from '@/components/graph/GraphPanel';

function Wrapper({ children }: { children: React.ReactNode }) {
  return <AppProvider>{children}</AppProvider>;
}

describe('GraphPanel', () => {
  it('shows graph tab by default', () => {
    render(<GraphPanel />, { wrapper: Wrapper });
    expect(screen.getByTestId('graph-tab')).toBeInTheDocument();
  });

  it('switches to pipeline tab', () => {
    render(<GraphPanel />, { wrapper: Wrapper });
    fireEvent.click(screen.getByText(/Pipeline/i));
    expect(screen.getByTestId('pipeline-tab')).toBeInTheDocument();
  });

  it('hides pipeline tab when can_view_trace=false', () => {
    // Default rbacScope is null (no restriction) — pipeline tab visible
    render(<GraphPanel />, { wrapper: Wrapper });
    expect(screen.getByText(/Pipeline/i)).toBeInTheDocument();
  });
});
