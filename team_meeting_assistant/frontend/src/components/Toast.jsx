import { createContext, useCallback, useContext, useState } from "react";
import { CircleCheck, CircleAlert } from "lucide-react";

const Ctx = createContext(null);
export const useToast = () => useContext(Ctx);

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((kind, message) => {
    const id = Math.random().toString(36).slice(2);
    setItems((l) => [...l, { id, kind, message }]);
    setTimeout(() => setItems((l) => l.filter((x) => x.id !== id)), kind === "error" ? 7000 : 3500);
  }, []);
  const api = {
    success: (m) => push("success", m),
    error: (e) => push("error", e && e.message ? e.message : String(e)),
  };
  return (
    <Ctx.Provider value={api}>
      {children}
      <div className="fixed bottom-4 right-4 z-[60] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`flex items-start gap-2.5 rounded-lg border bg-white p-3 text-sm shadow-lg ${t.kind === "error" ? "border-bad/40" : "border-ok/40"}`}>
            {t.kind === "error" ? <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-bad" /> : <CircleCheck className="mt-0.5 h-4 w-4 shrink-0 text-ok" />}
            <span>{t.message}</span>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
