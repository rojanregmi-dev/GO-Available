import { accountApiBase, type GoAccount } from "./account";

export type Relationship = {
  id: string;
  peer_user_id: string;
  status: "NONE" | "PENDING" | "ACCEPTED" | "DECLINED";
  incoming: boolean;
  blocked_by_you: boolean;
};

export type Conversation = {
  id: string;
  first_user_id: string;
  second_user_id: string;
};

type MessageFields = { id: string; sender_user_id: string; body: string; created_at: string };
export type Message = MessageFields & (
  | { kind: "TEXT"; payload: null }
  | { kind: "PLAN_CARD"; payload: { title: string; place: string | null; planned_at: string | null } }
);

const social = (import.meta.env.VITE_SOCIAL_API_URL?.trim() || "/social-api").replace(/\/$/, "") + "/api/v1/social";
export const messagingApiBase = (import.meta.env.VITE_MESSAGING_API_URL?.trim() || "/messaging-api").replace(/\/$/, "") + "/api/v1/messaging";
const relationships = social + "/relationships";
const conversations = messagingApiBase + "/conversations";

export async function request<T>(token: string, url: string, options: RequestInit = {}, allowMissing = false): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (options.body) headers.set("Content-Type", "application/json");
  const response = await fetch(url, { ...options, headers });
  if (response.status === 404 && allowMissing) return [] as T;
  if (!response.ok) {
    const data = await response.json().catch(() => null) as { detail?: unknown } | null;
    if (response.status === 401) throw new Error("Your session expired. Please sign in again.");
    if (response.status === 503) throw new Error("Messaging is temporarily unavailable. Try again shortly.");
    throw new Error(typeof data?.detail === "string" ? data.detail : "That action could not be completed.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export function findPerson(token: string, username: string) {
  const params = new URLSearchParams({ username });
  return request<GoAccount[]>(token, `${accountApiBase()}/api/v1/account/people?${params}`, {}, true);
}

export async function loadPeople(token: string, ids: string[]) {
  const people: GoAccount[] = [];
  for (let start = 0; start < ids.length; start += 100) {
    const params = new URLSearchParams(ids.slice(start, start + 100).map((id) => ["user_id", id]));
    people.push(...await request<GoAccount[]>(token, `${accountApiBase()}/api/v1/account/people?${params}`, {}, true));
  }
  return people;
}

export const listRelationships = (token: string) => request<Relationship[]>(token, relationships);
export const listConversations = (token: string) => request<Conversation[]>(token, conversations);
export const askToConnect = (token: string, peer: string) =>
  request<Relationship>(token, relationships, { method: "POST", body: JSON.stringify({ peer_user_id: peer }) });
export const decideFriendship = (token: string, id: string, accept: boolean) =>
  request<Relationship>(token, `${relationships}/${id}/decision`, { method: "POST", body: JSON.stringify({ accept }) });
export const setBlocked = (token: string, peer: string, blocked: boolean) =>
  request<void>(token, `${social}/blocks/${peer}`, { method: blocked ? "PUT" : "DELETE" });
export const openConversation = (token: string, peer: string) =>
  request<Conversation>(token, conversations, { method: "POST", body: JSON.stringify({ peer_user_id: peer }) });

export const PAGE_SIZE = 50;

export function listMessages(token: string, id: string, signal: AbortSignal, before?: string) {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
  if (before) params.set("before", before);
  return request<Message[]>(token, `${conversations}/${id}/messages?${params}`, { signal });
}

export function sendChatItem(token: string, id: string, kind: "messages" | "plans", data: object) {
  return request<Message>(token, `${conversations}/${id}/${kind}`, {
    method: "POST",
    body: JSON.stringify(data),
  });
}
