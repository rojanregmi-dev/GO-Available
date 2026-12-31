import { request } from "./http";

export type Relationship = {
  id: string;
  peer_user_id: string;
  status: "NONE" | "PENDING" | "ACCEPTED" | "DECLINED";
  incoming: boolean;
  blocked_by_you: boolean;
};

export type CommunityMember = {
  user_id: string;
  joined_at: string;
};

export type Community = {
  id: string;
  name: string;
  owner_user_id: string;
  member_count: number;
  created_at: string;
  members?: CommunityMember[];
};

const social = (import.meta.env.VITE_SOCIAL_API_URL?.trim() || "/social-api").replace(/\/$/, "") + "/api/v1/social";
const relationships = social + "/relationships";
const communities = social + "/communities";

export const listRelationships = (token: string) => request<Relationship[]>(token, relationships);
export const askToConnect = (token: string, peer: string) =>
  request<Relationship>(token, relationships, { method: "POST", body: JSON.stringify({ peer_user_id: peer }) });
export const decideFriendship = (token: string, id: string, accept: boolean) =>
  request<Relationship>(token, `${relationships}/${id}/decision`, { method: "POST", body: JSON.stringify({ accept }) });
export const setBlocked = (token: string, peer: string, blocked: boolean) =>
  request<void>(token, `${social}/blocks/${peer}`, { method: blocked ? "PUT" : "DELETE" });
export const listCommunities = (token: string) => request<Community[]>(token, communities);
export const createCommunity = (token: string, name: string) =>
  request<Community>(token, communities, { method: "POST", body: JSON.stringify({ name }) });
export const getCommunity = (token: string, id: string) => request<Community>(token, `${communities}/${id}`);
export const addCommunityMember = (token: string, id: string, peer: string) =>
  request<Community>(token, `${communities}/${id}/members`, {
    method: "POST",
    body: JSON.stringify({ peer_user_id: peer }),
  });
export const leaveCommunity = (token: string, id: string) =>
  request<void>(token, `${communities}/${id}/leave`, { method: "POST" });
