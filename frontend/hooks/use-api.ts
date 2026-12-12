"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";

/** Load data from the API with loading/error state and a reload function. */
export function useApi<T>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(!!path);
  const seq = useRef(0);
  // Callers pass extra values that should trigger a reload; fold them into one stable key so the
  // dependency list stays a literal array.
  const depsKey = JSON.stringify(deps);

  const load = useCallback(async () => {
    if (!path) return;
    const id = ++seq.current;
    setLoading(true);
    try {
      const d = await api.get<T>(path);
      if (id === seq.current) {
        setData(d);
        setError(null);
      }
    } catch (e) {
      if (id === seq.current) setError(errorMessage(e));
    } finally {
      if (id === seq.current) setLoading(false);
    }
    // depsKey is intentionally a dependency: it re-creates load (and so reloads) when deps change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, depsKey]);

  useEffect(() => {
    // Start loading from a microtask so state is never set synchronously inside the effect body.
    queueMicrotask(load);
  }, [load]);

  return { data, error, loading, reload: load, setData };
}

/** Poll while a condition holds (e.g. QC processing). */
export function usePolling(active: boolean, fn: () => void, ms = 2500) {
  useEffect(() => {
    if (!active) return;
    const t = setInterval(fn, ms);
    return () => clearInterval(t);
  }, [active, fn, ms]);
}
