"use client";

import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from "react";

type ToastKind = "success" | "error" | "info";

interface Toast {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastApi {
  push: (message: string, kind?: ToastKind) => void;
  success: (message: string) => void;
  error: (message: string) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

const ICONS: Record<ToastKind, string> = {
  success: "✓",
  error: "!",
  info: "i",
};

const TONES: Record<ToastKind, { bg: string; fg: string }> = {
  success: { bg: "var(--success-soft)", fg: "var(--success)" },
  error: { bg: "var(--danger-soft)", fg: "var(--danger)" },
  info: { bg: "var(--brand-soft)", fg: "var(--brand)" },
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);

  const remove = useCallback((id: number) => {
    setToasts((list) => list.filter((t) => t.id !== id));
  }, []);

  const push = useCallback(
    (message: string, kind: ToastKind = "info") => {
      const id = nextId.current++;
      setToasts((list) => [...list, { id, kind, message }]);
      window.setTimeout(() => remove(id), kind === "error" ? 7000 : 4000);
    },
    [remove],
  );

  const api: ToastApi = {
    push,
    success: (m) => push(m, "success"),
    error: (m) => push(m, "error"),
  };

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-[100] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2"
      >
        {toasts.map((t) => (
          <button
            key={t.id}
            onClick={() => remove(t.id)}
            className="animate-in flex items-start gap-2.5 rounded-xl border px-3.5 py-3 text-left text-sm font-medium shadow-lg"
            style={{
              background: "var(--surface)",
              borderColor: "var(--line-strong)",
              color: "var(--foreground)",
            }}
          >
            <span
              className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full text-[0.7rem] font-bold"
              style={{
                background: TONES[t.kind].bg,
                color: TONES[t.kind].fg,
              }}
            >
              {ICONS[t.kind]}
            </span>
            <span className="leading-snug">{t.message}</span>
          </button>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}
