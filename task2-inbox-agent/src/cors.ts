export function parseCorsOrigins(value: string): string | string[] {
  const origins = value.split(",").map((origin) => origin.trim()).filter(Boolean);
  return origins.includes("*") ? "*" : origins;
}
