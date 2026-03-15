/**
 * Component 5 — Behavior 5-2: ChatMessage + ConfidenceBadge TDD.
 */
import React from 'react';
import { render, screen } from '@testing-library/react';
import { ChatMessage } from '@/components/chat/ChatMessage';

describe('ChatMessage', () => {
  it('renders user message with user styling', () => {
    render(<ChatMessage role="user" content="테스트" />);
    expect(screen.getByText('테스트')).toBeInTheDocument();
  });

  it('renders assistant message', () => {
    render(<ChatMessage role="assistant" content="응답입니다" />);
    expect(screen.getByText('응답입니다')).toBeInTheDocument();
  });

  it('shows ConfidenceBadge when hallucination_result present (high)', () => {
    render(
      <ChatMessage
        role="assistant"
        content="답변"
        annotation={{ hallucination_result: { confidence_label: 'high', final_score: 0.92 } }}
      />
    );
    expect(screen.getByTestId('confidence-badge')).toBeInTheDocument();
    expect(screen.getByText(/high/i)).toBeInTheDocument();
  });

  it('shows medium badge', () => {
    render(
      <ChatMessage
        role="assistant"
        content="답변"
        annotation={{ hallucination_result: { confidence_label: 'medium', final_score: 0.65 } }}
      />
    );
    expect(screen.getByText(/medium/i)).toBeInTheDocument();
  });

  it('shows low badge', () => {
    render(
      <ChatMessage
        role="assistant"
        content="답변"
        annotation={{ hallucination_result: { confidence_label: 'low', final_score: 0.3 } }}
      />
    );
    expect(screen.getByText(/low/i)).toBeInTheDocument();
  });

  it('does not show badge when no hallucination_result', () => {
    render(<ChatMessage role="assistant" content="답변" />);
    expect(screen.queryByTestId('confidence-badge')).not.toBeInTheDocument();
  });
});
