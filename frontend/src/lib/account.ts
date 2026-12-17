import { request } from "./http";

export type GoAccount = {
  user_id: string;
  username: string;
  display_name: string;
};

export function accountApiBase() {
  const configured = import.meta.env.VITE_ACCOUNT_API_URL?.trim();
  return (configured || "/account-api").replace(/\/$/, "");
}

export async function ensureAccount(token: string, email: string, displayName: string) {
  const headers = {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };
  const current = await fetch(`${accountApiBase()}/api/v1/account/me`, { headers });
  if (current.ok) return (await current.json()) as GoAccount;
  if (current.status !== 404) throw new Error("Your GO account could not be loaded.");

  const username = usernameFromEmail(email);
  const created = await fetch(`${accountApiBase()}/api/v1/account`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      username,
      display_name: displayName || username,
    }),
  });
  if (created.status === 409) {
    const retry = await fetch(`${accountApiBase()}/api/v1/account`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        username: `${username.slice(0, 24)}${Math.floor(1000 + Math.random() * 9000)}`,
        display_name: displayName || username,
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

export async function loadPeople(token: string, ids: string[]) {
  const people: GoAccount[] = [];
  for (let start = 0; start < ids.length; start += 100) {
    const params = new URLSearchParams(ids.slice(start, start + 100).map((id) => ["user_id", id]));
    people.push(...await request<GoAccount[]>(token, `${accountApiBase()}/api/v1/account/people?${params}`, {}, []));
  }
  return people;
}
