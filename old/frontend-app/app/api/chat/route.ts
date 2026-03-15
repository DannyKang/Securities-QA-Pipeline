const BACKEND_URL = process.env.GRAPHRAG_BACKEND_URL ?? process.env.BACKEND_URL ?? 'http://localhost:8000';

/**
 * Transform backend SSE stream into Vercel AI SDK data stream format.
 * Backend sends: data: {"type":"stage",...}\n\n  and  data: {"type":"answer","content":"..."}\n\n
 * AI SDK expects: 0:"text"\n  for text chunks and  2:[{...}]\n  for data annotations.
 */
function transformSSEToDataStream(sseStream: ReadableStream<Uint8Array>): ReadableStream<Uint8Array> {
  const decoder = new TextDecoder();
  const encoder = new TextEncoder();
  let buffer = '';

  return new ReadableStream({
    async start(controller) {
      const reader = sseStream.getReader();
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop() ?? '';

          for (const line of lines) {
            const trimmed = line.trim();
            if (!trimmed.startsWith('data: ')) continue;

            try {
              const payload = JSON.parse(trimmed.slice(6));

              if (payload.type === 'answer' && payload.content) {
                // Text chunk → AI SDK format: 0:"text"\n
                controller.enqueue(encoder.encode(`0:${JSON.stringify(payload.content)}\n`));
              } else if (payload.type === 'done') {
                // Done event with sources/subgraph → message annotation: 8:[{...}]\n
                const annotation: Record<string, unknown> = {};
                if (payload.sources) annotation.sources = payload.sources;
                if (payload.subgraph) annotation.subgraph = payload.subgraph;
                if (payload.rbac_scope) annotation.rbac_scope = payload.rbac_scope;
                if (payload.hallucination_result) annotation.hallucination_result = payload.hallucination_result;
                controller.enqueue(encoder.encode(`8:[${JSON.stringify(annotation)}]\n`));
              } else if (payload.type === 'stage') {
                // Pipeline stage event → data annotation: 2:[{...}]\n
                const stageData: Record<string, unknown> = { stage: payload.stage, status: payload.status, ms: payload.ms };
                if (payload.detail) stageData.detail = payload.detail;
                controller.enqueue(encoder.encode(`2:${JSON.stringify([stageData])}\n`));
              }
            } catch {
              // Skip unparseable lines
            }
          }
        }
        // Finish stream
        controller.enqueue(encoder.encode('d:{"finishReason":"stop"}\n'));
        controller.close();
      } catch (err) {
        controller.enqueue(encoder.encode(`3:${JSON.stringify(String(err))}\n`));
        controller.close();
      } finally {
        reader.releaseLock();
      }
    },
  });
}

export async function POST(request: Request) {
  const body = await request.json();
  const { messages, persona = 'analyst' } = body;

  const requestBody = JSON.stringify({
    messages,
    persona,
    rag_mode: 'graphrag',
  });

  let backendResponse: Response;
  try {
    backendResponse = await fetch(`${BACKEND_URL}/v1/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: requestBody,
    });
  } catch (err) {
    // Backend unreachable — return error as AI SDK stream
    const encoder = new TextEncoder();
    const errorStream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(`0:${JSON.stringify('백엔드 서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요.')}\n`));
        controller.enqueue(encoder.encode('d:{"finishReason":"stop"}\n'));
        controller.close();
      },
    });
    return new Response(errorStream, {
      headers: {
        'Content-Type': 'text/plain; charset=utf-8',
        'x-vercel-ai-data-stream': 'v1',
      },
    });
  }

  if (!backendResponse.ok) {
    const errorText = typeof backendResponse.text === 'function'
      ? await backendResponse.text().catch(() => '알 수 없는 오류')
      : '알 수 없는 오류';
    const encoder = new TextEncoder();
    const errorStream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(`0:${JSON.stringify(`백엔드 오류 (${backendResponse.status}): ${errorText.slice(0, 200)}`)}\n`));
        controller.enqueue(encoder.encode('d:{"finishReason":"stop"}\n'));
        controller.close();
      },
    });
    return new Response(errorStream, {
      headers: {
        'Content-Type': 'text/plain; charset=utf-8',
        'x-vercel-ai-data-stream': 'v1',
      },
    });
  }

  if (!backendResponse.body) {
    return new Response(null, {
      headers: {
        'Content-Type': 'text/plain; charset=utf-8',
        'x-vercel-ai-data-stream': 'v1',
      },
    });
  }

  const dataStream = transformSSEToDataStream(backendResponse.body);

  return new Response(dataStream, {
    headers: {
      'Content-Type': 'text/plain; charset=utf-8',
      'x-vercel-ai-data-stream': 'v1',
    },
  });
}
