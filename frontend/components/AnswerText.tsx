"use client";
// Renders the answer text and turns every [n] into a clickable citation chip.
import { Fragment } from "react";

type Props = {
  text: string;
  maxCitation: number;                   // [n] above this is not a real source -> plain text
  onCite?: (n: number) => void;
};

function withBold(text: string, key: string) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={`${key}-${i}`} className="font-semibold text-ink">{part.slice(2, -2)}</strong>
    ) : (
      <Fragment key={`${key}-${i}`}>{part}</Fragment>
    ),
  );
}

export function AnswerText({ text, maxCitation, onCite }: Props) {
  const parts = text.split(/(\[\d+\])/g);
  return (
    <div dir="auto" className="whitespace-pre-wrap leading-8 text-ink/90">
      {parts.map((part, i) => {
        const m = part.match(/^\[(\d+)\]$/);
        const n = m ? Number(m[1]) : 0;
        if (m && n >= 1 && n <= maxCitation) {
          return (
            <button
              key={i}
              onClick={() => onCite?.(n)}
              className="mx-0.5 inline-flex h-5 min-w-5 -translate-y-0.5 items-center justify-center rounded-md bg-mint/15 px-1 align-middle text-xs font-semibold text-mint transition hover:bg-mint hover:text-bg"
            >
              {n}
            </button>
          );
        }
        return <Fragment key={i}>{withBold(part, String(i))}</Fragment>;
      })}
    </div>
  );
}
