/**
 * Timestamp helpers: backend stores UTC TIMESTAMPTZ; UI displays India Standard Time (IST).
 */

const istFormatter = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  dateStyle: "medium",
  timeStyle: "short",
  hour12: true,
});

export function formatIST(isoString) {
  if (!isoString) return "—";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return `${istFormatter.format(date)} IST`;
}

/**
 * Convert an HTML datetime-local value (treated as IST) into an ISO-8601 string with +05:30.
 */
export function localInputToISTIso(value) {
  if (!value) return "";
  return `${value}:00+05:30`;
}
