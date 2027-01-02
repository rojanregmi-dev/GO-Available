import { useContext, useCallback, useEffect, useState } from "react";
import { loadPeople, type GoAccount } from "../lib/account";
import { LiveInbox } from "../hooks/useLiveInbox";
import { preview, listConversations, openConversation, type Conversation } from "../lib/messaging";
import { listRelationships, setBlocked, type Relationship } from "../lib/social";
import "../components/messaging.css";
import { PartyInbox } from "./PartyInbox";
import { Chat } from "../components/Chat";

type Identity = { token: string; userId: string };

export function MessagesPage({
  token,
  userId,
  initialPartyId,
  initialPeerId,
  initialConversationId,
}: {
  token: string | null;
  userId: string | null;
  initialPartyId?: string | null;
  initialPeerId?: string | null;
  initialConversationId?: string | null;
}) {
  if (!token) {
    return (
      <div className="message-shell">
        <section className="dashboard-section message-panel preview-card">
          <h1>Messages</h1>
          <p>Sign in to chat with friends and coordinate group plans.</p>
          <a className="btn btn-primary" href="/">
            Sign in
          </a>
        </section>
      </div>
    );
  }
  if (!userId) {
    return (
      <div className="message-shell">
        <section className="dashboard-section message-panel">
          <h1>Messages</h1>
          <p>Your GO account is needed to open Messages.</p>
        </section>
      </div>
    );
  }
  return (
    <MessageTabs
      key={userId}
      token={token}
      userId={userId}
      initialPartyId={initialPartyId}
      initialPeerId={initialPeerId}
      initialConversationId={initialConversationId}
    />
  );
}

function MessageTabs({
  token,
  userId,
  initialPartyId,
  initialPeerId,
  initialConversationId,
}: Identity & {
  initialPartyId?: string | null;
  initialPeerId?: string | null;
  initialConversationId?: string | null;
}) {
  const { threads, connected, partiesAvailable, communitiesAvailable } =
    useContext(LiveInbox);
  const total = (groups: boolean) =>
    threads.reduce(
      (count, t) =>
        count +
        ((groups ? Boolean(t.listing_id) : !t.listing_id && !t.community_id) ? t.unread : 0),
      0,
    );
  const badge = (groups: boolean) =>
    total(groups) > 0 ? <b className="chat-count">{total(groups)}</b> : null;
  const [parties, setParties] = useState(Boolean(initialPartyId));
  const [target, setTarget] = useState(initialPartyId);
  return (
    <div className="message-shell">
      <div className="message-tab-bar" role="group" aria-label="Message type">
        <button
          type="button"
          aria-pressed={!parties}
          onClick={() => {
            setTarget(null);
            setParties(false);
          }}
        >
          Direct messages {badge(false)}
        </button>
        <button type="button" aria-pressed={parties} onClick={() => setParties(true)}>
          Parties {badge(true)}
        </button>
        <small className={`live-status ${connected ? "is-live" : ""}`}>
          <span className="live-status-dot" aria-hidden="true" />
          {connected ? "Live" : "Checking for updates"}
        </small>
      </div>
      {!partiesAvailable && (
        <p className="message-degraded" role="status">
          Party chats are temporarily unavailable. Direct messages still work.
        </p>
      )}
      {!communitiesAvailable && (
        <p className="message-degraded" role="status">
          Group chats are temporarily unavailable. Direct messages still work.
        </p>
      )}
      {parties ? (
        <PartyInbox token={token} userId={userId} initialPartyId={target} />
      ) : (
        <Inbox
          token={token}
          userId={userId}
          initialPeerId={initialPeerId}
          initialConversationId={initialConversationId}
        />
      )}
    </div>
  );
}

function peerOf(chat: Conversation, userId: string) {
  return chat.first_user_id === userId ? chat.second_user_id : chat.first_user_id;
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Please try again.";
}

function avatarText(label: string) {
  return (
    label
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? "")
      .join("") || "GO"
  );
}

function Inbox({
  token,
  userId,
  initialPeerId,
  initialConversationId,
}: Identity & { initialPeerId?: string | null; initialConversationId?: string | null }) {
  const { threads } = useContext(LiveInbox);
  const summaries = new Map(threads.map((summary) => [summary.id, summary]));
  const directIds = threads
    .filter((row) => !row.listing_id && !row.community_id)
    .map((row) => row.id)
    .sort()
    .join(",");
  const [people, setPeople] = useState<Record<string, GoAccount>>({});
  const [relationships, setRelationships] = useState<Relationship[]>([]);
  const [chats, setChats] = useState<Conversation[]>([]);
  const [active, setActive] = useState<Conversation | null>(null);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    const [connections, conversations] = await Promise.all([listRelationships(token), listConversations(token)]);
    setRelationships(connections);
    setChats(conversations);
    const ids = [
      ...new Set([...connections.map((row) => row.peer_user_id), ...conversations.map((chat) => peerOf(chat, userId))]),
    ];
    const profiles = await loadPeople(token, ids);
    setPeople(Object.fromEntries(profiles.map((person) => [person.user_id, person])));
  }, [token, userId]);

  useEffect(() => {
    void refresh().catch((cause) => setError(errorText(cause)));
  }, [refresh, directIds]);

  useEffect(() => {
    if (!initialConversationId && !initialPeerId) return;
    let active = true;
    void (async () => {
      try {
        if (initialConversationId) {
          const conversations = await listConversations(token);
          const match = conversations.find((chat) => chat.id === initialConversationId);
          if (active && match) setActive(match);
          return;
        }
        if (initialPeerId) {
          const chat = await openConversation(token, initialPeerId);
          if (!active) return;
          setChats((previous) => [chat, ...previous.filter((row) => row.id !== chat.id)]);
          setActive(chat);
        }
      } catch (cause) {
        if (active) setError(errorText(cause));
      }
    })();
    return () => {
      active = false;
    };
  }, [token, initialConversationId, initialPeerId]);

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    setStatus("");
    try {
      await action();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  function name(id: string) {
    const person = people[id];
    return person?.display_name || person?.username || "GO member";
  }

  function block(peer: string, blocked: boolean) {
    void run(async () => {
      await setBlocked(token, peer, blocked);
      await refresh();
      setStatus(blocked ? "Member blocked." : "Member unblocked.");
    });
  }

  const activePeer = active && peerOf(active, userId);
  const activeBlock = Boolean(relationships.find((row) => row.peer_user_id === activePeer)?.blocked_by_you);

  return (
    <section className="dashboard-section message-panel">
      <h1>Messages</h1>
      {error && (
        <p role="alert" className="message-error">
          {error}
        </p>
      )}
      {status && (
        <p role="status" className="message-status-banner">
          {status}
        </p>
      )}
      {active && activePeer ? (
        <Chat
          key={active.id}
          token={token}
          userId={userId}
          chat={active}
          peerName={name(activePeer)}
          blocked={activeBlock}
          busy={busy}
          onBlock={() => block(activePeer, !activeBlock)}
          onBack={() => {
            setActive(null);
            void run(refresh);
          }}
        />
      ) : (
        <>
          <div className="message-section-heading">
            <h2>Conversations</h2>
          </div>
          {chats.length === 0 ? (
            <p className="message-empty">Find a friend in Communities. After you are friends, Message opens the chat here.</p>
          ) : (
            <div className="message-list">
              {[...chats]
                .sort((a, b) =>
                  (summaries.get(b.id)?.last_message?.created_at || "").localeCompare(
                    summaries.get(a.id)?.last_message?.created_at || "",
                  ),
                )
                .map((chat) => {
                  const summary = summaries.get(chat.id);
                  const peerName = name(peerOf(chat, userId));
                  return (
                    <div className="message-person" key={chat.id}>
                      <button className="chat-preview" type="button" onClick={() => setActive(chat)}>
                        <div className="message-avatar" aria-hidden="true">
                          {avatarText(peerName)}
                        </div>
                        <div className="chat-preview-copy">
                          <span className="chat-preview-title">
                            {peerName}
                            {!!summary?.unread && <b className="chat-count">{summary.unread}</b>}
                          </span>
                          <span className="chat-preview-snippet">
                            {preview(summary?.last_message, userId) || "Start the conversation"}
                          </span>
                        </div>
                      </button>
                    </div>
                  );
                })}
            </div>
          )}
        </>
      )}
    </section>
  );
}
