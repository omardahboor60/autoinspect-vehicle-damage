/** Wording required by the project brief; shown after a successful save. Never replace with results. */
export const ANALYSIS_UNAVAILABLE_MESSAGE =
  "Automated damage analysis is not available yet. Your inspection and photographs have been saved successfully.";
export const SAVED_MESSAGE =
  "Your inspection and photographs have been saved successfully. You can request the analysis below.";

const RUN_STATUS_TEXT: Record<string, string> = {
  queued: "waiting to be processed",
  processing: "in progress",
  completed: "completed",
  partially_completed: "completed in part",
  failed: "failed",
};

export function runStatusText(status: string): string {
  return RUN_STATUS_TEXT[status] ?? status;
}

export function vehicleLabel(
  vehicle: {
    make: string | null;
    model: string | null;
    year: number | null;
    nickname: string | null;
  } | null,
): string {
  if (!vehicle) return "Not specified";
  const main = [vehicle.year, vehicle.make, vehicle.model].filter(Boolean).join(" ");
  if (vehicle.nickname) return main ? `${vehicle.nickname} (${main})` : vehicle.nickname;
  return main || "Unnamed vehicle";
}

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : dateFormat.format(d);
}
