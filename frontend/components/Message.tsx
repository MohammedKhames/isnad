"use client";
import { useState } from "react";
import type { AskResponse, Citation } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { AnswerText } from "./AnswerText";
import { IconCheck, IconCopy, IconLock, IconShield } from "./Icons";
import { Logo } from "./Logo";

export type ChatMessage =
  | { role: "user"; text: string }
  | {
      role: "assistant";
      text: string;
      status: "searching" | "streaming" | "done" | "error";
      result?: AskResponse;
      error?: string;
    };

// PDF text sometimes carries broken glyphs (replacement chars, private-use codes, Arabic presentation forms).
// Clean them for display only; the stored chunk text is unchanged.
function cleanSnippet(text: string) {
  return text.normalize("NFKC").replace(/[\uFFFD\uE000-\uF8FF\u200B-\u200F]/g, "").replace(/[ \t]{2,}/g, " ");
}

export function Message({ msg, onCite }: { msg: ChatMessage; onCite?: (c: Citation) => void }) {
  const { t } = useLang();
  const [active, setActive] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);

  if (msg.role === "user") {
    return (
      <div className="rise flex justify-end">
        <div dir="auto" className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-ee-md bg-card2 px-4 py-2.5 text-ink">
          {msg.text}
        </div>
      </div>
    );
  }

  const r = msg.result;
  const citations = r?.citations ?? [];
  const pages = (c: Citation) => (c.page_start === c.page_end ? `${t("page")} ${c.page_start}` : `${t("pages")} ${c.page_start}–${c.page_end}`);

  function cite(n: number) {
    setActive(n);
    const c = citations.find((x) => x.number === n);
    if (c) onCite?.(c);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(msg.text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {}
  }

  return (
    <div className="rise flex gap-3">
      <div className="mt-1 shrink-0"><Logo size={28} /></div>
      <div className="min-w-0 flex-1">
        {msg.status === "searching" && (
          <div className="flex items-center gap-2 py-1.5 text-sm text-muted">
            <span className="flex gap-1">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-mint [animation-delay:-0.3s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-mint [animation-delay:-0.15s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-mint" />
            </span>
            {t("searching")}
          </div>
        )}

        {r?.blocked && (
          <p className="mb-2 inline-flex items-center gap-1.5 rounded-lg border border-amber/30 bg-amber/10 px-2.5 py-1 text-xs font-medium text-amber">
            <IconShield /> {t("blocked")}
          </p>
        )}

        {msg.text && (
          <AnswerText text={msg.text} maxCitation={citations.length ? Math.max(...citations.map((c) => c.number)) : 0} onCite={cite} />
        )}
        {msg.status === "streaming" && <span className="ms-1 inline-block h-4 w-2 animate-pulse rounded-sm bg-mint align-middle" />}

        {msg.status === "error" && (
          <p className="mt-2 rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">{msg.error}</p>
        )}

        {citations.length > 0 && (
          <div className="mt-4">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-faint">{t("sources")}</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {citations.map((c) => (
                <button
                  key={c.number}
                  onClick={() => cite(c.number)}
                  className={`rounded-xl border p-3 text-start transition ${
                    active === c.number ? "border-mint bg-mint/5" : "border-line bg-card hover:border-mint/40"
                  }`}
                >
                  <span className="flex items-center gap-2 text-sm">
                    <span className="flex h-5 min-w-5 items-center justify-center rounded-md bg-mint/15 px-1 text-xs font-semibold text-mint">{c.number}</span>
                    <bdi className="truncate font-medium text-ink">{c.source_file}</bdi>
                    <span className="shrink-0 text-faint">· {pages(c)}</span>
                  </span>
                  {c.headings.length > 0 && <bdi className="mt-1 block truncate text-xs text-muted">{c.headings.join(" › ")}</bdi>}
                  {active === c.number && (
                    <span dir="auto" className="mt-2 block whitespace-pre-wrap text-sm leading-6 text-muted">{cleanSnippet(c.snippet)}…</span>
                  )}
                </button>
              ))}
            </div>
          </div>
        )}

        {r && (
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-faint">
            {msg.text && (
              <button onClick={copy} className="flex items-center gap-1 rounded-md px-1.5 py-0.5 transition hover:bg-card hover:text-ink">
                {copied ? <IconCheck /> : <IconCopy />} {copied ? t("copied") : t("copy")}
              </button>
            )}
            <span dir="ltr">{(r.latency_ms / 1000).toFixed(1)} s</span>
            {r.model !== "none" && <span dir="ltr">{r.model}</span>}
            {r.pii_redacted.length > 0 && (
              <span className="flex items-center gap-1 rounded-md bg-mint/10 px-1.5 py-0.5 text-mint">
                <IconLock className="h-3.5 w-3.5" /> {t("masked")} {r.pii_redacted.join(", ")}
              </span>
            )}
            {r.security_flags.some((f) => f.startsWith("chunk:")) && (
              <span className="rounded-md bg-amber/10 px-1.5 py-0.5 text-amber">{t("suspicious")}</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
