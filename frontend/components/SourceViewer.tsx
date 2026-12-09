"use client";
// Side panel that shows the original PDF page of a citation, zoomed to the highlighted passage.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { getDocument, getDocumentFile, getPageImage, type Box, type Citation } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { IconChevron, IconExpand, IconExternal, IconTarget, IconX } from "./Icons";

type Props = { citation: Citation; token: string; onClose: () => void };
type Img = { page: number; url: string; box: Box | null };

const MIN_ZOOM = 1;
const MAX_ZOOM = 4;

export function SourceViewer({ citation, token, onClose }: Props) {
  // remounted per citation (key in the parent), so it starts on the cited page
  const { t } = useLang();
  const docId = citation.document_id ?? null;
  const [page, setPage] = useState(citation.page_start);
  const [total, setTotal] = useState<number | null>(null);
  const [img, setImg] = useState<Img | null>(null);
  const [failed, setFailed] = useState<number | null>(null);
  const [zoom, setZoom] = useState(1);              // 1 = page fits the panel width
  const scroller = useRef<HTMLDivElement>(null);
  const pendingFocus = useRef(true);                // zoom to the passage once, when it first appears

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
      .then(({ blob, box }) => {
        url = URL.createObjectURL(blob);
        setImg({ page, url, box });
      })
      .catch((err) => {
        if ((err as Error).name !== "AbortError") setFailed(page);
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [docId, page, token, citation]);

  // zoom so the passage fills ~85% of the panel width, then scroll it into the middle
  const focusPassage = useCallback((box: Box) => {
    const z = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, 0.85 / Math.max(box.x1 - box.x0, 0.05)));
    setZoom(z);
    requestAnimationFrame(() => {
      const el = scroller.current;
      if (!el) return;
      const w = el.clientWidth * z;                              // image width at this zoom
      const h = (el.querySelector("img")?.naturalHeight ?? 0) * (w / (el.querySelector("img")?.naturalWidth || 1));
      const cx = ((box.x0 + box.x1) / 2) * w;
      const cy = ((box.y0 + box.y1) / 2) * h;
      el.scrollTo({ left: cx - el.clientWidth / 2, top: cy - el.clientHeight / 2, behavior: "smooth" });
    });
  }, []);

  useLayoutEffect(() => {
    if (img?.box && pendingFocus.current && img.page === citation.page_start) {
      pendingFocus.current = false;
      focusPassage(img.box);
    }
  }, [img, citation.page_start, focusPassage]);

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
    setZoom(1);
    setPage(p);
  };
  const iconBtn = "rounded-lg p-1.5 text-muted transition hover:bg-card hover:text-ink disabled:opacity-30";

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
          <div className="flex items-center justify-between gap-2 border-b border-line px-3 py-2 text-sm">
            <div className="flex items-center gap-1">
              <button disabled={page <= 1} onClick={() => go(page - 1)} title={t("prevPage")} className={iconBtn}>
                <IconChevron className="h-4 w-4 rotate-180 rtl:rotate-0" />
              </button>
              <span className="px-1 text-muted">
                {t("pageOf").replace("{n}", String(page)).replace("{total}", total ? String(total) : "…")}
              </span>
              <button disabled={total !== null && page >= total} onClick={() => go(page + 1)} title={t("nextPage")} className={iconBtn}>
                <IconChevron className="h-4 w-4 rtl:rotate-180" />
              </button>
              {isCited && <span className="ms-1 rounded-full bg-mint/15 px-2 py-0.5 text-xs text-mint">{t("citedPage")}</span>}
            </div>
            <div className="flex items-center gap-1" dir="ltr">
              <button disabled={zoom <= MIN_ZOOM} onClick={() => setZoom((z) => Math.max(MIN_ZOOM, z / 1.25))} title={t("zoomOut")} className={`${iconBtn} w-8 font-semibold`}>−</button>
              <span className="w-11 text-center text-xs tabular-nums text-faint">{Math.round(zoom * 100)}%</span>
              <button disabled={zoom >= MAX_ZOOM} onClick={() => setZoom((z) => Math.min(MAX_ZOOM, z * 1.25))} title={t("zoomIn")} className={`${iconBtn} w-8 font-semibold`}>+</button>
              <button onClick={() => setZoom(1)} title={t("fitPage")} className={iconBtn}><IconExpand /></button>
              {img?.box && img.page === page && (
                <button onClick={() => img.box && focusPassage(img.box)} title={t("toPassage")} className={`${iconBtn} text-mint`}>
                  <IconTarget />
                </button>
              )}
            </div>
          </div>

          <div ref={scroller} dir="ltr" className="relative flex-1 overflow-auto bg-bg p-3">
            {failed === page && <p className="p-6 text-center text-sm text-danger">{t("pageError")}</p>}
            {img && failed !== page && (
              // eslint-disable-next-line @next/next/no-img-element -- blob: URL, next/image can't optimise it
              <img
                src={img.url}
                alt={`${citation.source_file} p.${img.page}`}
                style={{ width: `${zoom * 100}%`, maxWidth: "none" }}
                className={`rounded-md shadow-2xl shadow-black/60 transition-opacity ${loading ? "opacity-40" : ""}`}
              />
            )}
            {loading && <p className="absolute inset-x-0 top-10 text-center text-sm text-muted">{t("loadingPage")}</p>}
          </div>
        </>
      )}
    </aside>
  );
}
