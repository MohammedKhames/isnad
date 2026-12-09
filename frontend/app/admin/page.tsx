"use client";
import { useEffect, useState } from "react";
import { Header } from "@/components/Header";
import { IconLock, IconShield } from "@/components/Icons";
import { ApiError, getStats, type NameCount, type Stats } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { useRequireUser } from "@/lib/useRequireUser";

const RANGES = [7, 30, 90];

function fmtSeconds(ms: number | null) {
  // isolate "6.9 s" so an Arabic page doesn't flip it into "s 6.9"
  return ms === null ? "–" : `\u2066${(ms / 1000).toFixed(1)} s\u2069`;
}

function Kpi({ label, value, sub, tone = "ink", icon }: { label: string; value: string; sub?: string; tone?: "ink" | "amber" | "mint"; icon?: React.ReactNode }) {
  const color = tone === "amber" ? "text-amber" : tone === "mint" ? "text-mint" : "text-ink";
  return (
    <div className="rise rounded-2xl border border-line bg-card p-5">
      <p className="flex items-center gap-1.5 text-sm text-muted">{icon}{label}</p>
      <p className={`mt-2 text-3xl font-semibold tabular-nums tracking-tight ${color}`}>{value}</p>
      {sub && <p className="mt-1 text-xs text-faint">{sub}</p>}
    </div>
  );
}

function Card({ title, children, action }: { title: string; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <section className="rise rounded-2xl border border-line bg-card p-5">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h2 className="font-medium text-ink">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

/** Horizontal bars, one hue: magnitude only. Value as text beside the bar (text ink, not the bar colour). */
function Bars({ items }: { items: NameCount[] }) {
  const max = Math.max(1, ...items.map((i) => i.count));
  return (
    <ul className="space-y-3">
      {items.map((i) => (
        <li key={i.name} title={`${i.name}: ${i.count}`}>
          <div className="mb-1 flex justify-between gap-3 text-sm">
            <bdi className="truncate text-muted">{i.name}</bdi>
            <span className="tabular-nums text-ink">{i.count}</span>
          </div>
          <div className="h-2 rounded-full bg-card2">
            <div className="h-2 rounded-full bg-mint" style={{ width: `${(i.count / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Questions per day: answered (mint) stacked under blocked (amber, status colour), 2px gap, hover tooltip. */
function DayChart({ data, lang }: { data: Stats["per_day"]; lang: string }) {
  const { t } = useLang();
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...data.map((d) => d.questions));
  const fmt = (iso: string, opts: Intl.DateTimeFormatOptions) =>
    new Date(iso + "T00:00:00").toLocaleDateString(lang === "ar" ? "ar-EG" : "en-GB", opts);
  const h = hover !== null ? data[hover] : null;
  const ticks = [0, Math.floor((data.length - 1) / 2), data.length - 1];

  return (
    <div>
      <div className="mb-3 flex items-center gap-4 text-xs text-muted">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-mint" />{t("answered")}</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-amber" /><IconShield className="h-3 w-3" />{t("blockedLegend")}</span>
        <span className="ms-auto h-4 tabular-nums text-ink">
          {h && (
            <>
              {fmt(h.day, { weekday: "short", day: "numeric", month: "short" })} · {h.questions - h.blocked} {t("answered")}
              {h.blocked > 0 && <span className="text-amber"> · {h.blocked} {t("blockedLegend")}</span>}
            </>
          )}
        </span>
      </div>
      <div dir="ltr" className="relative h-44 border-b border-line" onMouseLeave={() => setHover(null)}>
        <div className="pointer-events-none absolute inset-x-0 top-0 border-t border-dashed border-line/60" />
        <span className="pointer-events-none absolute -top-2 right-0 bg-card ps-1 text-[10px] tabular-nums text-faint">{max}</span>
        <div className="flex h-full items-end gap-[2px]">
          {data.map((d, i) => {
            const answered = d.questions - d.blocked;
            return (
              <div
                key={d.day}
                onMouseEnter={() => setHover(i)}
                className={`flex h-full flex-1 flex-col justify-end gap-[2px] rounded-t ${hover === i ? "bg-card2/70" : ""}`}
              >
                {d.blocked > 0 && <div className="rounded-t bg-amber" style={{ height: `${(d.blocked / max) * 100}%` }} />}
                {answered > 0 && (
                  <div className={`bg-mint ${d.blocked > 0 ? "" : "rounded-t"}`} style={{ height: `${(answered / max) * 100}%` }} />
                )}
              </div>
            );
          })}
        </div>
      </div>
      <div dir="ltr" className="mt-1.5 flex justify-between text-[11px] text-faint">
        {ticks.map((i) => (
          <span key={i}>{fmt(data[i].day, { day: "numeric", month: "short" })}</span>
        ))}
      </div>
    </div>
  );
}

export default function AdminPage() {
  const { user, token, ready, logout } = useRequireUser();
  const { t, lang } = useLang();
  const [days, setDays] = useState(30);
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asTable, setAsTable] = useState(false);

  useEffect(() => {
    if (!token || user?.role !== "admin") return;
    getStats(token, days)
      .then((s) => {
        setStats(s);
        setError(null);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) logout();
        else setError(err instanceof ApiError ? err.message : t("apiDown"));
      });
  }, [token, days, user?.role, logout, t]);

  if (!ready || !user) return null;
  const sub = (key: Parameters<typeof t>[0], vars: Record<string, string | number>) =>
    Object.entries(vars).reduce((s, [k, v]) => s.replace(`{${k}}`, String(v)), t(key));

  return (
    <div className="min-h-screen">
      <Header />
      <main className="mx-auto max-w-6xl space-y-6 px-5 py-10">
        <div className="rise flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">{t("dashboard")}</h1>
            <p className="mt-1 text-sm text-muted">
              {t("dashSub")} <span dir="ltr" className="text-faint">({user.tenant})</span>
            </p>
          </div>
          {user.role === "admin" && (
            <div className="flex rounded-xl border border-line bg-card p-1">
              {RANGES.map((r) => (
                <button
                  key={r}
                  onClick={() => setDays(r)}
                  className={`rounded-lg px-3 py-1.5 text-sm transition ${days === r ? "bg-card2 text-ink" : "text-muted hover:text-ink"}`}
                >
                  {sub("lastDays", { n: r })}
                </button>
              ))}
            </div>
          )}
        </div>

        {user.role !== "admin" && <p className="rounded-xl border border-line bg-card p-6 text-muted">{t("adminOnly")}</p>}
        {error && <p className="rounded-xl border border-danger/30 bg-danger/10 px-4 py-2.5 text-sm text-danger">{error}</p>}

        {stats && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
              <Kpi label={t("kQuestions")} value={String(stats.questions)} sub={sub("kConversations", { n: stats.conversations })} />
              <Kpi label={t("kUsers")} value={String(stats.active_users)} />
              <Kpi
                label={t("kLatency")}
                value={fmtSeconds(stats.avg_latency_ms)}
                sub={stats.p95_latency_ms !== null ? sub("kP95", { n: fmtSeconds(stats.p95_latency_ms) }) : undefined}
              />
              <Kpi label={t("kBlocked")} value={String(stats.blocked)} sub={t("kBlockedSub")} tone={stats.blocked ? "amber" : "ink"} icon={<IconShield className="h-3.5 w-3.5" />} />
              <Kpi label={t("kPii")} value={String(stats.pii_masked)} sub={t("kPiiSub")} tone="mint" icon={<IconLock className="h-3.5 w-3.5" />} />
              <Kpi label={t("kNotIn")} value={String(stats.not_in_documents)} sub={t("kNotInSub")} />
            </div>

            <Card
              title={t("perDay")}
              action={
                <button onClick={() => setAsTable((v) => !v)} className="rounded-lg border border-line px-2.5 py-1 text-xs text-muted transition hover:text-ink">
                  {asTable ? t("chartView") : t("tableView")}
                </button>
              }
            >
              {stats.questions === 0 ? (
                <p className="py-10 text-center text-sm text-faint">{t("noData")}</p>
              ) : asTable ? (
                <div className="max-h-64 overflow-y-auto">
                  <table className="w-full text-sm">
                    <thead className="text-xs text-faint">
                      <tr><th className="py-1.5 text-start font-medium">{t("thDay")}</th><th className="text-end font-medium">{t("answered")}</th><th className="text-end font-medium">{t("blockedLegend")}</th></tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {stats.per_day.filter((d) => d.questions > 0).reverse().map((d) => (
                        <tr key={d.day}><td className="py-1.5 text-muted" dir="ltr">{d.day}</td><td className="text-end tabular-nums">{d.questions - d.blocked}</td><td className="text-end tabular-nums text-amber">{d.blocked}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <DayChart data={stats.per_day} lang={lang} />
              )}
            </Card>

            <div className="grid gap-4 lg:grid-cols-3">
              <Card title={t("topSources")}>
                {stats.top_sources.length ? <Bars items={stats.top_sources} /> : <p className="text-sm text-faint">{t("noData")}</p>}
              </Card>
              <Card title={t("models")}>
                {stats.models.length ? <Bars items={stats.models} /> : <p className="text-sm text-faint">{t("noData")}</p>}
                {stats.fallback_answers > 0 && <p className="mt-4 text-xs text-faint">{sub("fallbackNote", { n: stats.fallback_answers })}</p>}
              </Card>
              <Card title={t("docsCard")}>
                <div className="flex flex-wrap gap-2">
                  {stats.documents.map((d) => (
                    <span key={d.name} className="rounded-full border border-line bg-card2 px-3 py-1 text-sm">
                      <span className="text-muted">{t(d.name as "indexed")}</span> <span className="tabular-nums text-ink">{d.count}</span>
                    </span>
                  ))}
                </div>
                <p className="mt-4 text-sm text-muted">{sub("pagesChunks", { p: stats.pages_indexed, c: stats.chunks_indexed })}</p>
              </Card>
            </div>

            <Card title={t("recentBlocked")}>
              {stats.recent_blocked.length === 0 ? (
                <p className="text-sm text-faint">{t("noBlocked")}</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="border-b border-line text-xs text-faint">
                      <tr>
                        <th className="py-2 text-start font-medium">{t("thWhen")}</th>
                        <th className="px-4 py-2 text-start font-medium">{t("thUser")}</th>
                        <th className="px-4 py-2 text-start font-medium">{t("thQuestion")}</th>
                        <th className="py-2 text-start font-medium">{t("thDetector")}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {stats.recent_blocked.map((b, i) => (
                        <tr key={i}>
                          <td className="whitespace-nowrap py-2.5 pe-4 ps-1 text-xs text-faint">{new Date(b.when).toLocaleString(lang === "ar" ? "ar-EG" : "en-GB")}</td>
                          <td className="px-4 py-2.5 text-muted" dir="ltr">{b.username}</td>
                          <td className="max-w-md px-4 py-2.5"><bdi className="line-clamp-2 text-ink">{b.question}</bdi></td>
                          <td className="py-2.5">
                            <span className="inline-flex items-center gap-1 rounded-md bg-amber/10 px-2 py-0.5 text-xs text-amber" dir="ltr">
                              <IconShield className="h-3 w-3" />{b.flags.map((f) => f.split(":").slice(-1)[0]).join(", ") || "blocked"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </>
        )}
      </main>
    </div>
  );
}
