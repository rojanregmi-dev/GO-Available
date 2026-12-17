import { useContext, useEffect, useState } from "react";
import { LiveInbox } from "../hooks/useLiveInbox";
import { preview } from "../lib/messaging";
import { loadPeople } from "../lib/account";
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

export function PartyInbox({ token, userId }: { token: string; userId: string }) {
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
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  async function load(token: string, ids: string[]) {
    const profiles = await loadPeople(token, ids);
    return Object.fromEntries(
      profiles.map((person) => [person.user_id, person.display_name || person.username]),
    );
  }

  const selectedId = selection?.id;
  useEffect(() => {
    let active = true;
    async function update() {
      try {
        const data = await listParties(token);
        if (!active) return;
        setParties(data);
        setChat((current) =>
          !current || data.some((p) => p.id === current.party.id && p.chat_open) ? current : null,
        );
        const selected = data.find((p) => p.id === selectedId);
        if (selected) {
          const rows = await listJoinRequests(token, selected.id);
          const names = await load(
            token,
            rows.map((r) => r.user_id),
          );
          if (active) {
            setSelection(selected);
            setRequests(rows);
            setNames(names);
          }
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : "Please try again.");
      } finally {
        if (active) setBusy(false);
      }
    }
    void update();
    const timer = window.setInterval(update, connected ? 30000 : 5000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [token, partyRevision, selectedId, connected]);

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
      ) : selection ? (
        <>
          <div className="message-section-heading">
            <button className="message-secondary" type="button" onClick={() => setSelection(null)}>
              Back
            </button>
            <h2>{selection.title}</h2>
            <span>{selection.spots_left} guest spots left</span>
          </div>
          <h2>Join requests</h2>
          {requests.some((r) => r.status === "WAITLISTED") && (
            <p>
              {selection.spots_left
                ? "Choose any waiting guest to fill a spot."
                : "Full · You can approve a guest when a spot opens."}
            </p>
          )}
          {requests.length === 0 && <p>No join requests yet.</p>}
          {requests.map((join) => (
            <div className="message-person" key={join.id}>
              <span>
                {names[join.user_id] || "Guest"}{" "}
                {join.status === "WAITLISTED" && <small> · Waitlisted</small>}
              </span>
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
                    disabled={busy}
                    onClick={() => void run(() => decide(selection, join, false))}
                  >
                    Decline
                  </button>
                </div>
              ) : (
                <small>{labels[join.status]}</small>
              )}
            </div>
          ))}
          {selection.chat_open && (
            <button type="button" disabled={busy} onClick={() => void run(() => openChat(selection))}>
              Open party chat
            </button>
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
          {busy && parties.length === 0 && <p>Loading parties…</p>}
          {!busy && parties.length === 0 && <p>Post an activity or request to join one in Discover.</p>}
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
                  <div className="chat-preview">
                    <strong>
                      {party.title} {!!summary?.unread && <b className="chat-count">{summary.unread}</b>}
                    </strong>
                    {last && <span>{preview(last, userId, authors[last.sender_user_id] || "Guest")}</span>}
                    <small>
                      {labels[party.role]} · {party.place}
                    </small>
                  </div>
                  <div className="message-actions">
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
        </>
      )}
    </section>
  );
}
