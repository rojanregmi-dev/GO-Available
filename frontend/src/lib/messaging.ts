import { request } from "./http";

export type Conversation = {
  id: string;
  first_user_id: string;
  second_user_id: string;
};

type MessageFields = { id: string; sender_user_id: string; body: string; created_at: string };
export type Message = MessageFields &
  (
    | { kind: "TEXT" | "JOIN"; payload: null }
    | { kind: "PLAN_CARD"; payload: { title: string; place: string | null; planned_at: string | null } }
  );

export const messagingApiBase =
  (import.meta.env.VITE_MESSAGING_API_URL?.trim() || "/messaging-api").replace(/\/$/, "") +
  "/api/v1/messaging";
const conversations = messagingApiBase + "/conversations";

export const listConversations = (token: string) => request<Conversation[]>(token, conversations);
export const openConversation = (token: string, peer: string) =>
  request<Conversation>(token, conversations, {
    method: "POST",
    body: JSON.stringify({ peer_user_id: peer }),
  });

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

export type ThreadSummary = {
  id: string;
  listing_id: string | null;
  community_id: string | null;
  last_message: Message | null;
  unread: number;
  pending: number;
};

export type CommunityChat = {
  id: string;
  community_id: string;
  name: string;
  member_ids: string[];
};

export const openCommunityChat = (token: string, communityId: string) =>
  request<CommunityChat>(token, `${messagingApiBase}/communities/${communityId}/conversation`, {
    method: "POST",
  });
export type Receipt = {
  user_id: string;
  message_id: string;
  delivered_at: string;
  read_at: string | null;
};
export type ThreadStatus = { online: string[] | null; receipts: Receipt[] };
export type Inbox = {
  parties_available: boolean;
  communities_available: boolean;
  threads: ThreadSummary[];
};

export function fetchInbox(token: string, signal: AbortSignal) {
  return request<Inbox>(token, messagingApiBase + "/inbox", { signal });
}

export function confirmMessages(token: string, id: string, ids: string[], state: "delivered" | "read") {
  return request<void>(token, conversations + "/" + id + "/receipts", {
    method: "POST",
    body: JSON.stringify({ message_ids: ids, state }),
  });
}

// Only acknowledge the exact messages returned to this client. A later page cannot hide a gap.
export async function catchUp(token: string, thread: ThreadSummary, signal: AbortSignal) {
  for (let remaining = thread.pending; remaining > 0 && !signal.aborted;) {
    const page = await request<Message[]>(token, conversations + "/" + thread.id + "/pending", { signal });
    if (!page.length || signal.aborted) return;
    await confirmMessages(
      token,
      thread.id,
      page.map((message) => message.id),
      "delivered",
    );
    remaining -= page.length;
  }
}

export async function threadStatus(token: string, id: string, sent: string[], signal: AbortSignal) {
  const status: ThreadStatus = { online: null, receipts: [] };
  for (let offset = 0; offset < Math.max(1, sent.length); offset += 80) {
    const params = new URLSearchParams(sent.slice(offset, offset + 80).map((key) => ["message_id", key]));
    const chunk = await request<ThreadStatus>(token, conversations + "/" + id + "/receipts?" + params, {
      signal,
    });
    status.online = chunk.online;
    status.receipts.push(...chunk.receipts);
  }
  return status;
}

export function preview(item: Message | null | undefined, userId: string, name?: string) {
  if (!item) return "";
  const author = item.sender_user_id === userId ? "You" : name;
  if (item.kind === "JOIN") return (author || "A guest") + " joined the group";
  return (author ? author + ": " : "") + (item.kind === "PLAN_CARD" ? "Plan · " : "") + item.body;
}
