// The API stores UTC timestamps; older responses omit the UTC suffix.
export function apiDate(value) {
  if (!value) return null;
  const source = String(value).replace(" ", "T");
  const normalized =
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(source) &&
    !/(Z|[+-]\d{2}:?\d{2})$/i.test(source)
      ? source + "Z"
      : source;
  const date = new Date(normalized);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatTime(value, options = {}) {
  return (
    apiDate(value)?.toLocaleString("zh-CN", {
      timeZone: "Asia/Shanghai",
      hour12: false,
      ...options,
    }) || "—"
  );
}
