import { useEffect, useState } from "react";
import { feedTabLabel } from "../lib/labels";
import { listingPhotoSrc, type DiscoveryListing } from "../lib/discovery";

export function DiscoveryCard({
  item,
  saved,
  onSave,
  join,
}: {
  item: DiscoveryListing;
  saved: boolean;
  onSave: () => void;
  join?: React.ReactNode;
}) {
  const photo = listingPhotoSrc(item);
  const isNow = item.mode === "ACTIVITY" && item.period === "NOW";
  const isFull = item.mode === "ACTIVITY" && !item.spots_left;

  return (
    <article className="discovery-card">
      <div className="discovery-photo" data-photo={item.theme || item.id}>
        {photo && (
          <img
            src={photo}
            alt=""
            loading="lazy"
            onError={(event) => {
              event.currentTarget.hidden = true;
            }}
          />
        )}
        <span className="discovery-badge" data-mode={item.mode}>
          {isNow && <span className="discovery-live-dot" aria-hidden="true" />}
          {isNow ? "Available now" : feedTabLabel(item.mode)}
        </span>
        <button
          className="discovery-save"
          type="button"
          aria-label={`Save ${item.title}`}
          aria-pressed={saved}
          onClick={onSave}
        >
          <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            fill={saved ? "currentColor" : "none"}
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinejoin="round"
          >
            <path d="M6.5 4h11a1 1 0 0 1 1 1v15l-6.5-3.8L5.5 20V5a1 1 0 0 1 1-1Z" />
          </svg>
        </button>
      </div>
      <div className="discovery-card-copy">
        <h2>{item.title}</h2>
        <div className="discovery-meta-list">
          <p className="discovery-meta">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M20 10c0 5-8 11.5-8 11.5S4 15 4 10a8 8 0 1 1 16 0Z" />
              <circle cx="12" cy="10" r="2.7" />
            </svg>
            <span>{item.place}</span>
          </p>
          <p className="discovery-meta">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="12" cy="12" r="8.5" />
              <path d="M12 7.5V12l3 2" />
            </svg>
            <span>
              <Countdown startsAt={item.starts_at} fallback={item.time_label} />
            </span>
          </p>
        </div>
        <div className="discovery-card-footer">
          <p className={`discovery-detail ${isFull ? "is-full" : ""}`}>
            {isFull ? `Full · ${item.capacity}/${item.capacity}` : item.detail}
          </p>
          {join}
        </div>
      </div>
    </article>
  );
}

function Countdown({ startsAt, fallback }: { startsAt: string; fallback: string }) {
  const target = new Date(startsAt).getTime();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!Number.isFinite(target) || target <= Date.now()) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [target]);
  const remaining = target - now;
  if (!Number.isFinite(target) || remaining <= 0) return fallback;
  return `Starts in ${formatRemaining(remaining)}`;
}

function formatRemaining(milliseconds: number) {
  const totalSeconds = Math.floor(milliseconds / 1000);
  const days = Math.floor(totalSeconds / 86_400);
  const hours = Math.floor((totalSeconds % 86_400) / 3_600);
  const minutes = Math.floor((totalSeconds % 3_600) / 60);
  const seconds = totalSeconds % 60;
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m ${String(seconds).padStart(2, "0")}s`;
}
