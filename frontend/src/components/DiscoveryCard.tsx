import { feedTabLabel } from "../lib/labels";
import type { DiscoveryListing } from "../lib/discovery";

export function DiscoveryCard({ item, saved, onSave, join }: {
  item: DiscoveryListing;
  saved: boolean;
  onSave: () => void;
  join?: React.ReactNode;
}) {
  const photo = item.photo
    ? `https://images.unsplash.com/photo-${item.photo}?auto=format&fit=crop&w=500&q=80`
    : "";

  return (
    <article className="discovery-card">
      <div className="discovery-photo" data-photo={item.theme || item.id}>
        {photo && <img src={photo} alt="" onError={(event) => { event.currentTarget.hidden = true; }} />}
      </div>
      <div className="discovery-card-copy">
        <span className="discovery-badge" data-mode={item.mode}>
          {item.mode === "ACTIVITY" && item.period === "NOW" ? "Available now" : feedTabLabel(item.mode)}
        </span>
        <h2>{item.title}</h2>
        <p><span aria-hidden="true">⌖</span> {item.place}</p>
        <p><span aria-hidden="true">◷</span> {item.time_label}</p>
        <p className="discovery-detail">{item.mode === "ACTIVITY" && !item.spots_left ? "Full · " + item.capacity + "/" + item.capacity : item.detail}</p>
        {join}
      </div>
      <button className="discovery-save" type="button" aria-label={`Save ${item.title}`} aria-pressed={saved} onClick={onSave}>
        <svg viewBox="0 0 24 24" aria-hidden="true" fill={saved ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round">
          <path d="M6 4h12v16l-6-4-6 4z" />
        </svg>
      </button>
    </article>
  );
}
