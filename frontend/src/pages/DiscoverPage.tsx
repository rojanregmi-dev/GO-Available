import { useContext, useEffect, useState } from "react";
import { FeedModeTabs, TimeTabs } from "../components/Chips";
import { DiscoveryCard } from "../components/DiscoveryCard";
import { fetchDiscoveryFeed, type DiscoveryListing } from "../lib/discovery";
import { LiveInbox } from "../hooks/useLiveInbox";
import { listParties, requestToJoin, type PartyRole } from "../lib/parties";
import { feedTabLabel, type FeedMode } from "../lib/labels";

export function DiscoverPage({
  revision = 0,
  token,
  userId,
  active = true,
  onParty,
}: {
  active?: boolean;
  revision?: number;
  token?: string | null;
  userId?: string | null;
  onParty?: (id: string) => void;
}) {
  const { partyRevision } = useContext(LiveInbox);
  const [feedRevision, setFeedRevision] = useState(0);
  useEffect(() => {
    if (!active) return;
    const refresh = () => setFeedRevision((value) => value + 1);
    const timer = window.setInterval(refresh, 30000);
    window.addEventListener("focus", refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [active]);

  const [roles, setRoles] = useState<Record<string, PartyRole>>({});
  useEffect(() => {
    if (!token || !userId || !active) return;
    let current = true;
    void listParties(token)
      .then((rows) => {
        if (current) setRoles(Object.fromEntries(rows.map((party) => [party.id, party.role])));
      })
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [token, userId, active, partyRevision, revision, feedRevision]);

  const [view, setView] = useState<"list" | "map">("list");
  const [feedMode, setFeedMode] = useState<FeedMode>("ALL");
  const [timeFilter, setTimeFilter] = useState("THIS_WEEK");
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<DiscoveryListing[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [savedIds, setSavedIds] = useState<string[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoadState("loading");
      fetchDiscoveryFeed({ mode: feedMode, period: timeFilter, query: search, signal: controller.signal, token })
        .then((nextItems) => {
          setItems(nextItems);
          setSelectedId((current) =>
            nextItems.some((item) => item.id === current) ? current : (nextItems[0]?.id ?? ""),
          );
          setLoadState("ready");
        })
        .catch((error: Error) => {
          if (error.name === "AbortError") return;
          setItems([]);
          setLoadState("error");
        });
    }, 200);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [feedMode, timeFilter, search, revision, partyRevision, active, token, feedRevision]);

  const selected = items.find((item) => item.id === selectedId) ?? items[0];

  function renderCard(item: DiscoveryListing) {
    return (
      <DiscoveryCard
        key={item.id}
        item={item}
        saved={savedIds.includes(item.id)}
        onSave={() =>
          setSavedIds((ids) => (ids.includes(item.id) ? ids.filter((id) => id !== item.id) : [...ids, item.id]))
        }
        join={
          item.mode === "ACTIVITY" && token && userId && userId !== item.user_id ? (
            <JoinParty
              token={token}
              listingId={item.id}
              full={item.spots_left === 0}
              role={roles[item.id]}
              onChange={(role) => setRoles((old) => ({ ...old, [item.id]: role }))}
              onParty={() => onParty?.(item.id)}
            />
          ) : null
        }
      />
    );
  }

  const status =
    loadState === "loading"
      ? "Loading…"
      : loadState === "error"
        ? "Unavailable"
        : `${items.length} ${items.length === 1 ? "plan" : "plans"} nearby`;

  return (
    <>
      <div className="discovery-intro">
        <h1>
          Got <em>time?</em>
        </h1>
        <p>Find people and plans happening around you.</p>
      </div>

      <section className="discovery-controls-card" aria-label="Filters">
        <div className="discovery-controls-top">
          <label className="discovery-search">
            <svg viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" fill="none" aria-hidden="true">
              <circle cx="10.5" cy="10.5" r="6.5" />
              <path d="m15.8 15.8 4.4 4.4" />
            </svg>
            <input
              type="search"
              aria-label="Search activities and places"
              placeholder="Search activities, coffee, trails, places…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          <div className="feed-view-switch" role="group" aria-label="Browse view">
            <button type="button" aria-pressed={view === "list"} onClick={() => setView("list")}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <path d="M4 6h.01M4 12h.01M4 18h.01M9 6h11M9 12h11M9 18h11" />
              </svg>
              Feed View
            </button>
            <button type="button" aria-pressed={view === "map"} onClick={() => setView("map")}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round" aria-hidden="true">
                <path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15m6-12v15" />
              </svg>
              Map View
            </button>
          </div>
        </div>
        <div className="discovery-controls-row">
          <FeedModeTabs value={feedMode} onChange={setFeedMode} />
          <TimeTabs dashboard value={timeFilter} onChange={setTimeFilter} />
        </div>
      </section>

      {view === "list" ? (
        <>
          <div className="discovery-results">
            <h2>Near you</h2>
            <span className="discovery-count">{status}</span>
          </div>
          {loadState === "loading" && items.length === 0 ? (
            <div className="discovery-feed" aria-hidden="true">
              {[0, 1, 2].map((index) => (
                <div className="discovery-skeleton" key={index}>
                  <div className="skeleton-media" />
                  <div className="skeleton-body">
                    <div className="skeleton-line w-70" />
                    <div className="skeleton-line w-50" />
                    <div className="skeleton-line w-40" />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="discovery-feed">{items.map(renderCard)}</div>
          )}
        </>
      ) : (
        <div className="discovery-map-area">
          <div className="discovery-map" aria-label="Nearby activities">
            <div className="discovery-map-water" aria-hidden="true" />
            <div className="discovery-map-park" aria-hidden="true" />
            <span className="discovery-map-label map-park">Riverside Park</span>
            <span className="discovery-map-label map-campus">Campus</span>
            <span className="discovery-map-demo">{status}</span>
            <span className="discovery-map-you" aria-hidden="true" />
            {items.map((item) => {
              const [left, top] = pinPosition(item, items);
              return (
                <button
                  key={item.id}
                  type="button"
                  className="discovery-pin"
                  data-mode={item.mode}
                  style={{ left: `${left}%`, top: `${top}%` }}
                  aria-label={`${item.title}, ${feedTabLabel(item.mode)}`}
                  aria-pressed={selected?.id === item.id}
                  onClick={() => setSelectedId(item.id)}
                >
                  <span aria-hidden="true">{item.mode === "EARN" ? "$" : item.mode === "MEET" ? "●" : "↗"}</span>
                </button>
              );
            })}
          </div>
          {selected && <div className="discovery-map-card">{renderCard(selected)}</div>}
        </div>
      )}

      {loadState === "error" && (
        <p className="discovery-empty" role="status">
          Discovery could not load. Start the Discovery service and refresh.
        </p>
      )}
      {loadState === "ready" && items.length === 0 && (
        <p className="discovery-empty" role="status">
          No activities match these filters. Try widening the time range or clearing your search.
        </p>
      )}
    </>
  );
}

function pinPosition(item: DiscoveryListing, items: DiscoveryListing[]) {
  const latitudes = items.map((entry) => entry.latitude);
  const longitudes = items.map((entry) => entry.longitude);
  const latSpan = Math.max(...latitudes) - Math.min(...latitudes) || 1;
  const lngSpan = Math.max(...longitudes) - Math.min(...longitudes) || 1;
  const left = 16 + ((item.longitude - Math.min(...longitudes)) / lngSpan) * 68;
  const top = 16 + ((Math.max(...latitudes) - item.latitude) / latSpan) * 68;
  return [left, top];
}

const joinLabels = {
  WAITLISTED: "Waitlisted · See Messages → Parties",
  PENDING: "Pending · See Messages → Parties",
  ACCEPTED: "Accepted · Open Messages → Parties",
  DECLINED: "Request declined",
  HOST: "Hosting",
};

function JoinParty({
  token,
  listingId,
  full,
  role,
  onChange,
  onParty,
}: {
  token: string;
  listingId: string;
  full: boolean;
  role?: PartyRole;
  onChange: (role: PartyRole) => void;
  onParty: () => void;
}) {
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function join() {
    setBusy(true);
    setStatus("");
    try {
      const item = await requestToJoin(token, listingId);
      onChange(item.status);
      onParty();
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Could not send your request.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="party-join">
      {!role && !busy && (
        <button type="button" onClick={() => void join()}>
          {full ? "Join waitlist" : "Request to join"}
        </button>
      )}
      <span role="status">{role ? joinLabels[role] : status || (busy ? "Sending…" : "")}</span>
      {role && (
        <button type="button" className="party-join-secondary" onClick={onParty}>
          {role === "ACCEPTED" ? "Open chat" : "View request"}
        </button>
      )}
    </div>
  );
}
