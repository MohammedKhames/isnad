"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Header } from "@/components/Header";
import { IconSend, IconStop } from "@/components/Icons";
import { Logo } from "@/components/Logo";
import { Message, type ChatMessage } from "@/components/Message";
import { Sidebar } from "@/components/Sidebar";
import { SourceViewer } from "@/components/SourceViewer";
import { ApiError, askStream, getConversation, type Citation } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { useRequireUser } from "@/lib/useRequireUser";

const EXAMPLES: Record<string, string[]> = {
  nile_co: ["ما هي مدة الإجازة السنوية للعامل؟", "ما الحد الأقصى لفترة الاختبار؟", "How many hours can an employee work per day?", "What happens if an employee resigns?"],
  gulf_co: ["What is the probation period for new employees?", "Can I work remotely?", "ما هي أنواع الإجازات المتاحة؟", "ما معنى العمل المرن؟"],
};

type Assistant = Extract<ChatMessage, { role: "assistant" }>;

export default function Home() {
  // useSearchParams needs a Suspense boundary in the App Router
  return (
    <Suspense fallback={null}>
      <Chat />
    </Suspense>
  );
}

function Chat() {
  const { user, token, ready, logout } = useRequireUser();
  const { t } = useLang();
  const router = useRouter();
  const params = useSearchParams();
  const urlId = Number(params.get("c")) || null;      // ?c=12 -> open conversation 12

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const activeRef = useRef<number | null>(null);       // the same id, readable inside callbacks
  const [refreshKey, setRefreshKey] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const [viewing, setViewing] = useState<{ key: string; citation: Citation } | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const setActive = useCallback((id: number | null) => {
    activeRef.current = id;
    setActiveId(id);
  }, []);

  // open whatever conversation the URL points to (sidebar click, refresh, back button)
  useEffect(() => {
    if (!token || urlId === activeRef.current) return;
    abortRef.current?.abort();
    setActive(urlId);
    Promise.resolve().then(async () => {
      setNotice(null);
      setViewing(null);
      if (urlId === null) {
        setMessages([]);
        return;
      }
      try {
        const conv = await getConversation(token, urlId);
        setMessages(
          conv.turns.flatMap((turn): ChatMessage[] => [
            { role: "user", text: turn.question },
            { role: "assistant", text: turn.answer, status: "done", result: turn },
          ]),
        );
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) return logout();
        setMessages([]);
        setNotice(t("notFound"));
        setActive(null);
        router.replace("/");
      }
    });
  }, [urlId, token, logout, router, setActive, t]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // grow the input with its text, up to ~6 lines
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [input]);

  function patchLast(patch: Partial<Assistant> | ((m: Assistant) => Partial<Assistant>)) {
    setMessages((prev) => {
      const last = prev[prev.length - 1];
      if (!last || last.role !== "assistant") return prev;
      const p = typeof patch === "function" ? patch(last) : patch;
      return [...prev.slice(0, -1), { ...last, ...p }];
    });
  }

  async function send(question: string) {
    const q = question.trim();
    if (!q || busy || !token) return;
    setInput("");
    setNotice(null);
    setBusy(true);
    setMessages((prev) => [...prev, { role: "user", text: q }, { role: "assistant", text: "", status: "searching" }]);
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await askStream(
        q,
        activeRef.current,
        token,
        {
          onDelta: (d) => patchLast((m) => ({ text: m.text + d, status: "streaming" })),
          onDone: (result) => {
            patchLast({ text: result.answer, result, status: "done" });
            if (result.conversation_id && activeRef.current === null) {
              setActive(result.conversation_id);                  // first question: a conversation was just created
              router.replace(`/?c=${result.conversation_id}`);
            }
            setRefreshKey((k) => k + 1);                          // move it to the top of the sidebar
          },
          onError: (detail) => patchLast({ status: "error", error: detail }),
        },
        controller.signal,
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        logout();
        return;
      }
      if ((err as Error).name === "AbortError") patchLast({ status: "done" });
      else patchLast({ status: "error", error: err instanceof ApiError ? err.message : t("apiDown") });
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  if (!ready || !user || !token) return null;

  return (
    <div className="flex h-screen flex-col">
      <Header />
      <div className="flex min-h-0 flex-1">
        <Sidebar
          token={token}
          activeId={activeId}
          refreshKey={refreshKey}
          onSelect={(id) => router.push(`/?c=${id}`)}
          onNew={() => {
            if (busy) abortRef.current?.abort();
            if (activeRef.current === null) setMessages([]);    // already on "/", so the URL effect won't run
            router.push("/");
          }}
          onDeleted={(id) => {
            if (id === activeRef.current) router.push("/");
          }}
        />

        <div className="flex min-w-0 flex-1 flex-col">
          <main className="flex-1 overflow-y-auto">
            <div className="mx-auto max-w-3xl space-y-8 px-4 py-10">
              {notice && <p className="rounded-xl border border-amber/30 bg-amber/10 px-4 py-2 text-sm text-amber">{notice}</p>}
              {messages.length === 0 && (
                <div className="rise flex flex-col items-center pt-16 text-center">
                  <Logo size={56} />
                  <h1 className="mt-6 text-3xl font-semibold tracking-tight">{t("emptyTitle")}</h1>
                  <p className="mt-2 text-muted">{t("emptySub")}</p>
                  <div className="mt-10 grid w-full gap-3 sm:grid-cols-2">
                    {(EXAMPLES[user.tenant] ?? []).map((ex) => (
                      <button
                        key={ex}
                        dir="auto"
                        onClick={() => send(ex)}
                        className="rounded-xl border border-line bg-card p-4 text-start text-sm text-muted transition hover:border-mint/40 hover:text-ink"
                      >
                        {ex}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {messages.map((m, i) => (
                <Message key={i} msg={m} onCite={(c) => setViewing({ key: `${i}-${c.number}`, citation: c })} />
              ))}
              <div ref={bottomRef} />
            </div>
          </main>

          <footer className="px-4 pb-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send(input);
              }}
              className="mx-auto flex max-w-3xl items-end gap-2 rounded-2xl border border-line bg-card p-2 transition focus-within:border-mint/50"
            >
              <textarea
                ref={inputRef}
                dir="auto"
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(input);
                  }
                }}
                placeholder={t("placeholder")}
                className="max-h-44 flex-1 resize-none bg-transparent px-3 py-2.5 text-ink outline-none placeholder:text-faint"
              />
              {busy ? (
                <button type="button" onClick={() => abortRef.current?.abort()} title={t("stop")} className="flex h-10 w-10 items-center justify-center rounded-xl bg-card2 text-ink transition hover:bg-line">
                  <IconStop />
                </button>
              ) : (
                <button disabled={!input.trim()} title={t("ask")} className="flex h-10 w-10 items-center justify-center rounded-xl bg-mint text-bg transition hover:brightness-110 disabled:opacity-30">
                  <IconSend className="h-5 w-5 rtl:rotate-180" />
                </button>
              )}
            </form>
            <p className="mx-auto mt-2 max-w-3xl text-center text-xs text-faint">{t("footnote")}</p>
          </footer>
        </div>

        {viewing && (
          <SourceViewer key={viewing.key} citation={viewing.citation} token={token} onClose={() => setViewing(null)} />
        )}
      </div>
    </div>
  );
}
