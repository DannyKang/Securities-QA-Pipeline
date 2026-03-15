/**
 * Component 5 — Behavior 5-1: ChatInput TDD.
 */
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { ChatInput } from '@/components/chat/ChatInput';

describe('ChatInput', () => {
  it('renders input element', () => {
    render(<ChatInput onSend={jest.fn()} isLoading={false} />);
    expect(screen.getByPlaceholderText(/증권/)).toBeInTheDocument();
  });

  it('calls onSend on Enter', () => {
    const onSend = jest.fn();
    render(<ChatInput onSend={onSend} isLoading={false} />);
    const input = screen.getByPlaceholderText(/증권/);
    fireEvent.change(input, { target: { value: '테스트 질문' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onSend).toHaveBeenCalledWith('테스트 질문');
  });

  it('does not send on Shift+Enter', () => {
    const onSend = jest.fn();
    render(<ChatInput onSend={onSend} isLoading={false} />);
    const input = screen.getByPlaceholderText(/증권/);
    fireEvent.change(input, { target: { value: '테스트' } });
    fireEvent.keyDown(input, { key: 'Enter', shiftKey: true });
    expect(onSend).not.toHaveBeenCalled();
  });

  it('does not send empty input', () => {
    const onSend = jest.fn();
    render(<ChatInput onSend={onSend} isLoading={false} />);
    const input = screen.getByPlaceholderText(/증권/);
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onSend).not.toHaveBeenCalled();
  });

  it('disables when isLoading', () => {
    render(<ChatInput onSend={jest.fn()} isLoading={true} />);
    const input = screen.getByPlaceholderText(/증권/);
    expect(input).toBeDisabled();
  });
});
