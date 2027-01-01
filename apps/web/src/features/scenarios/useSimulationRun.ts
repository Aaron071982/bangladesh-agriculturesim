"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { browserGet } from "@/lib/api/browser";
import { envelope, simulationRunSchema, type SimulationRun } from "@/lib/api/schemas";

const FIRST_WAIT_MS = 500;
const LONGEST_WAIT_MS = 5_000;
const GIVE_UP_AFTER_MS = 10 * 60_000;

const runEnvelope = envelope(simulationRunSchema);
export const isActive = (run: SimulationRun) => run.status === "queued" || run.status === "running";

const sleep = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => {
      clearTimeout(timer);
      resolve();
    });
  });

/** The run on the page. While it is queued or running it is asked for again, ever less often. */
export function useSimulationRun(initial: SimulationRun | null) {
  const [run, setRun] = useState(initial);
  /** The newest status seen of every run, which a list loaded earlier does not know. */
  const [statuses, setStatuses] = useState<Record<number, SimulationRun["status"]>>({});
  const [hasStalled, setHasStalled] = useState(false);
  const [checks, setChecks] = useState(0);
  const openings = useRef(0);
  const take = useCallback((next: SimulationRun) => {
    setRun(next);
    setStatuses((seen) => ({ ...seen, [next.id]: next.status }));
  }, []);
  const activeId = run && isActive(run) ? run.id : null;

  useEffect(() => {
    if (activeId === null) return;
    const controller = new AbortController();
    const { signal } = controller;
    void (async () => {
      const started = Date.now();
      for (let wait = FIRST_WAIT_MS; ; wait = Math.min(wait * 1.5, LONGEST_WAIT_MS)) {
        await sleep(wait, signal);
        if (signal.aborted) return;
        // A failed request is not the end of the run, so keep asking.
        const res = await browserGet(`/scenarios/runs/${activeId}`, runEnvelope, { signal });
        if (signal.aborted) return;
        if (res.ok) {
          take(res.data.data);
          if (!isActive(res.data.data)) return;
        }
        if (Date.now() - started >= GIVE_UP_AFTER_MS) {
          setHasStalled(true);
          return;
        }
      }
    })();
    return () => controller.abort();
  }, [activeId, checks, take]);

  const show = useCallback((next: SimulationRun) => {
    openings.current += 1;
    setHasStalled(false);
    take(next);
  }, [take]);

  /** Loads a run and shows it, unless another was chosen meanwhile. Returns an error message. */
  const open = useCallback(async (id: number): Promise<string | null> => {
    const opening = ++openings.current;
    const res = await browserGet(`/scenarios/runs/${id}`, runEnvelope);
    if (opening !== openings.current) return null;
    if (!res.ok) return res.message;
    setHasStalled(false);
    take(res.data.data);
    return null;
  }, [take]);

  const checkAgain = useCallback(() => {
    setHasStalled(false);
    setChecks((n) => n + 1);
  }, []);

  return { run, statuses, show, open, hasStalled, checkAgain };
}
