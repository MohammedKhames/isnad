"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Message, type ChatMessage } from "@/components/Message";
import { ApiError, askStream } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const ROLE_LABEL = { employee: "Employee", manager: "Manager", admin: "Admin" } as const;

// example questions per company (the documents each tenant has)
const EXAMPLES: Record<string, string[]> = {
  nile_co: ["ما هي مدة الإجازة السنوية للعامل؟", "ما الحد الأقصى لفترة الاختبار؟", "How many hours can an employee work per day?"],
  gulf_co: ["What is the probation period for new employees?", "Can I work remotely?", "ما هي أنواع الإجازات المتاحة؟"],
};

export default function Home() {
  const { user, token, ready, logout } = useAuth();
  const router = useRouter();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (ready && !user) router.replace("/login");   // protected page
  }, [ready, user, router]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // update the LAST message (the assistant answer being written)
  function patchLast(patch: Partial<Extract<ChatMessage, { role: "assistant" }>> | ((m: Extract<ChatMessage, { role: "assistant" }>) => Partial<Extract<ChatMessage, { role: "assistant" }>>)) {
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
    setBusy(true);
    setMessages((prev) => [...prev, { role: "user", text: q }, { role: "assistant", text: "", status: "searching" }]);

    const controller = new AbortController();
    abortRef.current = controller;
    try {
      await askStream(
        q,
        token,
        {
          onDelta: (t) => patchLast((m) => ({ text: m.text + t, status: "streaming" })),
          // the final answer replaces the streamed text (they are the same for normal answers;
          // blocked / "not available" answers arrive only here)
          onDone: (result) => patchLast({ text: result.answer, result, status: "done" }),
          onError: (detail) => patchLast({ status: "error", error: detail }),
        },
        controller.signal,
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        logout();                                    // token expired
        return;
      }
      if ((err as Error).name === "AbortError") patchLast({ status: "done" });
      else patchLast({ status: "error", error: "Cannot reach the Isnad API. Is it running on port 8000?" });
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  if (!ready || !user) return null;

  return (
    <div className="flex h-screen flex-col">
      <header className="flex items-center justify-between border-b border-stone-200 bg-white px-6 py-3">
        <span className="text-lg font-semibold">
          Isnad <span className="font-normal text-stone-400">|</span> <span lang="ar">إسناد</span>
        </span>
        <div className="flex items-center gap-3 text-sm">
          <span className="rounded-full bg-brand-50 px-3 py-1 text-brand-700">
            {user.username} · {ROLE_LABEL[user.role]} · {user.tenant}
          </span>
          <button onClick={logout} className="text-stone-500 hover:text-stone-900">
            Sign out
          </button>
        </div>
      </header>

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl space-y-5 px-4 py-8">
          {messages.length === 0 && (
            <div className="py-16 text-center">
              <h2 className="text-2xl font-semibold">Ask about your company&apos;s documents</h2>
              <p className="mt-2 text-stone-500">Arabic or English. Every answer shows its sources.</p>
              <div className="mt-8 flex flex-wrap justify-center gap-2">
                {(EXAMPLES[user.tenant] ?? []).map((ex) => (
                  <button
                    key={ex}
                    dir="auto"
                    onClick={() => send(ex)}
                    className="rounded-full border border-stone-200 bg-white px-4 py-2 text-sm text-stone-700 hover:border-brand-500 hover:text-brand-700"
                  >
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <Message key={i} msg={m} />
          ))}
          <div ref={bottomRef} />
        </div>
      </main>

      <footer className="border-t border-stone-200 bg-white px-4 py-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
          className="mx-auto flex max-w-3xl items-end gap-2"
        >
          <textarea
            dir="auto"
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {   // Enter sends, Shift+Enter = new line
                e.preventDefault();
                send(input);
              }
            }}
            placeholder="اكتب سؤالك… / Type your question…"
            className="max-h-40 flex-1 resize-none rounded-xl border border-stone-300 px-4 py-3 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
          />
          {busy ? (
            <button type="button" onClick={() => abortRef.current?.abort()} className="rounded-xl border border-stone-300 px-4 py-3 text-sm hover:bg-stone-50">
              Stop
            </button>
          ) : (
            <button disabled={!input.trim()} className="rounded-xl bg-brand-600 px-5 py-3 font-medium text-white hover:bg-brand-700 disabled:opacity-40">
              Ask
            </button>
          )}
        </form>
      </footer>
    </div>
  );
}
