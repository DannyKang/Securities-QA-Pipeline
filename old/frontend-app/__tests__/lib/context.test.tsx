/**
 * Component 3 — Behavior 3-1/3-2/3-3: AppContext TDD.
 */
import React from 'react';
import { render, act } from '@testing-library/react';
import { AppProvider, useAppContext } from '@/lib/context';

/** Helper to extract context values. */
function ContextReader({ onRead }: { onRead: (ctx: ReturnType<typeof useAppContext>) => void }) {
  const ctx = useAppContext();
  React.useEffect(() => { onRead(ctx); });
  return null;
}

describe('AppContext — Behavior 3-1: defaults', () => {
  it('persona defaults to analyst', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );
    expect(ctx!.persona).toBe('analyst');
  });

  it('scenarioId defaults to undefined', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );
    expect(ctx!.scenarioId).toBeUndefined();
  });

  it('rightPanelTab defaults to graph', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );
    expect(ctx!.rightPanelTab).toBe('graph');
  });

  it('rbacScope defaults to null', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );
    expect(ctx!.rbacScope).toBeNull();
  });
});

describe('AppContext — Behavior 3-2: state changes', () => {
  it('setPersona changes persona', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );
    act(() => { ctx!.setPersona('investor'); });
    expect(ctx!.persona).toBe('investor');
  });

  it('setScenarioId changes scenarioId', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );
    act(() => { ctx!.setScenarioId('F01'); });
    expect(ctx!.scenarioId).toBe('F01');
  });

  it('setActiveSubgraph changes subgraph', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );
    const sg = { nodes: [{ node_id: 'fp1', node_type: 'FUND_Product' }], edges: [] };
    act(() => { ctx!.setActiveSubgraph(sg); });
    expect(ctx!.activeSubgraph?.nodes).toHaveLength(1);
  });

  it('setRbacScope changes rbacScope', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );
    const scope = {
      accessible_node_types: ['FUND_Product'],
      accessible_domains: ['FUND_'],
      can_view_trace: false,
      can_view_sources: true,
    };
    act(() => { ctx!.setRbacScope(scope); });
    expect(ctx!.rbacScope?.can_view_trace).toBe(false);
  });
});

describe('AppContext — Behavior 3-3: persona change resets', () => {
  it('persona change resets scenarioId, subgraph, pipelineStages', () => {
    let ctx: ReturnType<typeof useAppContext> | undefined;
    render(
      <AppProvider>
        <ContextReader onRead={(c) => { ctx = c; }} />
      </AppProvider>
    );

    // Set some state first
    act(() => {
      ctx!.setScenarioId('F01');
      ctx!.setActiveSubgraph({ nodes: [{ node_id: 'fp1', node_type: 'FUND_Product' }], edges: [] });
      ctx!.setPipelineStages([{ stage: 'security', status: 'done', ms: 12 }]);
    });

    // Change persona — should reset
    act(() => { ctx!.setPersona('investor'); });

    expect(ctx!.scenarioId).toBeUndefined();
    expect(ctx!.activeSubgraph).toBeUndefined();
    expect(ctx!.pipelineStages).toHaveLength(0);
  });
});
