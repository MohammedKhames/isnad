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
  document_id?: number | null;     // missing on answers saved before the source viewer existed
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
  conversation_id: number | null;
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
export async function askStream(
  question: string,
  conversationId: number | null,
  token: string,
  h: StreamHandlers,
  signal?: AbortSignal,
) {
  const res = await fetch(`${API_URL}/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ question, conversation_id: conversationId }),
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

// ---------- /conversations (sidebar history) ----------
export type ConversationOut = { id: number; title: string; created_at: string; updated_at: string };
export type ConversationDetail = ConversationOut & { turns: AskResponse[] };

export const listConversations = (token: string) => request<ConversationOut[]>("/conversations", {}, token);
export const getConversation = (token: string, id: number) => request<ConversationDetail>(`/conversations/${id}`, {}, token);

export const renameConversation = (token: string, id: number, title: string) =>
  request<ConversationOut>(
    `/conversations/${id}`,
    { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) },
    token,
  );

export async function deleteConversation(token: string, id: number) {
  const res = await fetch(`${API_URL}/conversations/${id}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok && res.status !== 404) throw new ApiError(res.status, res.statusText);
}

// ---------- source viewer ----------
export const getDocument = (token: string, id: number) => request<DocumentOut>(`/documents/${id}`, {}, token);

async function fetchBlob(path: string, token: string, signal?: AbortSignal): Promise<Blob> {
  const res = await fetch(`${API_URL}${path}`, { headers: { Authorization: `Bearer ${token}` }, signal });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  return res.blob();
}

export type Box = { x0: number; y0: number; x1: number; y1: number };   // fractions of the page

/** The page as an image. <img src> cannot send our token, so we fetch it and use a blob: URL.
 *  `box` = where the cited passage is on the page (if it was found), for zooming to it. */
// Bump when the page renderer changes: pages are cached by the browser for an hour, and an old cached
// image (found on 9 Dec 2026) kept showing the old one-line highlight with no zoom box.
const RENDER_VERSION = "2";

export async function getPageImage(token: string, documentId: number, page: number, highlight?: string, signal?: AbortSignal) {
  const q = new URLSearchParams({ v: RENDER_VERSION });
  if (highlight) q.set("highlight", highlight.slice(0, 400));
  const res = await fetch(`${API_URL}/documents/${documentId}/pages/${page}?${q}`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  const raw = res.headers.get("X-Highlight-Box");
  const n = raw?.split(",").map(Number);
  const box: Box | null = n && n.length === 4 && n.every(Number.isFinite) ? { x0: n[0], y0: n[1], x1: n[2], y1: n[3] } : null;
  return { blob: await res.blob(), box };
}

export const getDocumentFile = (token: string, documentId: number) => fetchBlob(`/documents/${documentId}/file`, token);

// ---------- /admin/stats (dashboard) ----------
export type NameCount = { name: string; count: number };
export type Stats = {
  tenant: string;
  days: number;
  questions: number;
  conversations: number;
  active_users: number;
  avg_latency_ms: number | null;
  p95_latency_ms: number | null;
  blocked: number;
  pii_masked: number;
  not_in_documents: number;
  fallback_answers: number;
  per_day: { day: string; questions: number; blocked: number }[];
  models: NameCount[];
  top_sources: NameCount[];
  documents: NameCount[];
  pages_indexed: number;
  chunks_indexed: number;
  recent_blocked: { when: string; username: string; question: string; flags: string[] }[];
};

export const getStats = (token: string, days: number) => request<Stats>(`/admin/stats?days=${days}`, {}, token);
