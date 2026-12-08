"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { Header } from "@/components/Header";
import { ApiError, listDocuments, uploadDocument, type DocumentOut } from "@/lib/api";
import { useRequireUser } from "@/lib/useRequireUser";

const LEVELS = [
  { value: 1, label: "1 · All employees" },
  { value: 2, label: "2 · Managers and admins" },
  { value: 3, label: "3 · Admins only" },
];

const STATUS_STYLE: Record<string, string> = {
  queued: "bg-stone-100 text-stone-600",
  processing: "bg-sky-50 text-sky-700 animate-pulse",
  indexed: "bg-brand-50 text-brand-700",
  failed: "bg-red-50 text-red-700",
  superseded: "bg-stone-100 text-stone-400 line-through",
};

function size(bytes: number) {
  return bytes > 1_048_576 ? `${(bytes / 1_048_576).toFixed(1)} MB` : `${Math.ceil(bytes / 1024)} KB`;
}

export default function DocumentsPage() {
  const { user, token, ready, logout } = useRequireUser();
  const [docs, setDocs] = useState<DocumentOut[]>([]);
  const [level, setLevel] = useState(1);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    if (!token) return;
    try {
      setDocs(await listDocuments(token));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) logout();
    }
  }, [token, logout]);

  useEffect(() => {
    // first load (through a resolved promise, so state is not set synchronously in the effect)
    Promise.resolve().then(refresh);
  }, [refresh]);

  // while something is being processed by the worker, refresh every 3 s
  const working = docs.some((d) => d.status === "queued" || d.status === "processing");
  useEffect(() => {
    if (!working) return;
    const id = setInterval(refresh, 3000);
    return () => clearInterval(id);
  }, [working, refresh]);

  async function upload(file: File) {
    if (!token) return;
    setBusy(true);
    setNotice(null);
    try {
      const r = await uploadDocument(token, file, level);
      setNotice({ kind: "ok", text: r.duplicate ? `"${file.name}" was already uploaded.` : `"${file.name}" uploaded. Processing…` });
      await refresh();
    } catch (err) {
      setNotice({ kind: "error", text: err instanceof ApiError ? err.message : "Upload failed: is the API running?" });
    } finally {
      setBusy(false);
    }
  }

  if (!ready || !user) return null;
  const isAdmin = user.role === "admin";

  return (
    <div className="min-h-screen">
      <Header />
      <main className="mx-auto max-w-5xl space-y-6 px-6 py-8">
        <div>
          <h1 className="text-2xl font-semibold">Documents</h1>
          <p className="mt-1 text-sm text-stone-500">
            {isAdmin
              ? `Documents of ${user.tenant}. Upload a PDF and choose who may see it.`
              : "The documents you can ask about (your company, up to your access level)."}
          </p>
        </div>

        {isAdmin && (
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              const f = e.dataTransfer.files[0];
              if (f) upload(f);
            }}
            className={`rounded-2xl border-2 border-dashed p-8 text-center transition ${
              dragging ? "border-brand-500 bg-brand-50" : "border-stone-300 bg-white"
            }`}
          >
            <p className="font-medium">{busy ? "Uploading…" : "Drop a PDF here"}</p>
            <p className="mt-1 text-sm text-stone-500">or</p>
            <div className="mt-3 flex flex-wrap items-center justify-center gap-3">
              <select
                value={level}
                onChange={(e) => setLevel(Number(e.target.value))}
                className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
              >
                {LEVELS.map((l) => (
                  <option key={l.value} value={l.value}>
                    Access level {l.label}
                  </option>
                ))}
              </select>
              <button
                disabled={busy}
                onClick={() => fileInput.current?.click()}
                className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-60"
              >
                Choose file
              </button>
              <input
                ref={fileInput}
                type="file"
                accept="application/pdf,.pdf"
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) upload(f);
                  e.target.value = "";            // allow choosing the same file again
                }}
              />
            </div>
            {notice && (
              <p className={`mt-4 text-sm ${notice.kind === "ok" ? "text-brand-700" : "text-red-700"}`}>{notice.text}</p>
            )}
          </div>
        )}

        <div className="overflow-hidden rounded-2xl border border-stone-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 text-left text-xs uppercase tracking-wide text-stone-500">
              <tr>
                <th className="px-4 py-3">File</th>
                <th className="px-4 py-3">Access</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Pages</th>
                <th className="px-4 py-3 text-right">Chunks</th>
                <th className="px-4 py-3">Uploaded</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {docs.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-stone-400">
                    No documents yet.
                  </td>
                </tr>
              )}
              {docs.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-3">
                    <bdi className="font-medium">{d.filename}</bdi>
                    <div className="text-xs text-stone-400">{size(d.size_bytes)}</div>
                    {d.error && <div className="mt-1 text-xs text-red-600">{d.error}</div>}
                  </td>
                  <td className="px-4 py-3">{d.access_level}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[d.status] ?? ""}`}>{d.status}</span>
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">{d.pages ?? "–"}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{d.chunks ?? "–"}</td>
                  <td className="px-4 py-3 text-xs text-stone-500">
                    {d.uploaded_by}
                    <div>{new Date(d.created_at).toLocaleString()}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </main>
    </div>
  );
}
