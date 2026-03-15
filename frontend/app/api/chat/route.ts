import { NextRequest } from "next/server";

const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

export async function POST(req: NextRequest) {
  const body = await req.json();

  try {
    const backendResp = await fetch(`${BACKEND_URL}/v1/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

    if (!backendResp.ok) {
      const text = await backendResp.text();
      return new Response(
        `data: ${JSON.stringify({ type: "answer_chunk", text: `Backend error: ${backendResp.status} ${text}` })}\n\ndata: ${JSON.stringify({ type: "done", sources: [], subgraph: { nodes: [], edges: [] }, validation: null, data_sources_used: [] })}\n\n`,
        {
          headers: {
            "Content-Type": "text/event-stream",
            "Cache-Control": "no-cache",
          },
        }
      );
    }

    // Stream-through from backend SSE to client
    const stream = new ReadableStream({
      async start(controller) {
        const reader = backendResp.body?.getReader();
        if (!reader) {
          controller.close();
          return;
        }
        const decoder = new TextDecoder();
        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            controller.enqueue(value);
          }
        } catch {
          const errorChunk = new TextEncoder().encode(
            `data: ${JSON.stringify({ type: "answer_chunk", text: "스트리밍 중 오류가 발생했습니다." })}\n\n`
          );
          controller.enqueue(errorChunk);
        } finally {
          controller.close();
        }
      },
    });

    return new Response(stream, {
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
      },
    });
  } catch (error) {
    return new Response(
      `data: ${JSON.stringify({ type: "answer_chunk", text: "Backend 서버에 연결할 수 없습니다." })}\n\ndata: ${JSON.stringify({ type: "done", sources: [], subgraph: { nodes: [], edges: [] }, validation: null, data_sources_used: [] })}\n\n`,
      {
        headers: {
          "Content-Type": "text/event-stream",
          "Cache-Control": "no-cache",
        },
      }
    );
  }
}
