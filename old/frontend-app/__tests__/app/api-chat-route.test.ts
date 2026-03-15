/**
 * Component 9 — Behavior 9-1: API Route proxy TDD.
 * @jest-environment node
 */
import { POST } from '@/app/api/chat/route';

// Mock global fetch
const mockFetch = jest.fn();
global.fetch = mockFetch as unknown as typeof fetch;

describe('POST /api/chat', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    process.env.BACKEND_URL = 'http://localhost:8000';
  });

  it('proxies to backend /v1/chat', async () => {
    const mockBody = null;
    mockFetch.mockResolvedValueOnce({
      ok: true,
      body: mockBody,
      headers: new Headers({ 'content-type': 'text/plain' }),
    });

    const request = new Request('http://localhost:3000/api/chat', {
      method: 'POST',
      body: JSON.stringify({
        messages: [{ role: 'user', content: 'test' }],
        persona: 'investor',
      }),
      headers: { 'Content-Type': 'application/json' },
    });

    const response = await POST(request);

    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [url, opts] = mockFetch.mock.calls[0];
    expect(url).toBe('http://localhost:8000/v1/chat');
    const fetchBody = JSON.parse(opts.body);
    expect(fetchBody.persona).toBe('investor');
    expect(fetchBody.rag_mode).toBe('graphrag');
  });

  it('returns Data Stream Protocol headers', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      body: null,
      headers: new Headers(),
    });

    const request = new Request('http://localhost:3000/api/chat', {
      method: 'POST',
      body: JSON.stringify({ messages: [{ role: 'user', content: 'test' }] }),
      headers: { 'Content-Type': 'application/json' },
    });

    const response = await POST(request);
    expect(response.headers.get('x-vercel-ai-data-stream')).toBe('v1');
    expect(response.headers.get('Content-Type')).toContain('text/plain');
  });

  it('passes rag_mode as graphrag', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      body: null,
      headers: new Headers(),
    });

    const request = new Request('http://localhost:3000/api/chat', {
      method: 'POST',
      body: JSON.stringify({
        messages: [{ role: 'user', content: 'test' }],
        persona: 'analyst',
      }),
      headers: { 'Content-Type': 'application/json' },
    });

    await POST(request);
    const fetchBody = JSON.parse(mockFetch.mock.calls[0][1].body);
    expect(fetchBody.rag_mode).toBe('graphrag');
  });
});
