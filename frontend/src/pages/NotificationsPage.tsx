import { useEffect, useState } from "react";
import { loadPeople } from "../lib/account";
import {
  markAllNotificationsRead,
  markNotificationRead,
  noticeCopy,
  noticeTarget,
  type Notice,
  type NoticeTarget,
} from "../lib/notifications";
import "../components/notifications.css";

export function NotificationsPage({
  token,
  items,
  unread,
  onRefresh,
  onOpen,
}: {
  token: string | null;
  items: Notice[];
  unread: number;
  onRefresh: () => Promise<void>;
  onOpen: (target: NoticeTarget) => void;
}) {
  const [names, setNames] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const actorIds = [...new Set(items.map((item) => item.actor_user_id).filter(Boolean))].sort().join(",");

  useEffect(() => {
    if (!token || !actorIds) return;
    let active = true;
    void loadPeople(token, actorIds.split(","))
      .then((people) => {
        if (!active) return;
        setNames(
          Object.fromEntries(
            people.map((person) => [person.user_id, person.display_name || person.username]),
          ),
        );
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token, actorIds]);

  if (!token) {
    return (
      <section className="dashboard-section preview-card">
        <h1>Notifications</h1>
        <p>Sign in to see join requests, approvals, messages, and other updates.</p>
        <a className="btn btn-primary" href="/">
          Sign in
        </a>
      </section>
    );
  }

  async function open(item: Notice) {
    if (!token) return;
    setError("");
    try {
      if (!item.read_at) await markNotificationRead(token, item.id);
      await onRefresh();
      onOpen(noticeTarget(item));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Please try again.");
    }
  }

  async function readAll() {
    if (!token || busy) return;
    setBusy(true);
    setError("");
    try {
      await markAllNotificationsRead(token);
      await onRefresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="dashboard-section notification-panel">
      <div className="notification-heading">
        <div>
          <h1>Notifications</h1>
          <p>Join requests, approvals, messages, and other updates gather here.</p>
        </div>
        {unread > 0 && (
          <button type="button" className="btn" disabled={busy} onClick={() => void readAll()}>
            Mark all read
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="message-error">
          {error}
        </p>
      )}
      {items.length === 0 ? (
        <p className="message-empty">You are caught up. New updates will appear here.</p>
      ) : (
        <div className="notification-list">
          {items.map((item) => {
            const actor = (item.actor_user_id && names[item.actor_user_id]) || "Someone";
            const copy = noticeCopy(item, actor);
            return (
              <button
                key={item.id}
                type="button"
                className={`notification-item ${item.read_at ? "" : "is-unread"}`}
                onClick={() => void open(item)}
              >
                <span className="notification-copy">
                  <strong>{copy.title}</strong>
                  <span>{copy.body}</span>
                </span>
                <time dateTime={item.created_at}>{when(item.created_at)}</time>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}

function when(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}
