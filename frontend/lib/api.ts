// All calls from the UI to the Isnad API go through this file.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Me = { username: string; tenant: string; role: "employee" | "manager" | "admin"; clearance: number };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (!res.ok) {
    // FastAPI puts the error message in {"detail": "..."}
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : res.statusText;
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

// OAuth2 password flow: the API expects a FORM body, not JSON
export async function login(username: string, password: string): Promise<string> {
  const body = new URLSearchParams({ username, password });
  const data = await request<{ access_token: string }>("/auth/token", { method: "POST", body });
  return data.access_token;
}

export const getMe = (token: string) => request<Me>("/auth/me", {}, token);

// ---------- /ask/stream ----------
export type Citation = {
  number: number;
  source_file: string;
  page_start: number;
  page_end: number;
  headings: string[];
  snippet: string;
};

export type AskResponse = {
  question: string;
  answer: string;
  citations: Citation[];
  model: string;
  latency_ms: number;
  pii_redacted: string[];
  blocked: boolean;
  security_flags: string[];
};

type StreamHandlers = {
  onDelta: (text: string) => void;
  onDone: (result: AskResponse) => void;
  onError: (detail: string) => void;
};

/**
 * POST /ask/stream and read Server-Sent Events from the response body.
 * (The browser's EventSource only supports GET without headers, so we parse SSE ourselves.)
 */
export async function askStream(question: string, token: string, h: StreamHandlers, signal?: AbortSignal) {
  const res = await fetch(`${API_URL}/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ question }),
    signal,
  });
  if (!res.ok || !res.body) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, typeof body.detail === "string" ? body.detail : res.statusText);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    // events are separated by a blank line; the last piece may be incomplete -> keep it
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      let event = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (!data) continue;
      const payload = JSON.parse(data);
      if (event === "delta") h.onDelta(payload.text);
      else if (event === "done") h.onDone(payload as AskResponse);
      else if (event === "error") h.onError(payload.detail);
    }
  }
}

// ---------- /documents ----------
export type DocStatus = "queued" | "processing" | "indexed" | "failed" | "superseded";

export type DocumentOut = {
  id: number;
  filename: string;
  tenant: string;
  access_level: number;
  uploaded_by: string;
  size_bytes: number;
  status: DocStatus;
  pages: number | null;
  chunks: number | null;
  error: string | null;
  created_at: string;
  updated_at: string;
};

export const listDocuments = (token: string) => request<DocumentOut[]>("/documents", {}, token);

export function uploadDocument(token: string, file: File, accessLevel: number) {
  const body = new FormData();                 // multipart/form-data: the browser sets the boundary itself
  body.append("file", file);
  body.append("access_level", String(accessLevel));
  return request<{ document: DocumentOut; duplicate: boolean; message: string }>(
    "/documents",
    { method: "POST", body },
    token,
  );
}
