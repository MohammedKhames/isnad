"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { Header } from "@/components/Header";
import { IconDocs, IconUpload } from "@/components/Icons";
import { ApiError, listDocuments, uploadDocument, type DocumentOut } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { useRequireUser } from "@/lib/useRequireUser";

const STATUS_STYLE: Record<string, string> = {
  queued: "bg-card2 text-muted",
  processing: "bg-amber/10 text-amber animate-pulse",
  indexed: "bg-mint/10 text-mint",
  failed: "bg-danger/10 text-danger",
  superseded: "bg-card2 text-faint line-through",
};

const LEVEL_STYLE = ["", "bg-card2 text-muted", "bg-amber/10 text-amber", "bg-danger/10 text-danger"];

function size(bytes: number) {
  return bytes > 1_048_576 ? `${(bytes / 1_048_576).toFixed(1)} MB` : `${Math.ceil(bytes / 1024)} KB`;
}

export default function DocumentsPage() {
  const { user, token, ready, logout } = useRequireUser();
  const { t, lang } = useLang();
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
    Promise.resolve().then(refresh);
  }, [refresh]);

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
      setNotice({ kind: "ok", text: `${file.name} ${r.duplicate ? t("dup") : t("uploaded")}` });
      await refresh();
    } catch (err) {
      setNotice({ kind: "error", text: err instanceof ApiError ? err.message : t("uploadFailed") });
    } finally {
      setBusy(false);
    }
  }

  if (!ready || !user) return null;
  const isAdmin = user.role === "admin";
  const levels = [t("lvl1"), t("lvl2"), t("lvl3")];
  const statusLabel = (s: string) => t(s as "queued");

  return (
    <div className="min-h-screen">
      <Header />
      <main className="mx-auto max-w-5xl space-y-6 px-5 py-10">
        <div className="rise">
          <h1 className="text-2xl font-semibold tracking-tight">{t("docsTitle")}</h1>
          <p className="mt-1 text-sm text-muted">{isAdmin ? t("docsAdmin") : t("docsUser")}</p>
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
            className={`rise flex flex-col items-center rounded-2xl border-2 border-dashed p-10 text-center transition ${
              dragging ? "border-mint bg-mint/5" : "border-line bg-card"
            }`}
          >
            <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-mint/10 text-mint"><IconUpload /></span>
            <p className="mt-4 font-medium">{busy ? t("uploading") : t("drop")}</p>
            <p className="mt-1 text-sm text-faint">{t("or")}</p>
            <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
              <select
                value={level}
                onChange={(e) => setLevel(Number(e.target.value))}
                className="rounded-xl border border-line bg-card2 px-3 py-2.5 text-sm text-ink outline-none focus:border-mint"
              >
                {levels.map((l, i) => (
                  <option key={i} value={i + 1}>{l}</option>
                ))}
              </select>
              <button
                disabled={busy}
                onClick={() => fileInput.current?.click()}
                className="rounded-xl bg-mint px-5 py-2.5 text-sm font-semibold text-bg transition hover:brightness-110 disabled:opacity-60"
              >
                {t("choose")}
              </button>
              <input
                ref={fileInput}
                type="file"
                accept="application/pdf,.pdf"
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) upload(f);
                  e.target.value = "";
                }}
              />
            </div>
            {notice && <p className={`mt-4 text-sm ${notice.kind === "ok" ? "text-mint" : "text-danger"}`}>{notice.text}</p>}
          </div>
        )}

        <div className="rise overflow-hidden rounded-2xl border border-line bg-card">
          <table className="w-full text-sm">
            <thead className="border-b border-line text-start text-xs uppercase tracking-wider text-faint">
              <tr>
                <th className="px-5 py-3 text-start font-medium">{t("thFile")}</th>
                <th className="px-5 py-3 text-start font-medium">{t("thAccess")}</th>
                <th className="px-5 py-3 text-start font-medium">{t("thStatus")}</th>
                <th className="px-5 py-3 text-end font-medium">{t("thPages")}</th>
                <th className="px-5 py-3 text-end font-medium">{t("thChunks")}</th>
                <th className="px-5 py-3 text-start font-medium">{t("thUploaded")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {docs.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-faint">{t("noDocs")}</td>
                </tr>
              )}
              {docs.map((d) => (
                <tr key={d.id} className="transition hover:bg-card2/50">
                  <td className="px-5 py-4">
                    <span className="flex items-center gap-3">
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-card2 text-muted"><IconDocs className="h-4 w-4" /></span>
                      <span className="min-w-0">
                        <bdi className="block truncate font-medium text-ink">{d.filename}</bdi>
                        <span className="text-xs text-faint" dir="ltr">{size(d.size_bytes)}</span>
                        {d.error && <span className="mt-1 block text-xs text-danger">{d.error}</span>}
                      </span>
                    </span>
                  </td>
                  <td className="px-5 py-4">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${LEVEL_STYLE[d.access_level] ?? ""}`}>{d.access_level}</span>
                  </td>
                  <td className="px-5 py-4">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLE[d.status] ?? ""}`}>{statusLabel(d.status)}</span>
                  </td>
                  <td className="px-5 py-4 text-end tabular-nums text-muted">{d.pages ?? "–"}</td>
                  <td className="px-5 py-4 text-end tabular-nums text-muted">{d.chunks ?? "–"}</td>
                  <td className="px-5 py-4 text-xs text-faint">
                    <span dir="ltr">{d.uploaded_by}</span>
                    <span className="block">{new Date(d.created_at).toLocaleString(lang === "ar" ? "ar-EG" : "en-GB")}</span>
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
