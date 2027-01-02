import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { DiscoveryCard } from "../components/DiscoveryCard";
import {
  avatarSrc,
  createCalendarEntry,
  deleteCalendarEntry,
  listCalendar,
  updateAccount,
  uploadAvatar,
  type CalendarEntry,
  type CalendarKind,
  type GoAccount,
} from "../lib/account";
import { fetchProfileListings, listingPhotoSrc, type DiscoveryListing } from "../lib/discovery";
import { listParties, type Party } from "../lib/parties";
import type { PolicySection } from "./PoliciesPage";

type AgendaItem = {
  id: string;
  title: string;
  kind: string;
  starts_at: string;
  place: string;
  source: "personal" | "hosted" | "joined" | "post";
  listingId?: string;
  entryId?: string;
};

export function ProfilePage({
  userId,
  name,
  username,
  revision,
  signedIn: _signedIn,
  onCreate,
  token,
  onParty,
  onOpenPolicies,
  account,
  onAccountChange,
  isSelf = true,
  actions,
}: {
  userId: string | null;
  name: string;
  username?: string;
  revision: number;
  signedIn: boolean;
  onCreate?: () => void;
  token?: string | null;
  onParty?: (id: string) => void;
  onOpenPolicies?: (section: PolicySection) => void;
  account?: GoAccount | null;
  onAccountChange?: (account: GoAccount) => void;
  isSelf?: boolean;
  actions?: ReactNode;
}) {
  const [items, setItems] = useState<DiscoveryListing[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [editing, setEditing] = useState(false);
  const [displayName, setDisplayName] = useState(name);
  const [handle, setHandle] = useState(username ?? "");
  const [dateOfBirth, setDateOfBirth] = useState(account?.date_of_birth ?? "");
  const [saving, setSaving] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [month, setMonth] = useState(() => startOfMonth(new Date()));
  const [selectedDay, setSelectedDay] = useState(() => dayKey(new Date()));
  const [personal, setPersonal] = useState<CalendarEntry[]>([]);
  const [parties, setParties] = useState<Party[]>([]);
  const [calendarError, setCalendarError] = useState("");
  const [adding, setAdding] = useState(false);
  const photo = avatarSrc(account);
  const label = name.trim() || "You";

  useEffect(() => {
    setDisplayName(name);
    setHandle(username ?? "");
    setDateOfBirth(account?.date_of_birth ?? "");
  }, [name, username, account?.date_of_birth]);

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

  useEffect(() => {
    if (!token || !isSelf) {
      setPersonal([]);
      setParties([]);
      return;
    }
    const from = month.toISOString();
    const to = addMonths(month, 1).toISOString();
    let active = true;
    Promise.all([listCalendar(token, from, to), listParties(token)])
      .then(([entries, nextParties]) => {
        if (!active) return;
        setPersonal(entries);
        setParties(nextParties);
        setCalendarError("");
      })
      .catch((error: Error) => {
        if (active) setCalendarError(error.message);
      });
    return () => {
      active = false;
    };
  }, [token, month, revision, isSelf]);

  const agenda = useMemo(() => {
    const rows: AgendaItem[] = [
      ...personal.map((entry) => ({
        id: `personal-${entry.id}`,
        title: entry.title,
        kind: entry.kind,
        starts_at: entry.starts_at,
        place: entry.place,
        source: "personal" as const,
        entryId: entry.id,
      })),
      ...parties
        .filter((party) => party.role === "HOST" || party.role === "ACCEPTED")
        .map((party) => ({
          id: `party-${party.id}`,
          title: party.title,
          kind: party.role === "HOST" ? "Hosting" : "Joined",
          starts_at: party.starts_at,
          place: party.place,
          source: party.role === "HOST" ? ("hosted" as const) : ("joined" as const),
          listingId: party.id,
        })),
      ...items
        .filter((item) => item.mode !== "ACTIVITY")
        .map((item) => ({
          id: `post-${item.id}`,
          title: item.title,
          kind: item.mode === "MEET" ? "Meet" : "Earn",
          starts_at: item.starts_at,
          place: item.place,
          source: "post" as const,
          listingId: item.id,
        })),
    ];
    return rows.sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  }, [personal, parties, items]);

  const days = monthDays(month);
  const selectedItems = agenda.filter((item) => dayKey(new Date(item.starts_at)) === selectedDay);
  const selected = items.find((item) => item.id === selectedId) ?? items[0];

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    if (!token) return;
    setSaving(true);
    setProfileError("");
    try {
      const next = await updateAccount(token, {
        display_name: displayName.trim(),
        username: handle.trim(),
        ...(dateOfBirth ? { date_of_birth: dateOfBirth } : {}),
      });
      onAccountChange?.(next);
      setEditing(false);
    } catch (error) {
      setProfileError(error instanceof Error ? error.message : "Profile could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  async function changePhoto(file: File | undefined) {
    if (!token || !file) return;
    setSaving(true);
    setProfileError("");
    try {
      onAccountChange?.(await uploadAvatar(token, file));
    } catch (error) {
      setProfileError(error instanceof Error ? error.message : "The profile picture could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  async function addEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const starts = String(form.get("starts_at") || "");
    setSaving(true);
    setCalendarError("");
    try {
      const created = await createCalendarEntry(token, {
        title: String(form.get("title") || ""),
        kind: String(form.get("kind") || "PLAN") as CalendarKind,
        starts_at: new Date(starts).toISOString(),
        place: String(form.get("place") || ""),
        note: String(form.get("note") || ""),
      });
      setPersonal((current) => [...current, created].sort((a, b) => a.starts_at.localeCompare(b.starts_at)));
      setSelectedDay(dayKey(new Date(created.starts_at)));
      setAdding(false);
      formElement.reset();
    } catch (error) {
      setCalendarError(error instanceof Error ? error.message : "That plan could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  async function removeEntry(id: string) {
    if (!token) return;
    await deleteCalendarEntry(token, id);
    setPersonal((current) => current.filter((entry) => entry.id !== id));
  }

  return (
    <section className="profile-panel">
      <div className="profile-header-card">
        <div className="profile-identity">
          <h1>{label}</h1>
          {username && <p className="profile-handle">@{username}</p>}
          {isSelf && account?.date_of_birth && (
            <p className="profile-handle">Born {formatBirthDate(account.date_of_birth)}</p>
          )}
        </div>

        <div className="profile-orbit" aria-label={isSelf ? "Posts around your profile" : "Posts around their profile"}>
          <div className={`profile-avatar ${items.length ? "profile-avatar-live" : ""}`}>
            {photo ? <img src={photo} alt="" /> : initials(label)}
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
                {listingPhotoSrc(item, 200) && (
                  <img
                    src={listingPhotoSrc(item, 200)}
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

        {(isSelf || actions) && (
          <div className="profile-actions">
            {isSelf && token && (
              <>
                <button className="btn btn-secondary" type="button" onClick={() => setEditing((value) => !value)}>
                  {editing ? "Close editor" : "Edit profile"}
                </button>
                <label className="btn btn-secondary profile-photo-btn">
                  Change photo
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    hidden
                    onChange={(event) => {
                      void changePhoto(event.target.files?.[0]);
                      event.target.value = "";
                    }}
                  />
                </label>
              </>
            )}
            {isSelf && onCreate && (
              <button className="btn btn-primary" type="button" onClick={onCreate}>
                Create a post
              </button>
            )}
            {!isSelf && actions}
          </div>
        )}

        {isSelf && editing && token && (
          <form className="profile-edit" onSubmit={saveProfile}>
            <label>
              Name
              <input value={displayName} onChange={(event) => setDisplayName(event.target.value)} maxLength={80} />
            </label>
            <label>
              Username
              <input value={handle} onChange={(event) => setHandle(event.target.value)} maxLength={30} />
            </label>
            <label>
              Date of birth
              <input
                type="date"
                value={dateOfBirth}
                max={new Date().toISOString().slice(0, 10)}
                onChange={(event) => setDateOfBirth(event.target.value)}
              />
            </label>
            <button className="btn btn-primary" type="submit" disabled={saving}>
              Save profile
            </button>
          </form>
        )}
        {profileError && (
          <p className="discovery-empty" role="alert">
            {profileError}
          </p>
        )}
      </div>

      {isSelf && token && (
        <section className="profile-calendar" aria-label="Personal calendar">
          <div className="profile-calendar-head">
            <button type="button" className="btn btn-secondary" onClick={() => setMonth(addMonths(month, -1))}>
              Previous
            </button>
            <h2>
              {month.toLocaleString(undefined, { month: "long", year: "numeric" })}
            </h2>
            <button type="button" className="btn btn-secondary" onClick={() => setMonth(addMonths(month, 1))}>
              Next
            </button>
          </div>
          <div className="profile-calendar-grid">
            {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((day) => (
              <span key={day} className="profile-calendar-dow">
                {day}
              </span>
            ))}
            {days.map((day) => {
              const key = dayKey(day.date);
              const count = agenda.filter((item) => dayKey(new Date(item.starts_at)) === key).length;
              return (
                <button
                  key={key + String(day.inMonth)}
                  type="button"
                  className={`profile-calendar-day ${day.inMonth ? "" : "is-outside"} ${key === selectedDay ? "is-selected" : ""}`}
                  onClick={() => {
                    setSelectedDay(key);
                    if (!day.inMonth) setMonth(startOfMonth(day.date));
                  }}
                >
                  <span>{day.date.getDate()}</span>
                  {count > 0 && <i aria-label={`${count} plans`}>{count}</i>}
                </button>
              );
            })}
          </div>
          <div className="profile-day-agenda">
            <div className="profile-calendar-head">
              <h3>{formatDay(selectedDay)}</h3>
              <button type="button" className="btn btn-primary" onClick={() => setAdding((value) => !value)}>
                {adding ? "Cancel" : "Add to schedule"}
              </button>
            </div>
            {adding && (
              <form className="profile-edit" onSubmit={addEntry}>
                <label>
                  Title
                  <input name="title" required maxLength={80} />
                </label>
                <label>
                  Type
                  <select name="kind" defaultValue="PLAN">
                    <option value="PLAN">Plan</option>
                    <option value="EVENT">Event</option>
                    <option value="MEETING">Meeting</option>
                  </select>
                </label>
                <label>
                  Starts
                  <input name="starts_at" type="datetime-local" required defaultValue={localInputValue(selectedDay)} />
                </label>
                <label>
                  Place
                  <input name="place" maxLength={120} />
                </label>
                <label>
                  Note
                  <input name="note" maxLength={500} />
                </label>
                <button className="btn btn-primary" type="submit" disabled={saving}>
                  Save to calendar
                </button>
              </form>
            )}
            {calendarError && (
              <p className="discovery-empty" role="alert">
                {calendarError}
              </p>
            )}
            {selectedItems.length === 0 && <p className="discovery-empty">Nothing planned for this day.</p>}
            {selectedItems.map((item) => (
              <article key={item.id} className="profile-agenda-item">
                <div>
                  <strong>{item.title}</strong>
                  <p>
                    {item.kind} · {formatTime(item.starts_at)}
                    {item.place ? ` · ${item.place}` : ""}
                  </p>
                </div>
                {item.listingId && item.source !== "post" && (
                  <button type="button" className="btn btn-secondary" onClick={() => onParty?.(item.listingId!)}>
                    Open
                  </button>
                )}
                {item.entryId && (
                  <button type="button" className="btn btn-secondary" onClick={() => void removeEntry(item.entryId!)}>
                    Remove
                  </button>
                )}
              </article>
            ))}
          </div>
        </section>
      )}

      {!userId && (
        <p className="discovery-empty">Sign in to see your posts circle your profile.</p>
      )}
      {userId && state === "ready" && items.length === 0 && (
        <p className="discovery-empty">
          {isSelf ? "No posts yet. A new post appears here as a bubble." : "No posts yet."}
        </p>
      )}
      {state === "error" && (
        <p className="discovery-empty" role="alert">
          {isSelf ? "Your posts could not be loaded." : "Their posts could not be loaded."}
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
              isSelf && token && selected.mode === "ACTIVITY" ? (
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
      {isSelf && onOpenPolicies && (
        <button className="profile-policy-link" type="button" onClick={() => onOpenPolicies("privacy")}>
          Privacy Policy, age, rules, and disclaimer
        </button>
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

function startOfMonth(date: Date) {
  return new Date(date.getFullYear(), date.getMonth(), 1);
}

function addMonths(date: Date, count: number) {
  return new Date(date.getFullYear(), date.getMonth() + count, 1);
}

function dayKey(date: Date) {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

function monthDays(month: Date) {
  const first = startOfMonth(month);
  const start = new Date(first);
  start.setDate(1 - first.getDay());
  return Array.from({ length: 42 }, (_, index) => {
    const date = new Date(start);
    date.setDate(start.getDate() + index);
    return { date, inMonth: date.getMonth() === month.getMonth() };
  });
}

function formatBirthDate(value: string) {
  return new Date(`${value}T12:00:00`).toLocaleDateString(undefined, {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
}

function formatDay(key: string) {
  return new Date(`${key}T12:00:00`).toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

function formatTime(value: string) {
  return new Date(value).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

function localInputValue(day: string) {
  return `${day}T09:00`;
}
