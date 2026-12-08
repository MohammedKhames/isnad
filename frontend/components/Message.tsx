"use client";
import { useState } from "react";
import type { AskResponse } from "@/lib/api";
import { AnswerText } from "./AnswerText";

export type ChatMessage =
  | { role: "user"; text: string }
  | {
      role: "assistant";
      text: string;                       // grows while streaming
      status: "searching" | "streaming" | "done" | "error";
      result?: AskResponse;               // filled when the "done" event arrives
      error?: string;
    };

function pages(c: { page_start: number; page_end: number }) {
  return c.page_start === c.page_end ? `p. ${c.page_start}` : `pp. ${c.page_start}–${c.page_end}`;
}

export function Message({ msg }: { msg: ChatMessage }) {
  const [active, setActive] = useState<number | null>(null);

  if (msg.role === "user") {
    return (
      <div className="flex justify-end">
        <div dir="auto" className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-brand-600 px-4 py-2.5 text-white">
          {msg.text}
        </div>
      </div>
    );
  }

  const r = msg.result;
  const citations = r?.citations ?? [];

  function cite(n: number) {
    setActive(n);
    document.getElementById(`cite-${n}-${r?.latency_ms}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[85%] rounded-2xl rounded-bl-md border border-stone-200 bg-white px-5 py-4 shadow-sm">
        {msg.status === "searching" && (
          <p className="animate-pulse text-sm text-stone-500">Searching your documents…</p>
        )}

        {r?.blocked && (
          <p className="mb-2 inline-block rounded-md bg-amber-50 px-2 py-1 text-xs font-medium text-amber-800">
            🛡️ Blocked: looks like a prompt-injection attempt
          </p>
        )}

        {msg.text && (
          <AnswerText text={msg.text} maxCitation={citations.length ? Math.max(...citations.map((c) => c.number)) : 0} onCite={cite} />
        )}
        {msg.status === "streaming" && <span className="ml-1 inline-block h-4 w-2 animate-pulse bg-stone-400 align-middle" />}

        {msg.status === "error" && (
          <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{msg.error}</p>
        )}

        {citations.length > 0 && (
          <div className="mt-4 space-y-2 border-t border-stone-100 pt-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-400">Sources</p>
            {citations.map((c) => (
              <details
                key={c.number}
                id={`cite-${c.number}-${r?.latency_ms}`}
                open={active === c.number}
                className={`rounded-lg border px-3 py-2 text-sm transition ${
                  active === c.number ? "border-brand-500 bg-brand-50" : "border-stone-200"
                }`}
              >
                <summary className="cursor-pointer list-none">
                  <span className="mr-2 inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-brand-100 px-1 text-xs font-semibold text-brand-700">
                    {c.number}
                  </span>
                  <bdi className="font-medium">{c.source_file}</bdi>
                  <span className="text-stone-500"> · {pages(c)}</span>
                  {c.headings.length > 0 && (
                    <span className="text-stone-500">
                      {" · "}
                      {/* <bdi> isolates Arabic headings so "(" and ")" don't jump around */}
                      <bdi>{c.headings.join(" › ")}</bdi>
                    </span>
                  )}
                </summary>
                <p dir="auto" className="mt-2 whitespace-pre-wrap text-stone-600">
                  {c.snippet}…
                </p>
              </details>
            ))}
          </div>
        )}

        {r && (
          <div className="mt-3 flex flex-wrap gap-2 text-xs text-stone-400">
            <span>{(r.latency_ms / 1000).toFixed(1)} s</span>
            {r.model !== "none" && <span>· {r.model}</span>}
            {r.pii_redacted.length > 0 && (
              <span className="rounded bg-sky-50 px-1.5 text-sky-700">🔒 masked before the LLM: {r.pii_redacted.join(", ")}</span>
            )}
            {r.security_flags.some((f) => f.startsWith("chunk:")) && (
              <span className="rounded bg-amber-50 px-1.5 text-amber-800">⚠️ a suspicious passage was ignored</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
