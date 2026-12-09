"use client";
// Side panel that shows the original PDF page of a citation, with the cited passage highlighted.
import { useEffect, useState } from "react";
import { getDocument, getDocumentFile, getPageImage, type Citation } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { IconChevron, IconExternal, IconX } from "./Icons";

type Props = { citation: Citation; token: string; onClose: () => void };

export function SourceViewer({ citation, token, onClose }: Props) {
  // remount per citation (key in the parent), so the page starts at the cited one
  const { t } = useLang();
  const docId = citation.document_id ?? null;
  const [page, setPage] = useState(citation.page_start);
  const [total, setTotal] = useState<number | null>(null);
  const [img, setImg] = useState<{ page: number; url: string } | null>(null);
  const [failed, setFailed] = useState<number | null>(null);

  useEffect(() => {
    if (docId === null) return;
    getDocument(token, docId)
      .then((d) => setTotal(d.pages))
      .catch(() => {});
  }, [docId, token]);

  // fetch the page image; highlight only on the cited pages
  useEffect(() => {
    if (docId === null) return;
    const controller = new AbortController();
    let url: string | null = null;
    const cited = page >= citation.page_start && page <= citation.page_end;
    getPageImage(token, docId, page, cited ? citation.snippet : undefined, controller.signal)
      .then((blob) => {
        url = URL.createObjectURL(blob);
        setImg({ page, url });
      })
      .catch((err) => {
        if ((err as Error).name !== "AbortError") setFailed(page);
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [docId, page, token, citation]);

  // Esc closes, arrows change page
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function openFull() {
    if (docId === null) return;
    const tab = window.open("", "_blank");          // open now, inside the click, so pop-up blockers allow it
    try {
      const blob = await getDocumentFile(token, docId);
      const url = URL.createObjectURL(blob);
      if (tab) tab.location.href = `${url}#page=${page}`;
    } catch {
      tab?.close();
    }
  }

  const isCited = page >= citation.page_start && page <= citation.page_end;
  const loading = docId !== null && img?.page !== page && failed !== page;
  const go = (p: number) => {
    setFailed(null);
    setPage(p);
  };

  return (
    <aside className="rise fixed inset-0 z-30 flex flex-col bg-panel lg:static lg:z-auto lg:w-[min(46vw,640px)] lg:shrink-0 lg:border-s lg:border-line">
      <div className="flex items-center gap-3 border-b border-line px-4 py-3">
        <span className="flex h-6 min-w-6 items-center justify-center rounded-md bg-mint/15 px-1 text-xs font-semibold text-mint">{citation.number}</span>
        <div className="min-w-0 flex-1">
          <bdi className="block truncate text-sm font-medium text-ink">{citation.source_file}</bdi>
          {citation.headings.length > 0 && <bdi className="block truncate text-xs text-faint">{citation.headings.join(" › ")}</bdi>}
        </div>
        {docId !== null && (
          <button onClick={openFull} title={t("openPdf")} className="rounded-lg p-2 text-muted transition hover:bg-card hover:text-ink">
            <IconExternal />
          </button>
        )}
        <button onClick={onClose} title={t("close")} className="rounded-lg p-2 text-muted transition hover:bg-card hover:text-ink">
          <IconX />
        </button>
      </div>

      {docId === null ? (
        <div className="flex flex-1 flex-col gap-4 overflow-y-auto p-5">
          <p className="rounded-xl border border-amber/30 bg-amber/10 px-4 py-3 text-sm text-amber">{t("noOriginal")}</p>
          <p dir="auto" className="whitespace-pre-wrap text-sm leading-7 text-muted">{citation.snippet}…</p>
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-2 text-sm">
            <button
              disabled={page <= 1}
              onClick={() => go(page - 1)}
              title={t("prevPage")}
              className="rounded-lg p-1.5 text-muted transition hover:bg-card hover:text-ink disabled:opacity-30"
            >
              <IconChevron className="h-4 w-4 rotate-180 rtl:rotate-0" />
            </button>
            <span className="flex items-center gap-2 text-muted">
              {t("pageOf").replace("{n}", String(page)).replace("{total}", total ? String(total) : "…")}
              {isCited && <span className="rounded-full bg-mint/15 px-2 py-0.5 text-xs text-mint">{t("citedPage")}</span>}
            </span>
            <button
              disabled={total !== null && page >= total}
              onClick={() => go(page + 1)}
              title={t("nextPage")}
              className="rounded-lg p-1.5 text-muted transition hover:bg-card hover:text-ink disabled:opacity-30"
            >
              <IconChevron className="h-4 w-4 rtl:rotate-180" />
            </button>
          </div>

          <div className="relative flex-1 overflow-auto bg-bg p-4">
            {failed === page && <p className="p-6 text-center text-sm text-danger">{t("pageError")}</p>}
            {img && failed !== page && (
              // eslint-disable-next-line @next/next/no-img-element -- blob: URL, next/image can't optimise it
              <img
                src={img.url}
                alt={`${citation.source_file} p.${img.page}`}
                className={`mx-auto w-full max-w-[600px] rounded-md shadow-2xl shadow-black/60 transition-opacity ${loading ? "opacity-40" : ""}`}
              />
            )}
            {loading && (
              <p className="absolute inset-x-0 top-10 text-center text-sm text-muted">{t("loadingPage")}</p>
            )}
          </div>
        </>
      )}
    </aside>
  );
}
