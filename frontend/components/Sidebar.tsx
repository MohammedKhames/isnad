"use client";
// Conversation history: newest first, grouped by day. Rename with double-click / pencil, delete with the bin.
import { useEffect, useState } from "react";
import { deleteConversation, listConversations, renameConversation, type ConversationOut } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { IconChat, IconPencil, IconPlus, IconTrash } from "./Icons";

type Props = {
  token: string;
  activeId: number | null;
  refreshKey: number;              // bump to reload the list (e.g. after a new conversation is created)
  onSelect: (id: number) => void;
  onNew: () => void;
  onDeleted: (id: number) => void;
};

type Group = "today" | "yesterday" | "week" | "older";

function groupOf(iso: string): Group {
  const d = new Date(iso);
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  const days = (start.getTime() - new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) / 86_400_000;
  if (days <= 0) return "today";
  if (days <= 1) return "yesterday";
  if (days <= 7) return "week";
  return "older";
}

export function Sidebar({ token, activeId, refreshKey, onSelect, onNew, onDeleted }: Props) {
  const { t } = useLang();
  const [items, setItems] = useState<ConversationOut[]>([]);
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState("");

  useEffect(() => {
    let alive = true;
    listConversations(token)
      .then((list) => alive && setItems(list))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [token, refreshKey]);

  async function remove(id: number) {
    if (!window.confirm(t("confirmDelete"))) return;
    await deleteConversation(token, id).catch(() => {});
    setItems((prev) => prev.filter((c) => c.id !== id));
    onDeleted(id);
  }

  async function saveTitle(id: number) {
    const title = draft.trim();
    setEditing(null);
    if (!title) return;
    setItems((prev) => prev.map((c) => (c.id === id ? { ...c, title } : c)));
    await renameConversation(token, id, title).catch(() => {});
  }

  const groups: Group[] = ["today", "yesterday", "week", "older"];

  return (
    <aside className="hidden w-72 shrink-0 flex-col border-e border-line bg-panel md:flex">
      <div className="p-3">
        <button
          onClick={onNew}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-line bg-card py-2.5 text-sm font-medium text-ink transition hover:border-mint/50"
        >
          <IconPlus /> {t("newChat")}
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-2 pb-4">
        {items.length === 0 && <p className="px-3 py-6 text-center text-sm text-faint">{t("noChats")}</p>}
        {groups.map((g) => {
          const list = items.filter((c) => groupOf(c.updated_at) === g);
          if (list.length === 0) return null;
          return (
            <div key={g} className="mt-3">
              <p className="px-3 pb-1 text-xs font-medium text-faint">{t(g)}</p>
              {list.map((c) => (
                <div
                  key={c.id}
                  className={`group flex items-center gap-2 rounded-lg px-3 py-2 text-sm transition ${
                    c.id === activeId ? "bg-card2 text-ink" : "text-muted hover:bg-card hover:text-ink"
                  }`}
                >
                  <IconChat className="h-4 w-4 shrink-0 opacity-60" />
                  {editing === c.id ? (
                    <input
                      autoFocus
                      dir="auto"
                      value={draft}
                      onChange={(e) => setDraft(e.target.value)}
                      onBlur={() => saveTitle(c.id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") saveTitle(c.id);
                        if (e.key === "Escape") setEditing(null);
                      }}
                      className="min-w-0 flex-1 rounded bg-bg px-1.5 py-0.5 text-ink outline-none ring-1 ring-mint/50"
                    />
                  ) : (
                    <button
                      onClick={() => onSelect(c.id)}
                      onDoubleClick={() => {
                        setEditing(c.id);
                        setDraft(c.title);
                      }}
                      dir="auto"
                      className="min-w-0 flex-1 truncate text-start"
                      title={c.title}
                    >
                      {c.title}
                    </button>
                  )}
                  {editing !== c.id && (
                    <span className="flex shrink-0 gap-0.5 opacity-0 transition group-hover:opacity-100">
                      <button
                        onClick={() => {
                          setEditing(c.id);
                          setDraft(c.title);
                        }}
                        title={t("rename")}
                        className="rounded p-1 text-faint hover:text-ink"
                      >
                        <IconPencil className="h-3.5 w-3.5" />
                      </button>
                      <button onClick={() => remove(c.id)} title={t("delete")} className="rounded p-1 text-faint hover:text-danger">
                        <IconTrash className="h-3.5 w-3.5" />
                      </button>
                    </span>
                  )}
                </div>
              ))}
            </div>
          );
        })}
      </nav>
    </aside>
  );
}
