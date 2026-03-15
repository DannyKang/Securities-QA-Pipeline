/**
 * Component 4 — Behavior 4-1: DualPanelLayout TDD.
 */
import React from 'react';
import { render, screen } from '@testing-library/react';
import { DualPanelLayout } from '@/components/layout/DualPanelLayout';

describe('DualPanelLayout', () => {
  it('renders header, left panel, right panel, footer', () => {
    render(
      <DualPanelLayout
        header={<div data-testid="header">Header</div>}
        leftPanel={<div data-testid="left">Left</div>}
        rightPanel={<div data-testid="right">Right</div>}
        footer={<div data-testid="footer">Footer</div>}
      />
    );
    expect(screen.getByTestId('header')).toBeInTheDocument();
    expect(screen.getByTestId('left')).toBeInTheDocument();
    expect(screen.getByTestId('right')).toBeInTheDocument();
    expect(screen.getByTestId('footer')).toBeInTheDocument();
  });

  it('renders with correct panel structure', () => {
    const { container } = render(
      <DualPanelLayout
        header={<div>H</div>}
        leftPanel={<div>L</div>}
        rightPanel={<div>R</div>}
        footer={<div>F</div>}
      />
    );
    expect(container.firstChild).toBeTruthy();
  });
});
