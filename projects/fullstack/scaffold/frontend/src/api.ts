import { parseJson } from "@/http.js";
import type { HealthResponse } from "@/types.js";

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch("/api/health");
  return parseJson<HealthResponse>(res);
}
