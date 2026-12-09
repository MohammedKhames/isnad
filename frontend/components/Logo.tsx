// Isnad mark: a source "pin" with a check, in the brand mint.
export function Logo({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#3DD6A3" />
      <path d="M10 9h12M10 14h8" stroke="#0A0A0B" strokeWidth="2.6" strokeLinecap="round" />
      <path d="m10 21 3.5 3.5L22 16" fill="none" stroke="#0A0A0B" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <span className="flex items-center gap-2.5">
      <Logo size={30} />
      <span className="text-lg font-semibold tracking-tight text-ink">
        Isnad <span className="text-faint">·</span> <span lang="ar">إسناد</span>
      </span>
    </span>
  );
}
