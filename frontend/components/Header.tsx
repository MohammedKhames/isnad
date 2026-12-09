"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { useLang } from "@/lib/i18n";
import { IconChart, IconChat, IconDocs, IconLogout } from "./Icons";
import { LangToggle } from "./LangToggle";
import { Wordmark } from "./Logo";

export function Header() {
  const { user, logout } = useAuth();
  const { t } = useLang();
  const path = usePathname();
  if (!user) return null;

  const tab = (href: string, label: string, icon: React.ReactNode) => (
    <Link
      href={href}
      className={`flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm transition ${
        path === href ? "bg-card2 text-ink" : "text-muted hover:bg-card hover:text-ink"
      }`}
    >
      {icon}
      {label}
    </Link>
  );

  const initials = user.username.split("_").map((p) => p[0]?.toUpperCase()).join("").slice(0, 2);

  return (
    <header className="sticky top-0 z-20 flex items-center justify-between gap-4 border-b border-line bg-bg/80 px-5 py-3 backdrop-blur">
      <div className="flex items-center gap-6">
        <Link href="/"><Wordmark /></Link>
        <nav className="hidden gap-1 sm:flex">
          {tab("/", t("chat"), <IconChat className="h-4 w-4" />)}
          {tab("/documents", t("documents"), <IconDocs className="h-4 w-4" />)}
          {user.role === "admin" && tab("/admin", t("dashboard"), <IconChart className="h-4 w-4" />)}
        </nav>
      </div>
      <div className="flex items-center gap-3">
        <LangToggle />
        <div className="flex items-center gap-2.5 rounded-xl border border-line bg-card py-1 pe-3 ps-1">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-mint/15 text-xs font-semibold text-mint">{initials}</span>
          <span className="hidden leading-tight sm:block">
            <span className="block text-sm text-ink" dir="ltr">{user.username}</span>
            <span className="block text-xs text-faint">{t(user.role)} · <span dir="ltr">{user.tenant}</span></span>
          </span>
        </div>
        <button onClick={logout} title={t("signOut")} className="rounded-lg p-2 text-muted transition hover:bg-card hover:text-ink">
          <IconLogout />
        </button>
      </div>
    </header>
  );
}
