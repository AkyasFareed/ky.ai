export const SUPPORTED_MADHHABS = [
  { id: "shafii", label: "Shafi'i" },
  { id: "hanafi", label: "Hanafi" },
  { id: "maliki", label: "Maliki" },
  { id: "hanbali", label: "Hanbali" },
] as const;

export type MadhhabId = (typeof SUPPORTED_MADHHABS)[number]["id"];

function normalizeUrl(url: string): string {
  return url.replace(/\/+$/, "");
}

function resolveDefaultMadhhab(value: string | undefined): MadhhabId {
  const valid = SUPPORTED_MADHHABS.map((m) => m.id) as readonly string[];
  if (value && valid.includes(value)) {
    return value as MadhhabId;
  }
  return "shafii";
}

export const appConfig = {
  appName: process.env.NEXT_PUBLIC_APP_NAME || "Islamic AI",
  apiBaseUrl: normalizeUrl(process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"),
  internalApiBaseUrl: normalizeUrl(
    process.env.INTERNAL_API_BASE_URL ||
      process.env.NEXT_PUBLIC_API_BASE_URL ||
      "http://localhost:8000",
  ),
  defaultMadhhab: resolveDefaultMadhhab(process.env.NEXT_PUBLIC_DEFAULT_MADHHAB),
} as const;
