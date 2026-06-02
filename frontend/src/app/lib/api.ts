import { Message, SourceInfo } from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8002";

export async function fetchModels() {
  const res = await fetch(`${API_URL}/models`);
  if (!res.ok) throw new Error("Failed to load models");
  return res.json();
}

export async function fetchSearch(query: string, limit: number = 15) {
  const res = await fetch(`${API_URL}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, limit }),
  });
  if (!res.ok) throw new Error("Failed to search");
  return res.json();
}

export async function fetchPage(sectionId: string) {
  const res = await fetch(`${API_URL}/page?code=${sectionId}`);
  if (!res.ok) throw new Error("Failed to load page");
  return res.json();
}

export async function fetchGenerateTitle(query: string, response: string, model: string) {
  const res = await fetch(`${API_URL}/generate-title`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, response, model }),
  });
  if (!res.ok) throw new Error("Failed to generate title");
  return res.json();
}

export async function *streamChat(
  query: string,
  history: Message[],
  model: string,
  signal: AbortSignal
) {
  const res = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query,
      history: history.map((m) => ({ role: m.role, content: m.content })),
      model,
    }),
    signal,
  });

  if (!res.body) throw new Error("No response body");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";

    for (const line of parts) {
      if (!line.trim()) continue;
      try {
        yield JSON.parse(line);
      } catch {
        // Skip on JSON parse error
      }
    }
  }
}
