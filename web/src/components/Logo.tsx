export function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2">
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#0f766e" />
        <path d="M8 21.5 16 9l8 12.5" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinejoin="round" />
        <path d="m12.5 20 2.6 2.6 4.6-5" fill="none" stroke="#5eead4" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span className={`text-[15px] font-semibold tracking-tight ${light ? "text-white" : "text-slate-900"}`}>
        PropertyCheck <span className="text-brand-700">AI</span>
      </span>
    </span>
  );
}
