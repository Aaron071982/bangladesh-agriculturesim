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
  const [hasStalled, setHasStalled] = useState(false);
  const [checks, setChecks] = useState(0);
  const openings = useRef(0);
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
          setRun(res.data.data);
          if (!isActive(res.data.data)) return;
        }
        if (Date.now() - started >= GIVE_UP_AFTER_MS) {
          setHasStalled(true);
          return;
        }
      }
    })();
    return () => controller.abort();
  }, [activeId, checks]);

  const show = useCallback((next: SimulationRun) => {
    openings.current += 1;
    setHasStalled(false);
    setRun(next);
  }, []);

  /** Loads a run and shows it, unless another was chosen meanwhile. Returns an error message. */
  const open = useCallback(async (id: number): Promise<string | null> => {
    const opening = ++openings.current;
    const res = await browserGet(`/scenarios/runs/${id}`, runEnvelope);
    if (opening !== openings.current) return null;
    if (!res.ok) return res.message;
    setHasStalled(false);
    setRun(res.data.data);
    return null;
  }, []);

  const checkAgain = useCallback(() => {
    setHasStalled(false);
    setChecks((n) => n + 1);
  }, []);

  return { run, show, open, hasStalled, checkAgain };
}
