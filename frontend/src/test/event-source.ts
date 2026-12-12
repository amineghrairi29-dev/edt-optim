import { act, screen, waitFor } from "@testing-library/react";
import { expect, vi } from "vitest";

/**
 * A simulated EventSource: tests open it, send events, cut it (the browser retries) or fail it
 * for good (closed, as after an HTTP error).
 */
export class FakeEventSource {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSED = 2;
  static instances: FakeEventSource[] = [];

  readonly url: string;
  readyState = FakeEventSource.CONNECTING;
  onopen: ((event: Event) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  private readonly listeners = new Map<string, ((event: MessageEvent) => void)[]>();

  constructor(url: string | URL) {
    this.url = String(url);
    FakeEventSource.instances.push(this);
  }

  static get last(): FakeEventSource {
    const last = FakeEventSource.instances.at(-1);
    if (!last) throw new Error("no EventSource was opened");
    return last;
  }

  addEventListener(name: string, listener: (event: MessageEvent) => void) {
    this.listeners.set(name, [...(this.listeners.get(name) ?? []), listener]);
  }

  close() {
    this.readyState = FakeEventSource.CLOSED;
  }

  // --- test side ---

  open() {
    act(() => {
      this.readyState = FakeEventSource.OPEN;
      this.onopen?.(new Event("open"));
    });
  }

  emit(name: string, data: unknown, id = "") {
    if (this.readyState === FakeEventSource.CLOSED) throw new Error("EventSource closed");
    act(() => {
      const event = new MessageEvent(name, { data: JSON.stringify(data), lastEventId: id });
      for (const listener of this.listeners.get(name) ?? []) listener(event);
    });
  }

  /** A network cut: the browser reconnects by itself (same object, Last-Event-ID). */
  drop() {
    act(() => {
      this.readyState = FakeEventSource.CONNECTING;
      this.onerror?.(new Event("error"));
    });
  }

  /** An HTTP error: the browser gives up, the page must open a new EventSource. */
  fail() {
    act(() => {
      this.readyState = FakeEventSource.CLOSED;
      this.onerror?.(new Event("error"));
    });
  }
}

export function installEventSource() {
  FakeEventSource.instances = [];
  vi.stubGlobal("EventSource", FakeEventSource);
}

/** Waits until the page opened its EventSource (the run panel is loaded). */
export async function waitForStream(): Promise<FakeEventSource> {
  await waitFor(() => expect(FakeEventSource.instances.length).toBeGreaterThan(0));
  return FakeEventSource.last;
}

/** Elements with this text outside the history table (which repeats the statuses). */
export function outsideHistory(text: string): HTMLElement[] {
  return screen.getAllByText(text).filter((el) => !el.closest("table"));
}
