import { useRef, useState, type FormEvent } from "react";
import { ensureAccount } from "../lib/account";
import { createDiscoveryListing, type DiscoveryListing } from "../lib/discovery";
import { previewIdentity } from "../lib/previewIdentity";
import type { FeedMode } from "../lib/labels";

const MODES: Array<Exclude<FeedMode, "ALL">> = ["ACTIVITY", "MEET", "EARN"];
const MODE_LABELS = { ACTIVITY: "Activity", MEET: "Meet", EARN: "Earn" };
const THEMES = { ACTIVITY: "basketball", MEET: "coffee", EARN: "haircut" };
const FALLBACK = { latitude: 29.888, longitude: -97.941 };

export function PostPage({
  token,
  email,
  displayName,
  onPosted,
}: {
  token: string | null;
  email: string;
  displayName: string;
  onPosted: (listing: DiscoveryListing) => void;
}) {
  const [mode, setMode] = useState<(typeof MODES)[number]>("ACTIVITY");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const devPreview = import.meta.env.DEV && !token && new URLSearchParams(location.search).get("preview") === "discover";
  const pending = useRef<{
    fingerprint: string;
    key: string;
    body: Parameters<typeof createDiscoveryListing>[1];
  } | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const title = String(form.get("title") ?? "").trim();
    const place = String(form.get("place") ?? "").trim();
    const detail = String(form.get("detail") ?? "").trim();
    const capacity = mode === "ACTIVITY" ? Number(form.get("capacity")) : 8;
    const latitude = String(form.get("latitude") ?? "").trim();
    const longitude = String(form.get("longitude") ?? "").trim();
    const startsAt = String(form.get("starts_at") ?? "");
    const fingerprint = JSON.stringify([
      email,
      title,
      mode,
      startsAt,
      place,
      detail,
      capacity,
      latitude,
      longitude,
      image?.name ?? "",
      image?.size ?? 0,
      image?.lastModified ?? 0,
    ]);
    setError("");
    setBusy(true);
    try {
      if (Boolean(latitude) !== Boolean(longitude)) throw new Error("Enter both latitude and longitude.");
      const preview = devPreview ? previewIdentity() : null;
      const userId = token ? (await ensureAccount(token, email, displayName)).user_id : preview!.userId;
      if (!pending.current || pending.current.fingerprint !== fingerprint) {
        const location =
          latitude && longitude
            ? { latitude: Number(latitude), longitude: Number(longitude) }
            : await readLocation(devPreview);
        const window = timeWindow(startsAt);
        pending.current = {
          fingerprint,
          key: crypto.randomUUID(),
          body: {
            user_id: userId,
            title,
            mode,
            place,
            note: detail,
            theme: THEMES[mode],
            latitude: location.latitude,
            longitude: location.longitude,
            starts_at: window.starts_at,
            ends_at: window.ends_at,
            capacity,
          },
        };
      }
      const listing = await createDiscoveryListing(
        token ? { token } : { devUserId: preview!.devUserId },
        pending.current.body,
        pending.current.key,
        image,
      );
      pending.current = null;
      setNote("Your post is live.");
      onPosted(listing);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create this post.");
    } finally {
      setBusy(false);
    }
  }

  if (!token && !devPreview) {
    return (
      <div className="post-shell">
        <section className="post-panel preview-card">
          <h1>Create a post</h1>
          <p>Sign in to share what you’re up to with people nearby.</p>
          <a className="post-submit" href="/">
            Sign in
          </a>
        </section>
      </div>
    );
  }

  return (
    <div className="post-shell">
      <form className="post-panel" onSubmit={(event) => void submit(event)}>
        <div className="post-header">
          <h1>Create a post</h1>
          <p>Shows up as a bubble on your profile and in the nearby feed.</p>
        </div>

        <div className="post-field-group">
          <span className="post-field-label">Type</span>
          <div className="post-segmented" role="group" aria-label="Post type">
            {MODES.map((item) => (
              <button
                key={item}
                type="button"
                aria-pressed={mode === item}
                onClick={() => setMode(item)}
              >
                {MODE_LABELS[item]}
              </button>
            ))}
          </div>
        </div>

        <label>
          Title
          <input name="title" required maxLength={80} placeholder="Pickup basketball" />
        </label>

        <label className="post-image-field">
          Photo
          <input
            name="image"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={(event) => {
              const next = event.target.files?.[0] ?? null;
              setImage(next);
              setPreviewUrl((current) => {
                if (current) URL.revokeObjectURL(current);
                return next ? URL.createObjectURL(next) : "";
              });
            }}
          />
          {previewUrl && <img className="post-image-preview" src={previewUrl} alt="" />}
        </label>

        <div className={mode === "ACTIVITY" ? "post-two-col" : undefined}>
          <label>
            Place
            <input name="place" required maxLength={120} placeholder="Rec Center" />
          </label>
          {mode === "ACTIVITY" && (
            <label>
              Guest spots
              <input name="capacity" type="number" min={1} max={100} defaultValue={7} required />
            </label>
          )}
        </div>

        <label>
          Detail
          <input name="detail" maxLength={500} placeholder="Anything guests should know" />
        </label>

        <label>
          When
          <input name="starts_at" type="datetime-local" required defaultValue={localDateTimeValue()} />
        </label>

        <details className="post-details">
          <summary>Set location manually</summary>
          <div className="post-details-body">
            <p>Leave both fields empty to use your current location.</p>
            <div className="post-two-col">
              <label>
                Latitude
                <input name="latitude" type="number" step="any" min={-90} max={90} placeholder="29.888" />
              </label>
              <label>
                Longitude
                <input name="longitude" type="number" step="any" min={-180} max={180} placeholder="-97.941" />
              </label>
            </div>
          </div>
        </details>

        {error && (
          <p className="post-error" role="alert">
            {error}
          </p>
        )}
        {note && (
          <p className="post-success" role="status">
            {note}
          </p>
        )}

        <button className="post-submit" type="submit" disabled={busy}>
          {busy ? "Posting…" : "Post"}
        </button>
      </form>
    </div>
  );
}

function timeWindow(value: string) {
  const start = new Date(value);
  if (Number.isNaN(start.getTime())) throw new Error("Choose when this happens.");
  const end = new Date(start.getTime() + 2 * 60 * 60 * 1000);
  return { starts_at: start.toISOString(), ends_at: end.toISOString() };
}

function localDateTimeValue(date = new Date()) {
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function readLocation(allowDemo: boolean) {
  return new Promise<{ latitude: number; longitude: number }>((resolve, reject) => {
    function unavailable() {
      if (allowDemo) resolve(FALLBACK);
      else reject(new Error("Allow location access or enter latitude and longitude for your post."));
    }
    if (!navigator.geolocation) {
      unavailable();
      return;
    }
    const timer = window.setTimeout(unavailable, 4000);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        window.clearTimeout(timer);
        resolve({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        });
      },
      () => {
        window.clearTimeout(timer);
        unavailable();
      },
      { enableHighAccuracy: false, maximumAge: 60_000, timeout: 3500 },
    );
  });
}
