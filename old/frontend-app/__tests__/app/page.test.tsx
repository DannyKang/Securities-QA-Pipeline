/**
 * Component 10 — Behavior 10-1/10-2: Page + Layout TDD.
 */
import React from 'react';
import { render, screen } from '@testing-library/react';
import RootLayout from '@/app/layout';
import Home from '@/app/page';
import { AppProvider } from '@/lib/context';

// Mock child components to isolate page-level tests
jest.mock('@/components/chat/ChatPanel', () => ({
  ChatPanel: () => <div data-testid="chat-panel">ChatPanel</div>,
}));
jest.mock('@/components/graph/GraphPanel', () => ({
  GraphPanel: () => <div data-testid="graph-panel">GraphPanel</div>,
}));
jest.mock('@/components/controls/PersonaSwitcher', () => ({
  PersonaSwitcher: () => <div data-testid="persona-switcher">PersonaSwitcher</div>,
}));
jest.mock('@/components/controls/ScenarioPresets', () => ({
  ScenarioPresets: () => <div data-testid="scenario-presets">ScenarioPresets</div>,
}));
jest.mock('@ai-sdk/react', () => ({
  useChat: jest.fn(() => ({
    messages: [], append: jest.fn(), setMessages: jest.fn(), data: [], isLoading: false,
  })),
}));

function Wrapper({ children }: { children: React.ReactNode }) {
  return <AppProvider>{children}</AppProvider>;
}

describe('Home page', () => {
  it('renders DualPanelLayout with ChatPanel and GraphPanel', () => {
    render(<Home />, { wrapper: Wrapper });
    expect(screen.getByTestId('chat-panel')).toBeInTheDocument();
    expect(screen.getByTestId('graph-panel')).toBeInTheDocument();
  });

  it('renders PersonaSwitcher', () => {
    render(<Home />, { wrapper: Wrapper });
    expect(screen.getByTestId('persona-switcher')).toBeInTheDocument();
  });

  it('renders ScenarioPresets', () => {
    render(<Home />, { wrapper: Wrapper });
    expect(screen.getByTestId('scenario-presets')).toBeInTheDocument();
  });

  it('displays Securities Ontology GraphRAG branding', () => {
    render(<Home />, { wrapper: Wrapper });
    const matches = screen.getAllByText(/Securities Ontology GraphRAG/i);
    expect(matches.length).toBeGreaterThanOrEqual(1);
  });
});
