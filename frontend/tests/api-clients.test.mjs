import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createServer } from "vite";

// Load the real TypeScript clients with Vite's import.meta.env handling.
// No HTTP listener, local .env files or live accounts are needed.
const vite = await createServer({
  configFile: false,
  envFile: false,
  server: { middlewareMode: true, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true },
  define: {
    "import.meta.env.VITE_ACCOUNT_API_URL": '""',
    "import.meta.env.VITE_DISCOVERY_API_URL": '""',
    "import.meta.env.VITE_SOCIAL_API_URL": '""',
    "import.meta.env.VITE_MESSAGING_API_URL": '""',
  },
});
after(() => vite.close());
const account = await vite.ssrLoadModule("/src/lib/account.ts");
const social = await vite.ssrLoadModule("/src/lib/social.ts");
const messaging = await vite.ssrLoadModule("/src/lib/messaging.ts");
const parties = await vite.ssrLoadModule("/src/lib/parties.ts");
const discovery = await vite.ssrLoadModule("/src/lib/discovery.ts");
const notifications = await vite.ssrLoadModule("/src/lib/notifications.ts");

function mockRequests(t, respond) {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    const { method = "GET", body } = options;
    const headers = new Headers(options.headers);
    assert.equal(headers.get("Authorization"), "Bearer test");
    if (typeof body === "string") assert.equal(headers.get("Content-Type"), "application/json");
    calls.push({
      url,
      method,
      headers,
      data: typeof body === "string" ? JSON.parse(body) : body,
    });
    return respond();
  });
  return calls;
}

test("Account batches profile lookups in groups of at most 100", async (t) => {
  const calls = mockRequests(t, () => Response.json([{ username: "alice" }]));
  const ids = Array.from({ length: 101 }, (_, index) => String(index));
  const people = await account.loadPeople("test", ids);
  assert.equal(people.length, 2);
  assert.equal(calls.length, 2);
  const urls = calls.map(({ url }) => new URL(url, "https://example.invalid"));
  assert.equal(urls[0].pathname, "/account-api/api/v1/account/people");
  assert.deepEqual(urls[0].searchParams.getAll("user_id"), ids.slice(0, 100));
  assert.deepEqual(urls[1].searchParams.getAll("user_id"), ids.slice(100));
});

test("only people lookups translate a missing record to an empty list", async (t) => {
  mockRequests(t, () => Response.json({ detail: "Missing" }, { status: 404 }));
  assert.deepEqual(await account.findPerson("test", "nobody"), []);
  await assert.rejects(messaging.openConversation("test", "peer"), /Missing/);
});

test("Social owns named community groups", async (t) => {
  const calls = mockRequests(t, () => Response.json({ id: "group", name: "Saturday crew" }));
  await social.createCommunity("test", "Saturday crew");
  await social.addCommunityMember("test", "group", "peer");
  await social.leaveCommunity("test", "group");
  assert.deepEqual(calls.map(({ method, url }) => [method, url]), [
    ["POST", "/social-api/api/v1/social/communities"],
    ["POST", "/social-api/api/v1/social/communities/group/members"],
    ["POST", "/social-api/api/v1/social/communities/group/leave"],
  ]);
  assert.deepEqual(calls[0].data, { name: "Saturday crew" });
  assert.deepEqual(calls[1].data, { peer_user_id: "peer" });
});

test("Social owns friendship decisions and blocks, including empty responses", async (t) => {
  const calls = mockRequests(t, () => new Response(null, { status: 204 }));
  await social.decideFriendship("test", "request", true);
  assert.equal(await social.setBlocked("test", "peer", true), undefined);
  await social.setBlocked("test", "peer", false);
  assert.deepEqual(calls.map(({ method, url }) => [method, url]), [
    ["POST", "/social-api/api/v1/social/relationships/request/decision"],
    ["PUT", "/social-api/api/v1/social/blocks/peer"],
    ["DELETE", "/social-api/api/v1/social/blocks/peer"],
  ]);
  assert.deepEqual(calls[0].data, { accept: true });
});

test("signed-in Discovery requests preserve post retries and identify the feed viewer", async (t) => {
  const calls = mockRequests(t, () => Response.json({ id: "game" }));
  const key = "e82c4105-ba4d-44d0-b757-f87a6f58740c";
  const body = { user_id: "host", title: "Basketball", mode: "ACTIVITY", capacity: 7 };
  for (let i = 0; i < 2; i++) {
    const saved = await discovery.createDiscoveryListing({ token: "test" }, body, key);
    assert.equal(saved.id, "game");
    assert.equal(calls[i].headers.get("Idempotency-Key"), key);
    assert.deepEqual(calls[i].data, { ...body, filled_count: 0 });
  }
  await discovery.fetchDiscoveryFeed({
    token: "test", mode: "ALL", period: "NOW", query: "", signal: new AbortController().signal,
  });
  assert.equal(calls[2].method, "GET");
  assert.equal(calls[2].url.split("?")[0], "/discovery-api/api/v1/discovery/feed");
  assert.equal(calls[2].headers.has("Idempotency-Key"), false);
});

test("party requests go to Discovery and chat goes to Messaging", async (t) => {
  const calls = mockRequests(t, () => Response.json({ id: "result" }));
  await parties.requestToJoin("test", "listing");
  await parties.openPartyChat("test", "listing");
  await messaging.openConversation("test", "peer");
  await messaging.openCommunityChat("test", "crew");
  assert.deepEqual(calls.map(({ url }) => url), [
    "/discovery-api/api/v1/discovery/listings/listing/join-requests",
    "/messaging-api/api/v1/messaging/parties/listing/conversation",
    "/messaging-api/api/v1/messaging/conversations",
    "/messaging-api/api/v1/messaging/communities/crew/conversation",
  ]);
  assert.deepEqual(calls[2].data, { peer_user_id: "peer" });
});

test("Account profile updates and calendar writes stay on Account", async (t) => {
  const calls = mockRequests(t, () => Response.json({ id: "entry", display_name: "New Name" }));
  await account.updateAccount("test", { display_name: "New Name" });
  await account.createCalendarEntry("test", {
    title: "Clinic",
    kind: "MEETING",
    starts_at: "2026-12-31T15:00:00.000Z",
  });
  assert.deepEqual(calls.map(({ method, url }) => [method, url]), [
    ["PATCH", "/account-api/api/v1/account/me"],
    ["POST", "/account-api/api/v1/account/calendar"],
  ]);
});

test("an Account outage is not reported as a Messaging error", async (t) => {
  mockRequests(t, () => new Response(null, { status: 503 }));
  await assert.rejects(account.findPerson("test", "alice"), /This service is temporarily unavailable/);
});

test("offline catch-up acknowledges exact IDs from every page, in order", async (t) => {
  const rows = Array.from({length: 51}, (_, index) => ({id: String(index)}));
  const replies = [Response.json(rows.slice(0,50)),new Response(null,{status:204}),
    Response.json(rows.slice(50)),new Response(null,{status:204})];
  const calls = mockRequests(t, () => replies.shift());
  await messaging.catchUp("test", {id:"group",pending:51}, new AbortController().signal);
  assert.deepEqual(calls.map(({method})=>method),["GET","POST","GET","POST"]);
  assert.deepEqual(calls[1].data.message_ids,rows.slice(0,50).map(row=>row.id));
  assert.deepEqual(calls[3].data,{state:"delivered",message_ids:["50"]});
});

test("Social owns the notification inbox and new kinds keep a fallback label", async (t) => {
  const calls = mockRequests(t, () => Response.json({ unread: 0, items: [] }));
  await notifications.listNotifications("test");
  await notifications.markAllNotificationsRead("test");
  assert.deepEqual(calls.map(({ method, url }) => [method, url]), [
    ["GET", "/social-api/api/v1/social/notifications"],
    ["POST", "/social-api/api/v1/social/notifications/read-all"],
  ]);
  assert.equal(notifications.noticeCopy({ kind: "COMMUNITY_INVITE", payload: { title: "Saturday crew" } }).title, "Saturday crew");
  assert.deepEqual(
    notifications.noticeTarget({
      kind: "JOIN_APPROVED",
      subject_id: "party",
      actor_user_id: "host",
      payload: { listing_id: "party" },
    }),
    { tab: "inbox", parties: true, partyId: "party" },
  );
  assert.deepEqual(
    notifications.noticeTarget({
      kind: "FRIEND_REQUEST",
      subject_id: "rel",
      actor_user_id: "alex",
      payload: { peer_user_id: "alex" },
    }),
    { tab: "communities", peerId: "alex" },
  );
  assert.deepEqual(
    notifications.noticeTarget({
      kind: "COMMUNITY_ADDED",
      subject_id: "crew",
      actor_user_id: "alex",
      payload: { title: "Saturday crew" },
    }),
    { tab: "communities", communityId: "crew" },
  );
  assert.deepEqual(
    notifications.noticeTarget({
      kind: "MESSAGE",
      subject_id: "chat",
      actor_user_id: "alex",
      payload: { community_id: "crew", conversation_id: "chat" },
    }),
    { tab: "communities", communityId: "crew" },
  );
});

test("inbox previews distinguish a system event from a message", () => {
  assert.equal(messaging.preview({kind:"JOIN",sender_user_id:"a"},"b","Alex"), "Alex joined the group");
  assert.equal(messaging.preview({kind:"TEXT",body:"Hello",sender_user_id:"a"},"a"),"You: Hello");
});
