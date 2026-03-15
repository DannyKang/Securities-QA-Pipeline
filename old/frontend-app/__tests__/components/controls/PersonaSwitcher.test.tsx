/**
 * Component 8 — Behavior 8-1: PersonaSwitcher TDD.
 */
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { AppProvider } from '@/lib/context';
import { PersonaSwitcher } from '@/components/controls/PersonaSwitcher';

function Wrapper({ children }: { children: React.ReactNode }) {
  return <AppProvider>{children}</AppProvider>;
}

describe('PersonaSwitcher', () => {
  it('renders 4 persona options', () => {
    render(<PersonaSwitcher />, { wrapper: Wrapper });
    expect(screen.getByText('애널리스트')).toBeInTheDocument();
    expect(screen.getByText('투자자')).toBeInTheDocument();
    expect(screen.getByText('컴플라이언스')).toBeInTheDocument();
    expect(screen.getByText('발표자')).toBeInTheDocument();
  });

  it('analyst is selected by default', () => {
    render(<PersonaSwitcher />, { wrapper: Wrapper });
    const analystBtn = screen.getByTestId('persona-analyst');
    expect(analystBtn).toHaveAttribute('data-active', 'true');
  });

  it('clicking persona changes selection', () => {
    render(<PersonaSwitcher />, { wrapper: Wrapper });
    fireEvent.click(screen.getByText('투자자'));
    const investorBtn = screen.getByTestId('persona-investor');
    expect(investorBtn).toHaveAttribute('data-active', 'true');
  });
});
