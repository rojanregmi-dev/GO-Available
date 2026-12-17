import { discoveryApiBase } from "./discovery";
import { request } from "./http";
import { messagingApiBase } from "./messaging";

export type PartyRole = "HOST" | "PENDING" | "WAITLISTED" | "ACCEPTED" | "DECLINED";
export type Party = {
  id: string;
  title: string;
  place: string;
  starts_at: string;
  role: PartyRole;
  spots_left: number;
  chat_open: boolean;
  request_id: string | null;
  active: boolean;
};
export type PartyChat = {
  id: string;
  party: Pick<Party, "id" | "title" | "place" | "starts_at"> & { member_ids: string[] };
};
export type JoinRequest = { id: string; user_id: string; status: Exclude<PartyRole, "HOST"> };

const discovery = () => discoveryApiBase() + "/api/v1/discovery";
const joins = (id: string) => `${discovery()}/listings/${id}/join-requests`;
export const listParties = (token: string) => request<Party[]>(token, discovery() + "/parties");
export const requestToJoin = (token: string, id: string) =>
  request<JoinRequest>(token, joins(id), { method: "POST" });
export const listJoinRequests = (token: string, id: string) =>
  request<JoinRequest[]>(token, joins(id));
export const decideJoin = (token: string, id: string, requestId: string, accept: boolean) =>
  request<JoinRequest>(token, `${joins(id)}/${requestId}/decision`, {
    method: "POST", body: JSON.stringify({ accept }),
  });
export const openPartyChat = (token: string, id: string) =>
  request<PartyChat>(token, `${messagingApiBase}/parties/${id}/conversation`, { method: "POST" });
export const getParty = (token: string, id: string) =>
  request<PartyChat["party"]>(token, `${discovery()}/listings/${id}/party`);

export const leaveParty = (token: string, id: string, requestId: string) =>
  request<void>(token, joins(id) + "/" + requestId, { method: "DELETE" });
