"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";

const ROLE_LABEL = { employee: "Employee", manager: "Manager", admin: "Admin" } as const;

export function Header() {
  const { user, logout } = useAuth();
  const path = usePathname();
  if (!user) return null;

  const tab = (href: string, label: string) => (
    <Link
      href={href}
      className={`rounded-lg px-3 py-1.5 text-sm ${path === href ? "bg-stone-100 font-medium text-stone-900" : "text-stone-500 hover:text-stone-900"}`}
    >
      {label}
    </Link>
  );

  return (
    <header className="flex items-center justify-between gap-4 border-b border-stone-200 bg-white px-6 py-3">
      <div className="flex items-center gap-6">
        <span className="shrink-0 text-lg font-semibold">
          Isnad <span className="font-normal text-stone-400">|</span> <span lang="ar">إسناد</span>
        </span>
        <nav className="flex gap-1">
          {tab("/", "Chat")}
          {tab("/documents", "Documents")}
        </nav>
      </div>
      <div className="flex shrink-0 items-center gap-3 text-sm">
        <span className="whitespace-nowrap rounded-full bg-brand-50 px-3 py-1 text-brand-700">
          {user.username} · {ROLE_LABEL[user.role]} · {user.tenant}
        </span>
        <button onClick={logout} className="whitespace-nowrap text-stone-500 hover:text-stone-900">
          Sign out
        </button>
      </div>
    </header>
  );
}
