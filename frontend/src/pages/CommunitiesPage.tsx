import { useCallback, useEffect, useState, type FormEvent } from "react";
import { findPerson, loadPeople, type GoAccount } from "../lib/account";
import {
  addCommunityMember,
  askToConnect,
  createCommunity,
  decideFriendship,
  getCommunity,
  leaveCommunity,
  listCommunities,
  listRelationships,
  setBlocked,
  type Community,
  type Relationship,
} from "../lib/social";
import { openCommunityChat, type CommunityChat } from "../lib/messaging";
import { Chat } from "../components/Chat";
import { ProfilePage } from "./ProfilePage";
import "../components/messaging.css";
import "../components/communities.css";

type Identity = { token: string; userId: string };

export function CommunitiesPage({
  token,
  userId,
  initialPeerId,
  initialCommunityId,
  onMessage,
  onParty,
}: {
  token: string | null;
  userId: string | null;
  initialPeerId?: string | null;
  initialCommunityId?: string | null;
  onMessage: (peerId: string) => void;
  onParty?: (id: string) => void;
}) {
  if (!token) {
    return (
      <div className="message-shell">
        <section className="dashboard-section message-panel preview-card">
          <h1>Communities</h1>
          <p>Sign in to find people, create named groups, and manage friend requests.</p>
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
          <h1>Communities</h1>
          <p>Your GO account is needed to find people.</p>
        </section>
      </div>
    );
  }
  return (
    <CommunityDirectory
      key={userId}
      token={token}
      userId={userId}
      initialPeerId={initialPeerId}
      initialCommunityId={initialCommunityId}
      onMessage={onMessage}
      onParty={onParty}
    />
  );
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Please try again.";
}

async function openGroupChat(token: string, communityId: string) {
  try {
    return await openCommunityChat(token, communityId);
  } catch (cause) {
    if (!(cause instanceof Error) || !cause.message.includes("temporarily unavailable")) throw cause;
    await new Promise((resolve) => setTimeout(resolve, 400));
    return openCommunityChat(token, communityId);
  }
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

function CommunityDirectory({
  token,
  userId,
  initialPeerId,
  initialCommunityId,
  onMessage,
  onParty,
}: Identity & {
  initialPeerId?: string | null;
  initialCommunityId?: string | null;
  onMessage: (peerId: string) => void;
  onParty?: (id: string) => void;
}) {
  const [people, setPeople] = useState<Record<string, GoAccount>>({});
  const [relationships, setRelationships] = useState<Relationship[]>([]);
  const [groups, setGroups] = useState<Community[]>([]);
  const [viewing, setViewing] = useState<GoAccount | null>(null);
  const [openGroup, setOpenGroup] = useState<Community | null>(null);
  const [groupChat, setGroupChat] = useState<CommunityChat | null>(null);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    const [connections, nextGroups] = await Promise.all([listRelationships(token), listCommunities(token)]);
    setRelationships(connections);
    setGroups(nextGroups);
    const ids = [...new Set(connections.map((row) => row.peer_user_id))];
    const profiles = ids.length ? await loadPeople(token, ids) : [];
    setPeople((current) => ({
      ...current,
      ...Object.fromEntries(profiles.map((person) => [person.user_id, person])),
    }));
  }, [token]);

  useEffect(() => {
    void refresh().catch((cause) => setError(errorText(cause)));
  }, [refresh]);

  useEffect(() => {
    if (!initialPeerId) return;
    let active = true;
    void loadPeople(token, [initialPeerId])
      .then((profiles) => {
        if (!active) return;
        const found = profiles[0];
        if (!found) {
          setError("That member could not be loaded.");
          return;
        }
        setPeople((current) => ({ ...current, [found.user_id]: found }));
        setViewing(found);
      })
      .catch((cause) => {
        if (active) setError(errorText(cause));
      });
    return () => {
      active = false;
    };
  }, [token, initialPeerId]);

  useEffect(() => {
    if (!initialCommunityId) return;
    let active = true;
    void getCommunity(token, initialCommunityId)
      .then(async (group) => {
        if (!active) return;
        const ids = (group.members ?? []).map((row) => row.user_id);
        const profiles = ids.length ? await loadPeople(token, ids) : [];
        if (!active) return;
        setPeople((current) => ({
          ...current,
          ...Object.fromEntries(profiles.map((person) => [person.user_id, person])),
        }));
        setViewing(null);
        setOpenGroup(group);
        setGroupChat(await openGroupChat(token, group.id));
      })
      .catch((cause) => {
        if (active) setError(errorText(cause));
      });
    return () => {
      active = false;
    };
  }, [token, initialCommunityId]);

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
    const person = people[id] ?? (viewing?.user_id === id ? viewing : null);
    return person?.display_name || person?.username || "GO member";
  }

  function relationshipFor(peer: string) {
    return relationships.find((row) => row.peer_user_id === peer);
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const username = String(new FormData(event.currentTarget).get("username")).trim().replace(/^@/, "");
    if (!username) return;
    void run(async () => {
      setViewing(null);
      setOpenGroup(null);
      const [found] = await findPerson(token, username);
      if (!found || found.user_id === userId) {
        setStatus(found ? "That’s your account." : "No member with that username.");
        return;
      }
      setPeople((current) => ({ ...current, [found.user_id]: found }));
      await refresh();
      setViewing(found);
    });
  }

  function openProfile(person: GoAccount) {
    setStatus("");
    setError("");
    setOpenGroup(null);
    setViewing(person);
  }

  function createGroup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const name = String(new FormData(form).get("name")).trim();
    if (!name) return;
    void run(async () => {
      const created = await createCommunity(token, name);
      form.reset();
      await refresh();
      setViewing(null);
      setOpenGroup(null);
      setGroupChat(null);
      setStatus("Group created.");
    });
  }

  function showGroup(id: string) {
    void run(async () => {
      const group = await getCommunity(token, id);
      const ids = (group.members ?? []).map((row) => row.user_id);
      const profiles = ids.length ? await loadPeople(token, ids) : [];
      setPeople((current) => ({
        ...current,
        ...Object.fromEntries(profiles.map((person) => [person.user_id, person])),
      }));
      setViewing(null);
      setOpenGroup(group);
      setGroupChat(await openGroupChat(token, group.id));
    });
  }

  function addFriendToGroup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!openGroup) return;
    const username = String(new FormData(event.currentTarget).get("member")).trim().replace(/^@/, "");
    if (!username) return;
    void run(async () => {
      const [found] = await findPerson(token, username);
      if (!found || found.user_id === userId) {
        setStatus(found ? "That’s your account." : "No member with that username.");
        return;
      }
      const group = await addCommunityMember(token, openGroup.id, found.user_id);
      setPeople((current) => ({ ...current, [found.user_id]: found }));
      setOpenGroup(group);
      await refresh();
      setStatus("Friend added to the group.");
    });
  }

  const viewingRelation = viewing ? relationshipFor(viewing.user_id) : undefined;

  if (openGroup) {
    const senderNames = Object.fromEntries(
      (openGroup.members ?? []).map((row) => [
        row.user_id,
        row.user_id === userId ? "You" : name(row.user_id),
      ]),
    );
    return (
      <div className="message-shell">
        <section className="dashboard-section message-panel community-group">
          <button
            type="button"
            className="message-secondary community-back"
            onClick={() => {
              setOpenGroup(null);
              setGroupChat(null);
              void run(refresh);
            }}
          >
            Back to Communities
          </button>
          <h1>{openGroup.name}</h1>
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
          <p>
            {openGroup.member_count} {openGroup.member_count === 1 ? "member" : "members"}
          </p>
          <form className="message-search" onSubmit={addFriendToGroup}>
            <label>
              Add a friend
              <input name="member" placeholder="@username" maxLength={31} required />
            </label>
            <button disabled={busy}>Add</button>
          </form>
          <div className="message-list">
            {(openGroup.members ?? []).map((row) => {
              const label = row.user_id === userId ? "You" : name(row.user_id);
              return (
                <div className="message-person" key={row.user_id}>
                  <div className="message-person-main">
                    <div className="message-avatar" aria-hidden="true">
                      {avatarText(label)}
                    </div>
                    <div className="message-person-meta">
                      <span className="message-person-name">{label}</span>
                      <small>{row.user_id === openGroup.owner_user_id ? "Owner" : "Member"}</small>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
          <div className="message-section-heading">
            <h2>Messages</h2>
          </div>
          {groupChat ? (
            <Chat
              key={groupChat.id}
              token={token}
              userId={userId}
              chat={groupChat}
              peerName={openGroup.name}
              senderNames={senderNames}
              onBack={() => {
                setOpenGroup(null);
                setGroupChat(null);
                void run(refresh);
              }}
            />
          ) : error ? (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  setGroupChat(await openGroupChat(token, openGroup.id));
                })
              }
            >
              Retry chat
            </button>
          ) : (
            <p className="message-empty">Opening group chat…</p>
          )}
          <button
            type="button"
            className="message-secondary"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await leaveCommunity(token, openGroup.id);
                setOpenGroup(null);
                setGroupChat(null);
                await refresh();
                setStatus("You left the group.");
              })
            }
          >
            Leave group
          </button>
        </section>
      </div>
    );
  }

  return (
    <div className="message-shell">
      <section className="dashboard-section message-panel">
        <h1>Communities</h1>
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

        <form className="message-search" onSubmit={createGroup}>
          <label>
            Create a group
            <input name="name" placeholder="Saturday crew" maxLength={40} required />
          </label>
          <button disabled={busy}>Create</button>
        </form>

        <form className="message-search" onSubmit={search}>
          <label>
            Find a friend
            <input name="username" placeholder="@username" maxLength={31} required />
          </label>
          <button disabled={busy}>Find</button>
        </form>

        {viewing ? (
          <button
            type="button"
            className="message-secondary community-back"
            onClick={() => {
              setViewing(null);
              void run(refresh);
            }}
          >
            Back to Communities
          </button>
        ) : (
          <>
            <div className="message-section-heading">
              <h2>Your groups</h2>
            </div>
            {groups.length === 0 ? (
              <p className="message-empty">Create a group and give it a name.</p>
            ) : (
              <div className="community-circles">
                {groups.map((group) => (
                  <button
                    key={group.id}
                    type="button"
                    className="community-circle"
                    onClick={() => showGroup(group.id)}
                    disabled={busy}
                  >
                    <span className="community-circle-avatar" aria-hidden="true">
                      {avatarText(group.name)}
                    </span>
                    <span className="community-circle-name">{group.name}</span>
                  </button>
                ))}
              </div>
            )}

            <div className="message-section-heading">
              <h2>Friends & requests</h2>
              <button type="button" className="message-secondary" disabled={busy} onClick={() => void run(refresh)}>
                Refresh
              </button>
            </div>
            {relationships.length === 0 ? (
              <p className="message-empty">Find someone by username to open their profile.</p>
            ) : (
              <div className="message-list">
                {relationships.map((row) => {
                  const person = people[row.peer_user_id];
                  return (
                    <div className="message-person" key={row.id}>
                      <button
                        type="button"
                        className="community-person-link"
                        onClick={() => person && openProfile(person)}
                        disabled={!person}
                      >
                        <div className="message-avatar" aria-hidden="true">
                          {avatarText(name(row.peer_user_id))}
                        </div>
                        <div className="message-person-meta">
                          <span className="message-person-name">{name(row.peer_user_id)}</span>
                          <small>
                            {row.blocked_by_you
                              ? "Blocked"
                              : row.status === "ACCEPTED"
                                ? "Friend"
                                : row.incoming
                                  ? "Sent you a friend request"
                                  : "Request sent"}
                          </small>
                        </div>
                      </button>
                      {row.blocked_by_you ? (
                        <button
                          type="button"
                          className="message-secondary"
                          disabled={busy}
                          onClick={() =>
                            void run(async () => {
                              await setBlocked(token, row.peer_user_id, false);
                              await refresh();
                              setStatus("Member unblocked.");
                            })
                          }
                        >
                          Unblock
                        </button>
                      ) : row.status === "ACCEPTED" ? (
                        <button type="button" disabled={busy} onClick={() => onMessage(row.peer_user_id)}>
                          Message
                        </button>
                      ) : row.incoming ? (
                        <div className="message-actions">
                          {[true, false].map((accept) => (
                            <button
                              key={String(accept)}
                              type="button"
                              className={accept ? undefined : "message-secondary"}
                              disabled={busy}
                              onClick={() =>
                                void run(async () => {
                                  await decideFriendship(token, row.id, accept);
                                  await refresh();
                                })
                              }
                            >
                              {accept ? "Accept" : "Decline"}
                            </button>
                          ))}
                        </div>
                      ) : (
                        <span className="status-pill">Request sent</span>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </>
        )}
      </section>
      {viewing && (
        <div className="community-profile">
          <ProfilePage
            userId={viewing.user_id}
            name={viewing.display_name || viewing.username}
            username={viewing.username}
            revision={0}
            signedIn
            isSelf={false}
            token={token}
            account={viewing}
            onParty={onParty}
            actions={
              <ProfileActions
                busy={busy}
                relation={viewingRelation}
                onAdd={() =>
                  void run(async () => {
                    await askToConnect(token, viewing.user_id);
                    await refresh();
                    setStatus("Friend request sent.");
                  })
                }
                onDecide={(accept) =>
                  void run(async () => {
                    if (!viewingRelation) return;
                    await decideFriendship(token, viewingRelation.id, accept);
                    await refresh();
                    setStatus(accept ? "You are now friends." : "Request declined.");
                  })
                }
                onMessage={() => onMessage(viewing.user_id)}
                onUnblock={() =>
                  void run(async () => {
                    await setBlocked(token, viewing.user_id, false);
                    await refresh();
                    setStatus("Member unblocked.");
                  })
                }
              />
            }
          />
        </div>
      )}
    </div>
  );
}

function ProfileActions({
  busy,
  relation,
  onAdd,
  onDecide,
  onMessage,
  onUnblock,
}: {
  busy: boolean;
  relation?: Relationship;
  onAdd: () => void;
  onDecide: (accept: boolean) => void;
  onMessage: () => void;
  onUnblock: () => void;
}) {
  if (relation?.blocked_by_you) {
    return (
      <button type="button" className="btn btn-secondary" disabled={busy} onClick={onUnblock}>
        Unblock
      </button>
    );
  }
  if (relation?.status === "ACCEPTED") {
    return (
      <button type="button" className="btn btn-primary" disabled={busy} onClick={onMessage}>
        Message
      </button>
    );
  }
  if (relation?.incoming) {
    return (
      <>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => onDecide(true)}>
          Accept
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => onDecide(false)}>
          Decline
        </button>
      </>
    );
  }
  if (relation?.status === "PENDING") {
    return <span className="status-pill">Request sent</span>;
  }
  return (
    <button type="button" className="btn btn-primary" disabled={busy} onClick={onAdd}>
      Add friend
    </button>
  );
}
