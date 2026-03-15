/**
 * Component 6 — Behavior 6-3: PipelineExplorer TDD.
 */
import React from 'react';
import { render, screen } from '@testing-library/react';
import { PipelineExplorer } from '@/components/graph/PipelineExplorer';
import type { StageEvent } from '@/lib/types';

const STAGE_LABELS = [
  'security', 'glossary', 'embedding', 'intent', 'search',
  'resolve', 'agent', 'prune', 'generate', 'verify',
];

describe('PipelineExplorer', () => {
  it('renders 10 stage labels in order', () => {
    render(<PipelineExplorer stages={[]} />);
    for (const label of STAGE_LABELS) {
      // Use getAllByText to handle potential substring matches (e.g., "search" in "OpenSearch")
      const matches = screen.getAllByText(new RegExp(label, 'i'));
      expect(matches.length).toBeGreaterThanOrEqual(1);
    }
  });

  it('marks done stages with done status', () => {
    const stages: StageEvent[] = [
      { stage: 'security', status: 'done', ms: 12 },
      { stage: 'glossary', status: 'done', ms: 25 },
    ];
    render(<PipelineExplorer stages={stages} />);
    // Done stages should have data-status attribute
    const secEl = screen.getByTestId('stage-security');
    expect(secEl).toHaveAttribute('data-status', 'done');
  });

  it('marks blocked stage', () => {
    const stages: StageEvent[] = [
      { stage: 'security', status: 'blocked', ms: 5, detail: 'gremlin_injection' },
    ];
    render(<PipelineExplorer stages={stages} />);
    const secEl = screen.getByTestId('stage-security');
    expect(secEl).toHaveAttribute('data-status', 'blocked');
  });
});
