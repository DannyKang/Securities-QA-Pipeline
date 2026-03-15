/**
 * Component 5 — Behavior 5-4: MessageTrace + JSON 파싱 TDD (피드백 #3).
 */
import React from 'react';
import { render, screen } from '@testing-library/react';
import { MessageTrace } from '@/components/chat/MessageTrace';
import type { SourceReference, RbacScope } from '@/lib/types';

describe('MessageTrace', () => {
  const sources: SourceReference[] = [
    { node_id: 'fp1', node_type: 'FUND_Product', node_label: '테스트펀드', text: '일반 텍스트 출처' },
  ];

  it('renders source list', () => {
    render(<MessageTrace sources={sources} />);
    expect(screen.getByText('FUND_Product')).toBeInTheDocument();
    expect(screen.getByText('테스트펀드')).toBeInTheDocument();
  });

  it('shows "출처 없음" for empty sources', () => {
    render(<MessageTrace sources={[]} />);
    expect(screen.getByText(/출처 없음/)).toBeInTheDocument();
  });

  it('hides panel when can_view_sources=false', () => {
    const scope: RbacScope = {
      accessible_node_types: [],
      accessible_domains: [],
      can_view_trace: false,
      can_view_sources: false,
    };
    const { container } = render(<MessageTrace sources={sources} rbacScope={scope} />);
    expect(container.firstChild).toBeNull();
  });

  it('parses JSON text as key-value table', () => {
    const jsonSources: SourceReference[] = [
      {
        node_id: 'ff1',
        node_type: 'FUND_Fee',
        node_label: '수수료',
        text: '{"fee_type":"총보수","rate":1.42}',
      },
    ];
    render(<MessageTrace sources={jsonSources} />);
    expect(screen.getByText('fee_type')).toBeInTheDocument();
    expect(screen.getByText('총보수')).toBeInTheDocument();
    expect(screen.getByText('1.42')).toBeInTheDocument();
  });

  it('renders plain text when JSON parse fails', () => {
    const plainSources: SourceReference[] = [
      {
        node_id: 'fp1',
        node_type: 'FUND_Product',
        node_label: '펀드',
        text: '이것은 일반 텍스트입니다',
      },
    ];
    render(<MessageTrace sources={plainSources} />);
    expect(screen.getByText('이것은 일반 텍스트입니다')).toBeInTheDocument();
  });
});
