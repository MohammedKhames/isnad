"use client";
// Interface language (Arabic / English). Arabic flips the whole layout to right-to-left.
import { createContext, useCallback, useContext, useEffect, useState } from "react";

export type Lang = "en" | "ar";

const en = {
  tagline: "Answers from your company documents, with sources.",
  f1t: "Grounded", f1d: "Every fact cites its file and page.",
  f2t: "Bilingual", f2d: "Ask in Arabic or English, about documents in either.",
  f3t: "Confidential", f3d: "You only see what your role allows.",
  welcome: "Welcome back", signInSub: "Sign in with your company account.",
  username: "Username", password: "Password", signIn: "Sign in", signingIn: "Signing in…",
  wrongCreds: "Incorrect username or password.", apiDown: "Cannot reach the Isnad API. Is it running on port 8000?",
  demoUsers: "Demo users (password isnad123)",
  chat: "Chat", documents: "Documents", signOut: "Sign out",
  employee: "Employee", manager: "Manager", admin: "Admin",
  emptyTitle: "What would you like to know?", emptySub: "Ask in Arabic or English. Every answer shows its sources.",
  placeholder: "Ask about leave, probation, working hours…", ask: "Ask", stop: "Stop",
  searching: "Searching your documents…", sources: "Sources", page: "p.", pages: "pp.",
  blocked: "Blocked: looks like a prompt-injection attempt", masked: "Masked before the LLM:",
  suspicious: "A suspicious passage was ignored", copy: "Copy", copied: "Copied",
  footnote: "Isnad answers only from your company’s documents and may still make mistakes. Check the sources.",
  docsTitle: "Documents", docsAdmin: "Upload a PDF and choose who may see it.", docsUser: "The documents you can ask about.",
  drop: "Drop a PDF here", or: "or", choose: "Choose file", uploading: "Uploading…",
  lvl1: "Level 1 · All employees", lvl2: "Level 2 · Managers and admins", lvl3: "Level 3 · Admins only",
  thFile: "File", thAccess: "Access", thStatus: "Status", thPages: "Pages", thChunks: "Chunks", thUploaded: "Uploaded",
  noDocs: "No documents yet.", dup: "was already uploaded.", uploaded: "uploaded. Processing…", uploadFailed: "Upload failed: is the API running?",
  queued: "queued", processing: "processing", indexed: "indexed", failed: "failed", superseded: "superseded",
  newChat: "New chat", history: "History", noChats: "Your conversations will appear here.",
  today: "Today", yesterday: "Yesterday", week: "Previous 7 days", older: "Older",
  dashboard: "Dashboard", dashSub: "How Isnad is used in your company.", lastDays: "Last {n} days",
  kQuestions: "Questions", kConversations: "{n} conversations", kUsers: "Active users", kLatency: "Avg. answer time",
  kP95: "95% under {n}", kBlocked: "Blocked attacks", kPii: "Personal data masked", kNotIn: "Not in the documents",
  kNotInSub: "honest “not found” answers", kPiiSub: "questions", kBlockedSub: "prompt-injection attempts",
  perDay: "Questions per day", answered: "Answered", blockedLegend: "Blocked", models: "Models that answered",
  fallbackNote: "{n} answers came from a backup model", topSources: "Most cited documents", docsCard: "Knowledge base",
  pagesChunks: "{p} pages · {c} chunks indexed", recentBlocked: "Recent blocked attempts", noBlocked: "No attacks in this period.",
  thWhen: "When", thUser: "User", thQuestion: "Question", thDetector: "Detector", noData: "No questions yet in this period.",
  adminOnly: "Only admins can see the dashboard.", tableView: "Table", chartView: "Chart", thDay: "Day",
  zoomIn: "Zoom in", zoomOut: "Zoom out", fitPage: "Whole page", toPassage: "Go to passage",
  viewer: "Source", pageOf: "Page {n} of {total}", prevPage: "Previous page", nextPage: "Next page", close: "Close",
  openPdf: "Open full PDF", loadingPage: "Loading page…", pageError: "Could not load this page.", citedPage: "Cited page",
  noOriginal: "The original page is not available for this older answer. Ask again to open it.",
  rename: "Rename", delete: "Delete", confirmDelete: "Delete this conversation?", notFound: "This conversation no longer exists.",
} as const;

type Dict = Record<keyof typeof en, string>;

const ar: Dict = {
  tagline: "إجابات من مستندات شركتك، ومعها المصدر.",
  f1t: "موثّقة", f1d: "كل معلومة معاها الملف والصفحة.",
  f2t: "بلغتين", f2d: "اسأل بالعربي أو بالإنجليزي، عن مستندات بأي لغة.",
  f3t: "سرّية", f3d: "بتشوف بس اللي دورك يسمح بيه.",
  welcome: "أهلاً بيك", signInSub: "سجّل الدخول بحساب الشركة.",
  username: "اسم المستخدم", password: "كلمة السر", signIn: "تسجيل الدخول", signingIn: "جارٍ الدخول…",
  wrongCreds: "اسم المستخدم أو كلمة السر غلط.", apiDown: "مش قادر أوصل لسيرفر إسناد. هل شغّال على 8000؟",
  demoUsers: "حسابات تجريبية (كلمة السر isnad123)",
  chat: "المحادثة", documents: "المستندات", signOut: "خروج",
  employee: "موظف", manager: "مدير", admin: "أدمن",
  emptyTitle: "عايز تعرف إيه؟", emptySub: "اسأل بالعربي أو بالإنجليزي، وكل إجابة معاها مصادرها.",
  placeholder: "اسأل عن الإجازات، فترة الاختبار، ساعات العمل…", ask: "اسأل", stop: "إيقاف",
  searching: "بدوّر في المستندات…", sources: "المصادر", page: "ص", pages: "ص",
  blocked: "اتمنع: شكله محاولة اختراق", masked: "اتخفى قبل ما يوصل للموديل:",
  suspicious: "فقرة مشبوهة اتشالت", copy: "نسخ", copied: "اتنسخ",
  footnote: "إسناد بيجاوب من مستندات شركتك بس، وممكن يغلط. راجع المصادر.",
  docsTitle: "المستندات", docsAdmin: "ارفع ملف PDF واختار مين يقدر يشوفه.", docsUser: "المستندات اللي تقدر تسأل عنها.",
  drop: "اسحب ملف PDF هنا", or: "أو", choose: "اختار ملف", uploading: "جارٍ الرفع…",
  lvl1: "مستوى 1 · كل الموظفين", lvl2: "مستوى 2 · المديرين والأدمن", lvl3: "مستوى 3 · الأدمن بس",
  thFile: "الملف", thAccess: "السرية", thStatus: "الحالة", thPages: "الصفحات", thChunks: "الأجزاء", thUploaded: "رفعه",
  noDocs: "مفيش مستندات لسه.", dup: "اترفع قبل كده.", uploaded: "اترفع، وجارٍ المعالجة…", uploadFailed: "الرفع فشل: هل السيرفر شغّال؟",
  queued: "في الانتظار", processing: "بيتعالج", indexed: "جاهز", failed: "فشل", superseded: "نسخة قديمة",
  newChat: "محادثة جديدة", history: "المحادثات", noChats: "محادثاتك هتظهر هنا.",
  today: "النهارده", yesterday: "امبارح", week: "آخر 7 أيام", older: "أقدم",
  dashboard: "لوحة التحكم", dashSub: "إسناد بيتستخدم إزاي في شركتك.", lastDays: "آخر {n} يوم",
  kQuestions: "الأسئلة", kConversations: "{n} محادثة", kUsers: "مستخدمين نشطين", kLatency: "متوسط وقت الإجابة",
  kP95: "95% أقل من {n}", kBlocked: "هجمات اتمنعت", kPii: "بيانات شخصية اتخفت", kNotIn: "مش موجود في المستندات",
  kNotInSub: "إجابات أمينة بـ «مش موجود»", kPiiSub: "سؤال", kBlockedSub: "محاولات حقن أوامر",
  perDay: "الأسئلة في اليوم", answered: "اتجاوب", blockedLegend: "اتمنع", models: "الموديلات اللي جاوبت",
  fallbackNote: "{n} إجابة جت من موديل احتياطي", topSources: "أكتر المستندات اللي اتذكرت", docsCard: "قاعدة المعرفة",
  pagesChunks: "{p} صفحة · {c} جزء متفهرس", recentBlocked: "آخر محاولات اتمنعت", noBlocked: "مفيش هجمات في الفترة دي.",
  thWhen: "إمتى", thUser: "المستخدم", thQuestion: "السؤال", thDetector: "الكاشف", noData: "مفيش أسئلة لسه في الفترة دي.",
  adminOnly: "لوحة التحكم للأدمن بس.", tableView: "جدول", chartView: "رسم", thDay: "اليوم",
  zoomIn: "تكبير", zoomOut: "تصغير", fitPage: "الصفحة كلها", toPassage: "روح للفقرة",
  viewer: "المصدر", pageOf: "صفحة {n} من {total}", prevPage: "الصفحة اللي قبل", nextPage: "الصفحة اللي بعد", close: "قفل",
  openPdf: "افتح الملف كله", loadingPage: "بيحمّل الصفحة…", pageError: "مقدرتش أحمّل الصفحة دي.", citedPage: "الصفحة المذكورة",
  noOriginal: "الصفحة الأصلية مش متاحة للإجابة القديمة دي. اسأل تاني عشان تفتحها.",
  rename: "إعادة تسمية", delete: "حذف", confirmDelete: "تحذف المحادثة دي؟", notFound: "المحادثة دي مبقتش موجودة.",
};

const DICTS: Record<Lang, Dict> = { en, ar };
const KEY = "isnad_lang";

type LangState = { lang: Lang; setLang: (l: Lang) => void; t: (k: keyof Dict) => string };
const LangContext = createContext<LangState | null>(null);

export function LangProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");

  useEffect(() => {
    let saved: string | null = null;
    try { saved = localStorage.getItem(KEY); } catch {}
    if (saved === "ar" || saved === "en") Promise.resolve().then(() => setLangState(saved as Lang));
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    try { localStorage.setItem(KEY, l); } catch {}
  }, []);

  const t = useCallback((k: keyof Dict) => DICTS[lang][k], [lang]);
  return <LangContext.Provider value={{ lang, setLang, t }}>{children}</LangContext.Provider>;
}

export function useLang(): LangState {
  const ctx = useContext(LangContext);
  if (!ctx) throw new Error("useLang must be used inside <LangProvider>");
  return ctx;
}
