import { useEffect, useState } from "react";
import { DiscoveryCard } from "../components/DiscoveryCard";
import { fetchProfileListings, type DiscoveryListing } from "../lib/discovery";

export function ProfilePage({
  userId,
  name,
  username,
  revision,
  signedIn: _signedIn,
  onCreate,
  token,
  onParty,
}: {
  userId: string | null;
  name: string;
  username?: string;
  revision: number;
  signedIn: boolean;
  onCreate: () => void;
  token?: string | null;
  onParty?: (id: string) => void;
}) {
  const [items, setItems] = useState<DiscoveryListing[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    if (!userId) {
      setItems([]);
      setState("ready");
      return;
    }
    const controller = new AbortController();
    setState("loading");
    fetchProfileListings(userId, controller.signal)
      .then((next) => {
        setItems(next);
        setSelectedId(next[0]?.id ?? "");
        setState("ready");
      })
      .catch((error: Error) => {
        if (error.name === "AbortError") return;
        setState("error");
      });
    return () => controller.abort();
  }, [userId, revision]);

  const selected = items.find((item) => item.id === selectedId) ?? items[0];
  const label = name.trim() || "You";

  return (
    <section className="profile-panel">
      <div className="profile-header-card">
        <div className="profile-identity">
          <h1>{label}</h1>
          {username && <p className="profile-handle">@{username}</p>}
        </div>

        <div className="profile-orbit" aria-label="Posts around your profile">
          <div className={`profile-avatar ${items.length ? "profile-avatar-live" : ""}`} aria-hidden="true">
            {initials(label)}
          </div>
          {items.map((item, index) => {
            const radius = items.length === 1 ? 26 : 38;
            const angle = (-90 + (360 / items.length) * index) * (Math.PI / 180);
            return (
              <button
                key={item.id}
                type="button"
                className="profile-bubble"
                data-mode={item.mode}
                data-photo={item.theme}
                style={{ left: `${50 + radius * Math.cos(angle)}%`, top: `${50 + radius * Math.sin(angle)}%` }}
                aria-pressed={selected?.id === item.id}
                aria-label={item.title}
                onClick={() => setSelectedId(item.id)}
              >
                {item.photo && (
                  <img
                    src={`https://images.unsplash.com/photo-${item.photo}?auto=format&fit=crop&w=200&q=70`}
                    alt=""
                    onError={(event) => {
                      event.currentTarget.hidden = true;
                    }}
                  />
                )}
                <span>{item.title}</span>
              </button>
            );
          })}
        </div>

        {items.length > 0 && (
          <span className="status-pill status-pill-brand">
            {items.length} active {items.length === 1 ? "post" : "posts"}
          </span>
        )}

        <button className="btn btn-primary" type="button" onClick={onCreate}>
          Create a post
        </button>
      </div>

      {!userId && (
        <p className="discovery-empty">Sign in to see your posts circle your profile.</p>
      )}
      {userId && state === "ready" && items.length === 0 && (
        <p className="discovery-empty">No posts yet. A new post appears here as a bubble.</p>
      )}
      {state === "error" && (
        <p className="discovery-empty" role="alert">
          Your posts could not be loaded.
        </p>
      )}
      {selected && (
        <div className="profile-selected">
          <span className="profile-selected-label">Selected post</span>
          <DiscoveryCard
            item={selected}
            saved={false}
            onSave={() => undefined}
            join={
              token && selected.mode === "ACTIVITY" ? (
                <button
                  className="btn btn-primary"
                  type="button"
                  onClick={() => onParty?.(selected.id)}
                >
                  Manage requests & chat
                </button>
              ) : null
            }
          />
        </div>
      )}
    </section>
  );
}

function initials(name: string) {
  const letters = name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
  return letters || "GO";
}
