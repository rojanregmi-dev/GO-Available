import { createContext, useCallback, useEffect, useRef, useState } from "react";
import { catchUp, fetchInbox, messagingApiBase, type Message, type ThreadSummary } from "../lib/messaging";

type Event = {
  type: "message" | "receipt" | "party" | "notification" | "ready" | "pong" | "refreshed";
  conversation_id?: string;
  message?: Message;
};
type Listener = (event: Event) => void;
type Live = {
  connected: boolean;
  threads: ThreadSummary[];
  partiesAvailable: boolean;
  communitiesAvailable: boolean;
  partyRevision: number;
  refresh: () => void;
  listen: (callback: Listener) => () => void;
};

export const LiveInbox = createContext<Live>({
  connected: false,
  threads: [],
  partiesAvailable: true,
  communitiesAvailable: true,
  partyRevision: 0,
  refresh: () => {},
  listen: () => () => {},
});

export function useLiveInbox(token: string | null, userId?: string): Live {
  const [connected, setConnected] = useState(false);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [partiesAvailable, setPartiesAvailable] = useState(true);
  const [communitiesAvailable, setCommunitiesAvailable] = useState(true);
  const [partyRevision, setPartyRevision] = useState(0);
  const listeners = useRef(new Set<Listener>());
  const listen = useCallback((fn: Listener) => {
    listeners.current.add(fn);
    return () => {
      listeners.current.delete(fn);
    };
  }, []);
  const trigger = useRef(() => {});
  const refresh = useCallback(() => trigger.current(), []);
  const currentToken = useRef(token);
  const socketRef = useRef<WebSocket | null>(null);
  const authenticated = Boolean(token);
  useEffect(() => {
    currentToken.current = token;
    const ws = socketRef.current;
    if (token && ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "refresh", token }));
      refresh();
    }
  }, [token, refresh]);

  useEffect(() => {
    if (!authenticated || !userId) {
      setThreads([]);
      setPartiesAvailable(true);
      setCommunitiesAvailable(true);
      setConnected(false);
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    let socket: WebSocket | undefined;
    let timer: number, retry: number, heartbeat: number;
    let live = false,
      syncing = false,
      dirty = false;
    let retryMs = 1000;

    // Coalesce bursts. Periodic reconciliation also covers a dropped Redis notification.
    function schedule(delay = 100) {
      if (signal.aborted) return;
      if (syncing) {
        dirty = true;
        return;
      }
      window.clearTimeout(timer);
      timer = window.setTimeout(sync, delay);
    }
    async function sync() {
      const auth = currentToken.current;
      if (!auth || signal.aborted) return;
      syncing = true;
      try {
        const data = await fetchInbox(auth, signal);
        if (signal.aborted) return;
        setThreads(data.threads);
        setPartiesAvailable(data.parties_available);
        setCommunitiesAvailable(data.communities_available !== false);
        for (const thread of data.threads) {
          if (signal.aborted) return;
          if (thread.pending) await catchUp(auth, thread, signal).catch(() => {});
        }
      } catch {
        // A failed fetch never advances a receipt. Retry on reconnect or the next tick.
      } finally {
        syncing = false;
        schedule(dirty ? 100 : live ? 30000 : 5000);
        dirty = false;
      }
    }

    function connect() {
      if (signal.aborted || typeof WebSocket === "undefined") return;
      const url = new URL(messagingApiBase + "/live", window.location.origin);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(url);
      socket = ws;
      socketRef.current = ws;
      let lastReply = Date.now();
      ws.onopen = () => {
        if (signal.aborted) return ws.close();
        // Keep credentials out of proxy access logs.
        ws.send(JSON.stringify({ token: currentToken.current }));
        heartbeat = window.setInterval(() => {
          if (Date.now() - lastReply > 45000) ws.close();
          else if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
        }, 20000);
      };
      ws.onmessage = ({ data }) => {
        if (signal.aborted) return;
        const event = JSON.parse(data) as Event;
        lastReply = Date.now();
        if (event.type === "pong" || event.type === "refreshed") return;
        if (event.type === "ready") {
          live = true;
          setConnected(true);
          retryMs = 1000;
        }
        if (event.type === "ready" || event.type === "party") setPartyRevision((n) => n + 1);
        listeners.current.forEach((fn) => fn(event));
        schedule();
      };
      ws.onclose = () => {
        window.clearInterval(heartbeat);
        if (signal.aborted) return;
        if (live) schedule();
        live = false;
        setConnected(false);
        retry = window.setTimeout(connect, retryMs);
        retryMs = Math.min(30000, retryMs * 2);
      };
    }

    trigger.current = () => schedule();
    const resume = () => {
      schedule(0);
      if (socket && socket.readyState === WebSocket.CLOSED) {
        window.clearTimeout(retry);
        connect();
      }
    };
    window.addEventListener("online", resume);
    window.addEventListener("focus", resume);
    schedule(0);
    connect();
    return () => {
      controller.abort();
      window.removeEventListener("online", resume);
      window.removeEventListener("focus", resume);
      window.clearTimeout(timer);
      window.clearTimeout(retry);
      window.clearInterval(heartbeat);
      socketRef.current = null;
      socket?.close();
    };
  }, [authenticated, userId]);
  return {
    connected,
    threads,
    partiesAvailable,
    communitiesAvailable,
    partyRevision,
    refresh,
    listen,
  };
}
