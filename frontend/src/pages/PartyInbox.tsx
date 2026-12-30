import { useContext, useEffect, useState } from "react";
import { LiveInbox } from "../hooks/useLiveInbox";
import { preview } from "../lib/messaging";
import { loadPeople } from "../lib/account";
import { closeDiscoveryListing } from "../lib/discovery";
import {
  leaveParty,
  decideJoin,
  getParty,
  listJoinRequests,
  listParties,
  openPartyChat,
  type JoinRequest,
  type Party,
  type PartyChat,
} from "../lib/parties";
import { Chat } from "../components/Chat";

const labels = {
  HOST: "Hosting",
  WAITLISTED: "Waitlisted",
  ACCEPTED: "Accepted",
  PENDING: "Pending",
  DECLINED: "Declined",
};

const rolePillClass = {
  HOST: "status-pill status-pill-brand",
  ACCEPTED: "status-pill status-pill-brand",
  WAITLISTED: "status-pill status-pill-amber",
  PENDING: "status-pill",
  DECLINED: "status-pill status-pill-danger",
};

function avatarText(label: string) {
  return (
    label
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? "")
      .join("") || "GO"
  );
}

export function PartyInbox({
  token,
  userId,
  initialPartyId,
}: {
  token: string;
  userId: string;
  initialPartyId?: string | null;
}) {
  const { threads, partyRevision, refresh, connected } = useContext(LiveInbox);
  const summaries = new Map(threads.map((item) => [item.listing_id, item]));
  const [authors, setAuthors] = useState<Record<string, string>>({});
  const authorIds = [
    ...new Set(
      threads.flatMap((item) =>
        item.listing_id && item.last_message ? [item.last_message.sender_user_id] : [],
      ),
    ),
  ]
    .sort()
    .join(",");
  useEffect(() => {
    let active = true;
    if (authorIds)
      void load(token, authorIds.split(","))
        .then((data) => {
          if (active) setAuthors(data);
        })
        .catch(() => {});
    return () => {
      active = false;
    };
  }, [token, authorIds]);

  const [parties, setParties] = useState<Party[]>([]);
  const [selection, setSelection] = useState<Party | null>(null);
  const [requests, setRequests] = useState<JoinRequest[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});
  const [chat, setChat] = useState<PartyChat | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [requested, setRequested] = useState(initialPartyId);
  const [error, setError] = useState("");

  async function load(token: string, ids: string[]) {
    const profiles = await loadPeople(token, ids);
    return Object.fromEntries(
      profiles.map((person) => [person.user_id, person.display_name || person.username]),
    );
  }

  const selectedId = selection?.id;
  const selectedRole = selection?.role;
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      try {
        const data = await listParties(token);
        if (!active) return;
        setParties(data);
        setChat((current) =>
          !current || data.some((p) => p.id === current.party.id && p.chat_open) ? current : null,
        );
        const selected = data.find((p) => p.id === (requested || selectedId));
        if (!selected && (requested || selectedId)) {
          // A cancellation on another device also removes the open request here.
          setSelection(null);
          setRequested(null);
        } else if (selected) {
          if (selected.role === "ACCEPTED" && selected.chat_open && (requested || selectedRole !== "ACCEPTED")) {
            const thread = await openPartyChat(token, selected.id);
            const people = await load(token, thread.party.member_ids);
            if (active) {
              setChat(thread);
              setNames(people);
              setSelection(null);
              setRequested(null);
            }
          } else if (selected.role === "HOST") {
            const rows = await listJoinRequests(token, selected.id);
            const people = await load(token, rows.map((r) => r.user_id));
            if (active) {
              setSelection(selected);
              setRequests(rows);
              setNames(people);
              setRequested(null);
            }
          } else if (active) {
            setSelection(selected);
            setRequested(null);
          }
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : "Please try again.");
      } finally {
        if (active) {
          setLoading(false);
          timer = setTimeout(() => void update(), connected ? 30000 : 5000);
        }
      }
    }
    void update();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [token, partyRevision, selectedId, selectedRole, requested, connected]);

  const listingId = chat?.party.id;
  useEffect(() => {
    if (!listingId) return;
    const id = listingId;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      try {
        const party = await getParty(token, id);
        const updated = await load(token, party.member_ids);
        if (active) {
          setChat((current) => current && { ...current, party });
          setNames(updated);
        }
      } catch {
        // The chat independently reports a failed membership or message request.
      } finally {
        if (active) timer = setTimeout(() => void update(), 8000);
      }
    }
    void update();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [listingId, token, partyRevision]);

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Please try again.");
    } finally {
      setBusy(false);
    }
  }

  async function openRequests(party: Party) {
    const rows = await listJoinRequests(token, party.id);
    setNames(
      await load(
        token,
        rows.map((item) => item.user_id),
      ),
    );
    setRequests(rows);
    setSelection(party);
  }

  async function openChat(party: Party) {
    const thread = await openPartyChat(token, party.id);
    setNames(await load(token, thread.party.member_ids));
    setChat(thread);
    setSelection(null);
  }

  async function decide(party: Party, join: JoinRequest, accept: boolean) {
    await decideJoin(token, party.id, join.id, accept);
    refresh();
    const rows = await listParties(token);
    setParties(rows);
    await openRequests(rows.find((row) => row.id === party.id) ?? party);
  }

  return (
    <section className="dashboard-section message-panel">
      <h1>Parties</h1>
      {error && (
        <p role="alert" className="message-error">
          {error}
        </p>
      )}
      {chat ? (
        <>
          <aside className="party-welcome" aria-label="Pinned party details">
            <small>You’re in! · {chat.party.member_ids.length} members</small>
            <strong>{chat.party.title}</strong>
            <span>
              {new Date(chat.party.starts_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}{" "}
              · {chat.party.place}
            </span>
          </aside>
          <Chat
            key={chat.id}
            token={token}
            userId={userId}
            chat={chat}
            peerName={chat.party.title}
            senderNames={names}
            onBack={() => {
              setChat(null);
              void run(async () => setParties(await listParties(token)));
            }}
          />
        </>
      ) : selection && selection.role !== "HOST" ? (
        <>
          <div className="message-section-heading">
            <div className="message-heading-left">
              <button type="button" className="message-secondary" onClick={() => setSelection(null)}>
                Back
              </button>
              <h2>{selection.title}</h2>
            </div>
            <span className={rolePillClass[selection.role]}>{labels[selection.role]}</span>
          </div>
          <div className="party-guest-status">
            <p role="status">
              {!selection.active && !selection.chat_open
                ? "This activity is closed."
                : {
                    PENDING: "Your request is pending. The chat opens when the host accepts you.",
                    WAITLISTED: "You’re on the waitlist. The host chooses a guest when a spot opens.",
                    ACCEPTED: "You’re accepted. Open your party chat.",
                    DECLINED: "The host declined this request.",
                  }[selection.role]}
            </p>
            <div className="message-actions">
              {selection.chat_open && (
                <button type="button" disabled={busy} onClick={() => void run(() => openChat(selection))}>
                  Open party chat
                </button>
              )}
              {selection.request_id && selection.role !== "DECLINED" && (
                <button
                  type="button"
                  className="message-secondary"
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      await leaveParty(token, selection.id, selection.request_id!);
                      setSelection(null);
                      setParties(await listParties(token));
                      refresh();
                    })
                  }
                >
                  {selection.role === "ACCEPTED" ? "Leave party" : "Cancel request"}
                </button>
              )}
            </div>
          </div>
        </>
      ) : selection ? (
        <>
          <div className="message-section-heading">
            <div className="message-heading-left">
              <button className="message-secondary" type="button" onClick={() => setSelection(null)}>
                Back
              </button>
              <h2>{selection.title}</h2>
            </div>
            <span className="status-pill status-pill-brand">
              {selection.spots_left} guest spots left
            </span>
          </div>

          <div className="message-actions">
            {selection.chat_open && (
              <button type="button" disabled={busy} onClick={() => void run(() => openChat(selection))}>
                Open party chat
              </button>
            )}
            {selection.active && (
              <button
                className="message-danger"
                type="button"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    if (
                      !window.confirm(
                        "Close this post to new requests? Accepted guests keep their chat history.",
                      )
                    )
                      return;
                    await closeDiscoveryListing(token, selection.id);
                    setSelection({ ...selection, active: false });
                    refresh();
                  })
                }
              >
                Close post
              </button>
            )}
          </div>

          <div className="message-section-heading">
            <h2>Join requests</h2>
          </div>
          {!selection.active && (
            <p role="status" className="message-status-banner">
              This activity is closed to new guests.
            </p>
          )}
          {selection.active && requests.some((r) => r.status === "WAITLISTED") && (
            <p className="message-status-banner">
              {selection.spots_left
                ? "Choose any waiting guest to fill a spot."
                : "Full · You can approve a guest when a spot opens."}
            </p>
          )}
          {requests.length === 0 ? (
            <p className="message-empty">No join requests yet.</p>
          ) : (
            <div className="message-list">
              {requests.map((join) => {
                const guestName = names[join.user_id] || "Guest";
                return (
                  <div className="message-person" key={join.id}>
                    <div className="message-person-main">
                      <div className="message-avatar" aria-hidden="true">
                        {avatarText(guestName)}
                      </div>
                      <div className="message-person-meta">
                        <span className="message-person-name">
                          {guestName}
                          {join.status === "WAITLISTED" && (
                            <span className="status-pill status-pill-amber">Waitlisted</span>
                          )}
                        </span>
                      </div>
                    </div>
                    {join.status === "PENDING" || join.status === "WAITLISTED" ? (
                      <div className="message-actions">
                        <button
                          type="button"
                          disabled={busy || !selection.active || selection.spots_left === 0}
                          onClick={() => void run(() => decide(selection, join, true))}
                        >
                          Accept
                        </button>
                        <button
                          type="button"
                          className="message-secondary"
                          disabled={busy}
                          onClick={() => void run(() => decide(selection, join, false))}
                        >
                          Decline
                        </button>
                      </div>
                    ) : (
                      <span className={rolePillClass[join.status]}>{labels[join.status]}</span>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </>
      ) : (
        <>
          <div className="message-section-heading">
            <h2>Your parties</h2>
            <button
              type="button"
              className="message-secondary"
              disabled={busy}
              onClick={() => void run(async () => setParties(await listParties(token)))}
            >
              Refresh
            </button>
          </div>
          {loading && parties.length === 0 && <p className="message-empty">Loading parties…</p>}
          {!loading && parties.length === 0 && (
            <p className="message-empty">Post an activity or request to join one in Discover.</p>
          )}
          <div className="message-list">
            {[...parties]
              .sort((a, b) =>
                (summaries.get(b.id)?.last_message?.created_at || "").localeCompare(
                  summaries.get(a.id)?.last_message?.created_at || "",
                ),
              )
              .map((party) => {
                const summary = party.chat_open ? summaries.get(party.id) : undefined;
                const last = summary?.last_message;
                return (
                  <div className="message-person" key={party.id}>
                    <div className="message-person-main">
                      <div
                        className="message-avatar"
                        data-tone={party.role === "WAITLISTED" ? "amber" : undefined}
                        aria-hidden="true"
                      >
                        {avatarText(party.title)}
                      </div>
                      <div className="chat-preview-copy">
                        <span className="chat-preview-title">
                          {party.title}
                          {!!summary?.unread && <b className="chat-count">{summary.unread}</b>}
                        </span>
                        {last && (
                          <span className="chat-preview-snippet">
                            {preview(last, userId, authors[last.sender_user_id] || "Guest")}
                          </span>
                        )}
                        <small>
                          <span className={rolePillClass[party.role]}>{labels[party.role]}</span>{" "}
                          · {party.place}
                        </small>
                      </div>
                    </div>
                    <div className="message-actions">
                      {party.role !== "HOST" && !party.chat_open && (
                        <button
                          type="button"
                          className="message-secondary"
                          onClick={() => setSelection(party)}
                        >
                          View request
                        </button>
                      )}
                      {party.request_id && party.role !== "DECLINED" && (
                        <button
                          type="button"
                          className="message-secondary"
                          disabled={busy}
                          onClick={() =>
                            void run(async () => {
                              if (
                                party.role === "ACCEPTED" &&
                                !window.confirm("Leave this activity and lose access to its chat?")
                              )
                                return;
                              await leaveParty(token, party.id, party.request_id!);
                              setParties(await listParties(token));
                              refresh();
                            })
                          }
                        >
                          {party.role === "ACCEPTED"
                            ? "Leave party"
                            : party.role === "WAITLISTED"
                              ? "Leave waitlist"
                              : "Cancel request"}
                        </button>
                      )}
                      {party.role === "HOST" && (
                        <button
                          type="button"
                          className={party.chat_open ? "message-secondary" : undefined}
                          disabled={busy}
                          onClick={() => void run(() => openRequests(party))}
                        >
                          Requests
                        </button>
                      )}
                      {party.chat_open && (
                        <button type="button" disabled={busy} onClick={() => void run(() => openChat(party))}>
                          Open party chat
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
          </div>
        </>
      )}
    </section>
  );
}
