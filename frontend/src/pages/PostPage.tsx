import { useState, type FormEvent } from "react";
import { ensureAccount } from "../lib/account";
import { createDiscoveryListing } from "../lib/discovery";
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
  onPosted: () => void;
}) {
  const [mode, setMode] = useState<(typeof MODES)[number]>("ACTIVITY");
  const [when, setWhen] = useState<(typeof WHEN)[number]>("NOW");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const title = String(form.get("title") ?? "").trim();
    const place = String(form.get("place") ?? "").trim();
    const detail = String(form.get("detail") ?? "").trim();
    setError("");
    setBusy(true);
    try {
      const preview = previewIdentity();
      const userId = token
        ? (await ensureAccount(token, email, displayName)).user_id
        : preview.userId;
      const location = await readLocation();
      const window = timeWindow(when);
      await createDiscoveryListing(token ? { token } : { devUserId: preview.devUserId }, {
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
        capacity: mode === "ACTIVITY" ? Number(form.get("capacity")) : 8,
      });
      setNote(location.usedDevice ? "Posted near you." : "Posted near the demo area because location was unavailable.");
      onPosted();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create this post.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="post-panel" onSubmit={(event) => void submit(event)}>
      <h1>Post</h1>
      <p>This shows up as a bubble on your profile and in other people’s nearby feed.</p>
      <div className="chip-row" role="group" aria-label="Post type">
        {MODES.map((item) => (
          <button key={item} type="button" className={`chip ${mode === item ? "chip-active" : ""}`} aria-pressed={mode === item} onClick={() => setMode(item)}>
            {MODE_LABELS[item]}
          </button>
        ))}
      </div>
      <label>Title<input name="title" required maxLength={80} placeholder="Pickup basketball" /></label>
      <label>Place<input name="place" required maxLength={120} placeholder="Rec Center" /></label>
      <label>Detail<input name="detail" maxLength={500} placeholder="Anything guests should know" /></label>
      {mode === "ACTIVITY" && <label>Guest spots<input name="capacity" type="number" min={1} max={100} defaultValue={7} required /></label>}
      <div className="chip-row" role="group" aria-label="When">
        {WHEN.map((item) => (
          <button key={item} type="button" className={`chip chip-small ${when === item ? "chip-active" : ""}`} aria-pressed={when === item} onClick={() => setWhen(item)}>
            {WHEN_LABELS[item]}
          </button>
        ))}
      </div>
      {error && <p className="post-error" role="alert">{error}</p>}
      {note && <p role="status">{note}</p>}
      <button className="post-submit" type="submit" disabled={busy}>{busy ? "Posting…" : "Post"}</button>
    </form>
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

function readLocation() {
  return new Promise<{ latitude: number; longitude: number; usedDevice: boolean }>((resolve) => {
    if (!navigator.geolocation) {
      resolve({ ...FALLBACK, usedDevice: false });
      return;
    }
    const timer = window.setTimeout(() => resolve({ ...FALLBACK, usedDevice: false }), 4000);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        window.clearTimeout(timer);
        resolve({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          usedDevice: true,
        });
      },
      () => {
        window.clearTimeout(timer);
        resolve({ ...FALLBACK, usedDevice: false });
      },
      { enableHighAccuracy: false, maximumAge: 60_000, timeout: 3500 },
    );
  });
}
