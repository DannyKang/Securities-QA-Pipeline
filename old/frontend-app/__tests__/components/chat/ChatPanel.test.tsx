/**
 * Component 5 — Behavior 5-5: ChatPanel TDD (hook-level mock).
 */
import React from 'react';
import { render, screen, act } from '@testing-library/react';
import { AppProvider } from '@/lib/context';
import { ChatPanel } from '@/components/chat/ChatPanel';

// Mock useChat hook
const mockAppend = jest.fn();
const mockSetMessages = jest.fn();
let mockMessages: Array<{ id: string; role: string; content: string; annotations?: unknown[] }> = [];
let mockData: unknown[] = [];
let mockIsLoading = false;

jest.mock('@ai-sdk/react', () => ({
  useChat: jest.fn(({ body }: { body?: Record<string, unknown> }) => {
    // Verify persona is passed in body
    if (body?.persona) {
      (global as Record<string, unknown>).__lastPersona = body.persona;
    }
    return {
      messages: mockMessages,
      append: mockAppend,
      setMessages: mockSetMessages,
      data: mockData,
      isLoading: mockIsLoading,
    };
  }),
}));

function Wrapper({ children }: { children: React.ReactNode }) {
  return <AppProvider>{children}</AppProvider>;
}

describe('ChatPanel', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockMessages = [];
    mockData = [];
    mockIsLoading = false;
  });

  it('renders chat panel', () => {
    render(<ChatPanel />, { wrapper: Wrapper });
    expect(screen.getByPlaceholderText(/증권/)).toBeInTheDocument();
  });

  it('passes persona in useChat body', () => {
    render(<ChatPanel />, { wrapper: Wrapper });
    expect((global as Record<string, unknown>).__lastPersona).toBe('analyst');
  });

  it('renders messages', () => {
    mockMessages = [
      { id: '1', role: 'user', content: '테스트 질문' },
      { id: '2', role: 'assistant', content: '테스트 응답' },
    ];
    render(<ChatPanel />, { wrapper: Wrapper });
    expect(screen.getByText('테스트 질문')).toBeInTheDocument();
    expect(screen.getByText('테스트 응답')).toBeInTheDocument();
  });
});
