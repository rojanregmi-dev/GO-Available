import { request } from "./http";

export type NoticePayload = {
  title?: string;
  place?: string;
  preview?: string;
  listing_id?: string;
  community_id?: string;
  conversation_id?: string;
  peer_user_id?: string;
};

export type Notice = {
  id: string;
  actor_user_id: string | null;
  kind: string;
  subject_id: string | null;
  payload: NoticePayload;
  read_at: string | null;
  created_at: string;
};

export type NoticeInbox = { unread: number; items: Notice[] };

export type NoticeTarget =
  | { tab: "inbox"; parties?: boolean; partyId?: string; peerId?: string; conversationId?: string }
  | { tab: "communities"; peerId?: string; communityId?: string }
  | { tab: "go" };

const social =
  (import.meta.env.VITE_SOCIAL_API_URL?.trim() || "/social-api").replace(/\/$/, "") + "/api/v1/social";
const notices = social + "/notifications";

export const listNotifications = (token: string) => request<NoticeInbox>(token, notices);
export const markNotificationRead = (token: string, id: string) =>
  request<Notice>(token, `${notices}/${id}/read`, { method: "POST" });
export const markAllNotificationsRead = (token: string) =>
  request<void>(token, `${notices}/read-all`, { method: "POST" });

type Copy = { title: string; body: (notice: Notice, actor: string) => string };

// Add a new kind here when another service starts writing that update.
const COPY: Record<string, Copy> = {
  FRIEND_REQUEST: {
    title: "Friend request",
    body: (_notice, actor) => `${actor} sent you a friend request.`,
  },
  FRIEND_ACCEPTED: {
    title: "Friend request accepted",
    body: (_notice, actor) => `${actor} accepted your friend request.`,
  },
  FRIEND_DECLINED: {
    title: "Friend request declined",
    body: (_notice, actor) => `${actor} declined your friend request.`,
  },
  COMMUNITY_ADDED: {
    title: "Added to a group",
    body: (notice, actor) => `${actor} added you to ${notice.payload.title || "a group"}.`,
  },
  JOIN_REQUEST: {
    title: "Join request",
    body: (notice, actor) => `${actor} asked to join ${plan(notice)}.`,
  },
  JOIN_WAITLIST: {
    title: "Waitlist request",
    body: (notice, actor) => `${actor} joined the waitlist for ${plan(notice)}.`,
  },
  JOIN_WAITLISTED: {
    title: "You are waitlisted",
    body: (notice) => `${plan(notice)} is full. You are on the waitlist.`,
  },
  JOIN_APPROVED: {
    title: "Request approved",
    body: (notice) => `You were approved for ${plan(notice)}.`,
  },
  JOIN_DECLINED: {
    title: "Request declined",
    body: (notice) => `Your request for ${plan(notice)} was declined.`,
  },
  PARTY_LEFT: {
    title: "Guest left",
    body: (notice, actor) => `${actor} left ${plan(notice)}.`,
  },
  PARTY_CLOSED: {
    title: "Plan closed",
    body: (notice) => `${plan(notice)} was closed.`,
  },
  MESSAGE: {
    title: "New message",
    body: (notice, actor) => notice.payload.preview || `${actor} sent a message.`,
  },
  PLAN: {
    title: "New plan",
    body: (notice, actor) =>
      notice.payload.title
        ? `${actor} suggested ${notice.payload.title}.`
        : `${actor} shared a plan.`,
  },
};

function plan(notice: Notice) {
  return notice.payload.title || "a plan";
}

export function noticeCopy(notice: Notice, actor = "Someone") {
  const known = COPY[notice.kind];
  if (known) return { title: known.title, body: known.body(notice, actor) };
  return {
    title: notice.payload.title || "New update",
    body: notice.payload.preview || "Open this update to see what changed.",
  };
}

export function noticeTarget(notice: Notice): NoticeTarget {
  const listingId = notice.payload.listing_id || (notice.kind.startsWith("JOIN_") || notice.kind.startsWith("PARTY_")
    ? notice.subject_id || undefined
    : undefined);
  if (notice.kind.startsWith("FRIEND_")) {
    return { tab: "communities", peerId: notice.payload.peer_user_id || notice.actor_user_id || undefined };
  }
  if (notice.kind === "COMMUNITY_ADDED") {
    return { tab: "communities", communityId: notice.subject_id || undefined };
  }
  if (notice.payload.community_id) {
    return { tab: "communities", communityId: notice.payload.community_id };
  }
  if (listingId) return { tab: "inbox", parties: true, partyId: listingId };
  if (notice.payload.conversation_id || notice.kind === "MESSAGE" || notice.kind === "PLAN") {
    return {
      tab: "inbox",
      conversationId: notice.payload.conversation_id || notice.subject_id || undefined,
      peerId: notice.actor_user_id || undefined,
    };
  }
  return { tab: "inbox" };
}
