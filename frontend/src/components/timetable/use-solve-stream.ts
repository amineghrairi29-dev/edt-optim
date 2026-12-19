"use client";

import { useEffect, useReducer, useRef } from "react";

import { auth, solves } from "@/api/endpoints";
import {
  initialStream,
  streamReducer,
  type FinalEvent,
  type StreamState,
} from "@/lib/solve-stream";

const EVENTS = ["state", "status", "progress", "worker", "final"] as const;
/** Delays before opening a new EventSource after the browser gave up (HTTP error). */
export const RETRY_DELAYS_MS = [1000, 2000, 4000, 8000];

/**
 * Follows a generation over SSE until its `final` event.
 *
 * A network cut is retried by the browser itself, with Last-Event-ID. An HTTP error (API
 * restarting behind the proxy) closes the EventSource for good: a new one is opened after a
 * delay, resuming with `?last_event_id=`. Repeated events are dropped by the reducer.
 */
export function useSolveStream(
  e: string,
  runId: string,
  { enabled, onFinal }: { enabled: boolean; onFinal?: (final: FinalEvent) => void },
): StreamState {
  const [state, dispatch] = useReducer(streamReducer, initialStream);
  const onFinalRef = useRef(onFinal);
  useEffect(() => {
    onFinalRef.current = onFinal;
  }, [onFinal]);

  useEffect(() => {
    if (!enabled) return;
    let source: EventSource | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let lastId: string | null = null;
    let failures = 0;
    let done = false;

    const connect = () => {
      const current = new EventSource(solves.eventsUrl(e, runId, lastId));
      source = current;
      current.onopen = () => {
        failures = 0;
        dispatch({ type: "open" });
      };
      for (const name of EVENTS) {
        current.addEventListener(name, (event) => {
          const message = event as MessageEvent<string>;
          if (message.lastEventId) lastId = message.lastEventId;
          dispatch({ type: "event", name, data: message.data, id: message.lastEventId });
          if (name === "final") {
            done = true;
            current.close();
            onFinalRef.current?.(JSON.parse(message.data) as FinalEvent);
          }
        });
      }
      current.onerror = () => {
        if (done) return;
        dispatch({ type: "lost" });
        if (current.readyState !== EventSource.CLOSED) return; // the browser retries itself
        const delay = RETRY_DELAYS_MS[Math.min(failures, RETRY_DELAYS_MS.length - 1)];
        failures += 1;
        // An EventSource does not expose the status: the session may have expired (401).
        // Asking who is signed in sends the page to the login page in that case.
        auth.me().catch(() => undefined);
        timer = setTimeout(connect, delay);
      };
    };

    connect();
    return () => {
      done = true;
      clearTimeout(timer);
      source?.close();
    };
  }, [e, runId, enabled]);

  return state;
}
