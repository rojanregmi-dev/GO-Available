import { useRef, useState, type FormEvent } from "react";
import { ensureAccount } from "../lib/account";
import { createDiscoveryListing, type DiscoveryListing } from "../lib/discovery";
import { previewIdentity } from "../lib/previewIdentity";
import type { FeedMode } from "../lib/labels";

const MODES: Array<Exclude<FeedMode, "ALL">> = ["ACTIVITY", "MEET", "EARN"];
const MODE_LABELS = { ACTIVITY: "Activity", MEET: "Meet", EARN: "Earn" };
const WHEN = ["NOW", "TODAY", "TONIGHT", "THIS_WEEK"] as const;
const WHEN_LABELS = { NOW: "Now", TODAY: "Later today", TONIGHT: "Tonight", THIS_WEEK: "This week" };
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
  const [when, setWhen] = useState<(typeof WHEN)[number]>("NOW");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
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
    const fingerprint = JSON.stringify([email, title, mode, when, place, detail, capacity, latitude, longitude]);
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
        const window = timeWindow(when);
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

        <div className="post-field-group">
          <span className="post-field-label">When</span>
          <div className="chip-row" role="group" aria-label="When">
            {WHEN.map((item) => (
              <button
                key={item}
                type="button"
                className={`chip chip-small ${when === item ? "chip-active" : ""}`}
                aria-pressed={when === item}
                onClick={() => setWhen(item)}
              >
                {WHEN_LABELS[item]}
              </button>
            ))}
          </div>
        </div>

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

function timeWindow(when: (typeof WHEN)[number]) {
  const start = new Date();
  const end = new Date(start);
  if (when === "NOW") {
    end.setHours(end.getHours() + 2);
  } else if (when === "TODAY") {
    start.setHours(start.getHours() + 2);
    end.setTime(start.getTime());
    end.setHours(end.getHours() + 2);
  } else if (when === "TONIGHT") {
    start.setHours(20, 0, 0, 0);
    if (start.getTime() <= Date.now()) start.setDate(start.getDate() + 1);
    end.setTime(start.getTime());
    end.setHours(end.getHours() + 3);
  } else {
    start.setDate(start.getDate() + 2);
    start.setHours(9, 0, 0, 0);
    end.setTime(start.getTime());
    end.setHours(end.getHours() + 2);
  }
  return { starts_at: start.toISOString(), ends_at: end.toISOString() };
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
