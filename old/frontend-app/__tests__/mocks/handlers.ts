/**
 * msw handlers — TDD Feedback #1: Data Stream Protocol SSE mock.
 */
import { http, HttpResponse, delay } from 'msw';

/** Minimal Data Stream Protocol stage event chunk. */
function stageChunk(stage: string, status: string, ms: number, detail?: string) {
  const payload = JSON.stringify({ stage, status, ms, detail: detail ?? null });
  return `2:[${payload}]\n`;
}

/** Minimal Data Stream Protocol text chunk. */
function textChunk(text: string) {
  return `0:${JSON.stringify(text)}\n`;
}

/** Minimal Data Stream Protocol done annotation. */
function doneAnnotation(data: Record<string, unknown>) {
  return `8:[${JSON.stringify(data)}]\n`;
}

export const chatHandlers = [
  http.post('/api/chat', async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    const persona = (body.persona as string) ?? 'analyst';

    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      async start(controller) {
        // Stage events
        controller.enqueue(encoder.encode(stageChunk('security', 'done', 12)));
        await delay(10);
        controller.enqueue(encoder.encode(stageChunk('glossary', 'done', 25)));
        await delay(10);
        controller.enqueue(encoder.encode(stageChunk('intent', 'done', 30)));
        await delay(10);

        // Answer text
        controller.enqueue(encoder.encode(textChunk('테스트 응답입니다.')));
        await delay(10);

        // Done annotation
        controller.enqueue(
          encoder.encode(
            doneAnnotation({
              sources: [
                { node_id: 'fp1', node_type: 'FUND_Product', node_label: '테스트펀드', text: '테스트 출처' },
              ],
              subgraph: {
                nodes: [{ node_id: 'fp1', node_type: 'FUND_Product' }],
                edges: [],
              },
              rbac_scope: {
                accessible_node_types: ['FUND_Product'],
                accessible_domains: ['FUND_'],
                can_view_trace: persona === 'compliance',
                can_view_sources: true,
              },
              hallucination_result: {
                confidence_label: 'high',
                final_score: 0.92,
              },
            })
          )
        );

        controller.close();
      },
    });

    return new HttpResponse(stream, {
      headers: {
        'Content-Type': 'text/plain; charset=utf-8',
        'x-vercel-ai-data-stream': 'v1',
      },
    });
  }),
];

export { stageChunk, textChunk, doneAnnotation };
