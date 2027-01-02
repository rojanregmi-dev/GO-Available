import { apiFetch } from "./telemetry";
export async function request<T>(
  token: string,
  url: string,
  options: RequestInit = {},
  onMissing?: T,
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (options.body) headers.set("Content-Type", "application/json");
  const response = await apiFetch(url, { ...options, headers });
  if (response.status === 404 && onMissing !== undefined) return onMissing;
  if (!response.ok) {
    const data = await response.json().catch(() => null) as { detail?: unknown } | null;
    if (response.status === 401) throw new Error("Your session expired. Please sign in again.");
    if (response.status === 503) {
      const wait = response.headers.get("Retry-After");
      throw new Error(
        wait
          ? `This service is temporarily unavailable. Try again in ${wait} seconds.`
          : "This service is temporarily unavailable. Try again shortly.",
      );
    }
    throw new Error(typeof data?.detail === "string" ? data.detail : "That action could not be completed.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}
