import { apiFetch } from "./telemetry";
import type { FeedMode } from "./labels";

export type DiscoveryPeriod = "NOW" | "TODAY" | "TONIGHT" | "THIS_WEEK";

export type DiscoveryListing = {
  id: string;
  user_id: string;
  title: string;
  mode: Exclude<FeedMode, "ALL">;
  place: string;
  time_label: string;
  detail: string;
  period: DiscoveryPeriod;
  theme: string;
  photo: string;
  image_url?: string | null;
  latitude: number;
  longitude: number;
  distance_meters: number | null;
  starts_at: string;
  ends_at: string;
  capacity: number;
  spots_left: number;
};

export function discoveryApiBase() {
  const configured = import.meta.env.VITE_DISCOVERY_API_URL?.trim();
  return (configured || "/discovery-api").replace(/\/$/, "");
}

export function listingPhotoSrc(
  item: Pick<DiscoveryListing, "photo" | "image_url">,
  width = 640,
) {
  if (item.image_url) {
    if (item.image_url.startsWith("http")) return item.image_url;
    return `${discoveryApiBase()}${item.image_url}`;
  }
  if (!item.photo) return "";
  return `https://images.unsplash.com/photo-${item.photo}?auto=format&fit=crop&w=${width}&q=80`;
}

export async function fetchDiscoveryFeed(input: {
  mode: FeedMode;
  period: string;
  query: string;
  signal: AbortSignal;
  token?: string | null;
}) {
  const params = new URLSearchParams({
    period: input.period,
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  });
  if (input.mode !== "ALL") params.set("mode", input.mode);
  if (input.query.trim()) params.set("q", input.query.trim());
  const response = await apiFetch(`${discoveryApiBase()}/api/v1/discovery/feed?${params}`, {
    signal: input.signal,
    headers: input.token ? { Authorization: `Bearer ${input.token}` } : undefined,
  });
  if (!response.ok) {
    throw new Error(`Discovery feed returned ${response.status}`);
  }
  return (await response.json()) as DiscoveryListing[];
}

export async function fetchProfileListings(userId: string, signal?: AbortSignal) {
  const params = new URLSearchParams({
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  });
  const response = await apiFetch(
    `${discoveryApiBase()}/api/v1/discovery/profiles/${userId}/listings?${params}`,
    { signal },
  );
  if (!response.ok) throw new Error(`Profile posts returned ${response.status}`);
  return (await response.json()) as DiscoveryListing[];
}

export async function createDiscoveryListing(
  auth: { token: string } | { devUserId: string },
  body: {
    user_id: string;
    title: string;
    mode: Exclude<FeedMode, "ALL">;
    place: string;
    note: string;
    theme: string;
    latitude: number;
    longitude: number;
    starts_at: string;
    ends_at: string;
    capacity?: number;
  },
  clientPostId?: string,
  image?: File | null,
) {
  const headers: Record<string, string> = {};
  if ("token" in auth) headers.Authorization = `Bearer ${auth.token}`;
  else headers["X-Supabase-User-Id"] = auth.devUserId;
  if (clientPostId) headers["Idempotency-Key"] = clientPostId;
  const payload = { capacity: 8, ...body, filled_count: 0 };
  let requestBody: BodyInit;
  if (image) {
    const form = new FormData();
    for (const [key, value] of Object.entries(payload)) form.append(key, String(value));
    form.append("image", image);
    requestBody = form;
  } else {
    headers["Content-Type"] = "application/json";
    requestBody = JSON.stringify(payload);
  }
  const response = await apiFetch(`${discoveryApiBase()}/api/v1/discovery/listings`, {
    method: "POST",
    headers,
    body: requestBody,
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(payload?.detail || "Could not create this post.");
  }
  return (await response.json()) as DiscoveryListing;
}

export async function closeDiscoveryListing(token: string, listingId: string) {
  const response = await apiFetch(`${discoveryApiBase()}/api/v1/discovery/listings/${listingId}/close`, {
    method: "POST", headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error("This post could not be closed. Try again.");
  return (await response.json()) as DiscoveryListing;
}

