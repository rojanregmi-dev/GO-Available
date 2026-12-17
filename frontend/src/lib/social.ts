import { request } from "./http";

export type Relationship = {
  id: string;
  peer_user_id: string;
  status: "NONE" | "PENDING" | "ACCEPTED" | "DECLINED";
  incoming: boolean;
  blocked_by_you: boolean;
};

const social = (import.meta.env.VITE_SOCIAL_API_URL?.trim() || "/social-api").replace(/\/$/, "") + "/api/v1/social";
const relationships = social + "/relationships";

export const listRelationships = (token: string) => request<Relationship[]>(token, relationships);
export const askToConnect = (token: string, peer: string) =>
  request<Relationship>(token, relationships, { method: "POST", body: JSON.stringify({ peer_user_id: peer }) });
export const decideFriendship = (token: string, id: string, accept: boolean) =>
  request<Relationship>(token, `${relationships}/${id}/decision`, { method: "POST", body: JSON.stringify({ accept }) });
export const setBlocked = (token: string, peer: string, blocked: boolean) =>
  request<void>(token, `${social}/blocks/${peer}`, { method: blocked ? "PUT" : "DELETE" });
