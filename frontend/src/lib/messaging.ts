import { request } from "./http";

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

export const messagingApiBase = (import.meta.env.VITE_MESSAGING_API_URL?.trim() || "/messaging-api").replace(/\/$/, "") + "/api/v1/messaging";
const conversations = messagingApiBase + "/conversations";

export const listConversations = (token: string) => request<Conversation[]>(token, conversations);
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
