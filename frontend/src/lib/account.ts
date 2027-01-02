import { apiFetch } from "./telemetry";
import { request } from "./http";

export type GoAccount = {
  user_id: string;
  username: string;
  display_name: string;
  date_of_birth?: string | null;
  avatar_url?: string | null;
};

export type CalendarKind = "PLAN" | "EVENT" | "MEETING";
export type CalendarEntry = {
  id: string;
  title: string;
  kind: CalendarKind;
  starts_at: string;
  ends_at: string | null;
  place: string;
  note: string;
};

export function avatarSrc(account: Pick<GoAccount, "avatar_url"> | null | undefined) {
  if (!account?.avatar_url) return "";
  if (account.avatar_url.startsWith("http")) return account.avatar_url;
  return `${accountApiBase()}${account.avatar_url}`;
}

export function accountApiBase() {
  const configured = import.meta.env.VITE_ACCOUNT_API_URL?.trim();
  return (configured || "/account-api").replace(/\/$/, "");
}

export async function ensureAccount(
  token: string,
  email: string,
  displayName: string,
  dateOfBirth = "",
) {
  const headers = {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };
  const current = await apiFetch(`${accountApiBase()}/api/v1/account/me`, { headers });
  if (current.ok) {
    const account = (await current.json()) as GoAccount;
    if (!account.date_of_birth && dateOfBirth) {
      return updateAccount(token, { date_of_birth: dateOfBirth });
    }
    return account;
  }
  if (current.status !== 404) throw new Error("Your GO account could not be loaded.");

  const username = usernameFromEmail(email);
  const profile = {
    display_name: displayName || username,
    ...(dateOfBirth ? { date_of_birth: dateOfBirth } : {}),
  };
  const created = await apiFetch(`${accountApiBase()}/api/v1/account`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      username,
      ...profile,
    }),
  });
  if (created.status === 409) {
    const retry = await apiFetch(`${accountApiBase()}/api/v1/account`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        username: `${username.slice(0, 24)}${Math.floor(1000 + Math.random() * 9000)}`,
        ...profile,
      }),
    });
    if (!retry.ok) throw new Error("Choose a username from the sign-in account before posting.");
    return (await retry.json()) as GoAccount;
  }
  if (!created.ok) throw new Error("Your GO account could not be created.");
  return (await created.json()) as GoAccount;
}

function usernameFromEmail(email: string) {
  let name = (email.split("@")[0] ?? "go").toLowerCase().replace(/[^a-z0-9._]/g, "");
  name = name.replace(/^[._]+/, "");
  if (!/^[a-z0-9]/.test(name)) name = `go${name}`;
  if (name.length < 3) name = `${name}go`.padEnd(3, "0");
  return name.slice(0, 30);
}

export function findPerson(token: string, username: string) {
  const params = new URLSearchParams({ username });
  return request<GoAccount[]>(token, `${accountApiBase()}/api/v1/account/people?${params}`, {}, []);
}

export function updateAccount(
  token: string,
  body: { display_name?: string; username?: string; date_of_birth?: string },
) {
  return request<GoAccount>(token, `${accountApiBase()}/api/v1/account/me`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export async function uploadAvatar(token: string, file: File) {
  const body = new FormData();
  body.append("avatar", file);
  const response = await apiFetch(`${accountApiBase()}/api/v1/account/me/avatar`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body,
  });
  if (!response.ok) {
    const data = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(
      typeof data?.detail === "string" ? data.detail : "The profile picture could not be saved.",
    );
  }
  return (await response.json()) as GoAccount;
}

export function listCalendar(token: string, from: string, to: string) {
  const params = new URLSearchParams({ from, to });
  return request<CalendarEntry[]>(
    token,
    `${accountApiBase()}/api/v1/account/calendar?${params}`,
  );
}

export function createCalendarEntry(
  token: string,
  body: {
    title: string;
    kind: CalendarKind;
    starts_at: string;
    ends_at?: string | null;
    place?: string;
    note?: string;
  },
) {
  return request<CalendarEntry>(token, `${accountApiBase()}/api/v1/account/calendar`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function deleteCalendarEntry(token: string, id: string) {
  return request<void>(token, `${accountApiBase()}/api/v1/account/calendar/${id}`, {
    method: "DELETE",
  });
}

export async function loadPeople(token: string, ids: string[]) {
  const people: GoAccount[] = [];
  for (let start = 0; start < ids.length; start += 100) {
    const params = new URLSearchParams(ids.slice(start, start + 100).map((id) => ["user_id", id]));
    people.push(...await request<GoAccount[]>(token, `${accountApiBase()}/api/v1/account/people?${params}`, {}, []));
  }
  return people;
}
