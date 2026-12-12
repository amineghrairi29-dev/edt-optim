/**
 * Waiting for an export job (PDF or Excel, printed by the export worker). Jobs take a
 * fraction of a second to a few seconds: polling is enough, no event stream.
 */
import type { ExportJob } from "@/api/client";

export type ExportOutcome =
  { kind: "done"; job: ExportJob } | { kind: "failed"; job: ExportJob } | { kind: "timeout" };

export const POLL_MS = 400;
/** Past this, the export worker is most likely not running. */
export const TIMEOUT_MS = 90_000;

export async function waitForExport(
  first: ExportJob,
  get: (id: string) => Promise<ExportJob>,
  {
    pollMs = POLL_MS,
    timeoutMs = TIMEOUT_MS,
    sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms)),
    now = () => Date.now(),
  } = {},
): Promise<ExportOutcome> {
  const deadline = now() + timeoutMs;
  let job = first;
  for (;;) {
    if (job.status === "done") return { kind: "done", job };
    if (job.status === "failed") return { kind: "failed", job };
    if (now() >= deadline) return { kind: "timeout" };
    await sleep(pollMs);
    job = await get(job.id);
  }
}

/** Starts the browser download of a same-origin file. */
export function download(url: string, fileName: string): void {
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
}
