import { useCallback, useEffect, useState } from "react";
import { listNotifications, type Notice } from "../lib/notifications";

type Live = {
  connected: boolean;
  listen: (callback: (event: { type: string }) => void) => () => void;
};

export function useNotifications(token: string | null, userId: string | undefined, live: Live) {
  const [items, setItems] = useState<Notice[]>([]);
  const [unread, setUnread] = useState(0);

  const refresh = useCallback(async () => {
    if (!token || !userId) {
      setItems([]);
      setUnread(0);
      return;
    }
    const inbox = await listNotifications(token);
    setItems(inbox.items);
    setUnread(inbox.unread);
  }, [token, userId]);

  useEffect(() => {
    if (!token || !userId) {
      setItems([]);
      setUnread(0);
      return;
    }
    let active = true;
    const load = () => {
      void refresh().catch(() => {
        if (active) {
          /* Keep the last inbox if a refresh fails. */
        }
      });
    };
    load();
    const timer = window.setInterval(load, live.connected ? 30000 : 8000);
    const stop = live.listen((event) => {
      if (event.type === "notification" || event.type === "message" || event.type === "party" || event.type === "ready") {
        load();
      }
    });
    window.addEventListener("focus", load);
    return () => {
      active = false;
      window.clearInterval(timer);
      stop();
      window.removeEventListener("focus", load);
    };
  }, [token, userId, live.connected, live.listen, refresh]);

  return { items, unread, refresh, setItems, setUnread };
}
