"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { IconLock, IconQuote, IconGlobe } from "@/components/Icons";
import { LangToggle } from "@/components/LangToggle";
import { Logo, Wordmark } from "@/components/Logo";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useLang } from "@/lib/i18n";

const DEMO_USERS = ["nile_employee", "nile_manager", "nile_admin", "gulf_employee", "gulf_admin"];

export default function LoginPage() {
  const { login, user, ready } = useAuth();
  const { t } = useLang();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (ready && user) router.replace("/");
  }, [ready, user, router]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(username, password);
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? t("wrongCreds") : t("apiDown"));
    } finally {
      setBusy(false);
    }
  }

  const features = [
    { icon: <IconQuote />, title: t("f1t"), desc: t("f1d") },
    { icon: <IconGlobe className="h-5 w-5" />, title: t("f2t"), desc: t("f2d") },
    { icon: <IconLock className="h-5 w-5" />, title: t("f3t"), desc: t("f3d") },
  ];

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      {/* brand panel */}
      <section className="grid-bg relative hidden flex-col justify-between overflow-hidden border-e border-line bg-panel p-12 lg:flex">
        <div className="pointer-events-none absolute -bottom-40 -start-40 h-[28rem] w-[28rem] rounded-full bg-mint/10 blur-3xl" />
        <Wordmark />
        <div className="relative max-w-md">
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">{t("tagline")}</h1>
          <ul className="mt-10 space-y-6">
            {features.map((f) => (
              <li key={f.title} className="flex gap-4">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-mint/10 text-mint">{f.icon}</span>
                <span>
                  <span className="block font-medium text-ink">{f.title}</span>
                  <span className="block text-sm text-muted">{f.desc}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-faint">Generative AI Diploma 2026 · Route</p>
      </section>

      {/* form */}
      <section className="flex flex-col p-6 sm:p-10">
        <div className="flex justify-end">
          <LangToggle />
        </div>
        <div className="flex flex-1 items-center justify-center">
          <div className="rise w-full max-w-sm">
            <div className="mb-8 lg:hidden"><Logo size={40} /></div>
            <h2 className="text-2xl font-semibold">{t("welcome")}</h2>
            <p className="mt-1 text-sm text-muted">{t("signInSub")}</p>

            <form onSubmit={onSubmit} className="mt-8 space-y-4">
              <label className="block">
                <span className="text-sm text-muted">{t("username")}</span>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  autoComplete="username"
                  dir="ltr"
                  required
                  className="mt-1.5 w-full rounded-xl border border-line bg-card px-4 py-3 text-ink outline-none transition placeholder:text-faint focus:border-mint focus:ring-2 focus:ring-mint/20"
                />
              </label>
              <label className="block">
                <span className="text-sm text-muted">{t("password")}</span>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  dir="ltr"
                  required
                  className="mt-1.5 w-full rounded-xl border border-line bg-card px-4 py-3 text-ink outline-none transition focus:border-mint focus:ring-2 focus:ring-mint/20"
                />
              </label>

              {error && <p className="rounded-xl border border-danger/30 bg-danger/10 px-4 py-2.5 text-sm text-danger">{error}</p>}

              <button
                disabled={busy}
                className="w-full rounded-xl bg-mint py-3 font-semibold text-bg transition hover:brightness-110 disabled:opacity-60"
              >
                {busy ? t("signingIn") : t("signIn")}
              </button>
            </form>

            {process.env.NODE_ENV === "development" && (
              <div className="mt-8">
                <p className="text-xs text-faint">{t("demoUsers")}</p>
                <div className="mt-2 flex flex-wrap gap-2" dir="ltr">
                  {DEMO_USERS.map((u) => (
                    <button
                      key={u}
                      type="button"
                      onClick={() => {
                        setUsername(u);
                        setPassword("isnad123");
                      }}
                      className="rounded-lg border border-line px-2.5 py-1 text-xs text-muted transition hover:border-mint/50 hover:text-ink"
                    >
                      {u}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}
