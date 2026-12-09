"use client";
import { useLang } from "@/lib/i18n";
import { IconGlobe } from "./Icons";

export function LangToggle() {
  const { lang, setLang } = useLang();
  return (
    <button
      onClick={() => setLang(lang === "en" ? "ar" : "en")}
      className="flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1.5 text-sm text-muted transition hover:border-mint/50 hover:text-ink"
      title={lang === "en" ? "العربية" : "English"}
    >
      <IconGlobe />
      <span>{lang === "en" ? "العربية" : "English"}</span>
    </button>
  );
}
