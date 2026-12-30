import { useContext, useEffect, useRef, useState } from "react";
import { confirmMessages, threadStatus, type Message, type ThreadStatus } from "../lib/messaging";
import { LiveInbox } from "./useLiveInbox";

export function useChatStatus(token: string, thread: string, user: string, messages: Message[]) {
  const { listen, refresh } = useContext(LiveInbox);
  const history = useRef<HTMLDivElement>(null);
  const read = useRef(new Set<string>());
  const [status, setStatus] = useState<ThreadStatus>({ online: null, receipts: [] });
  const sent = messages
    .filter((m) => m.sender_user_id === user && m.kind !== "JOIN")
    .map((m) => m.id)
    .join(",");

  useEffect(() => {
    const controller = new AbortController();
    let timer: number,
      version = 0;
    async function update() {
      const current = ++version;
      try {
        const next = await threadStatus(token, thread, sent ? sent.split(",") : [], controller.signal);
        if (!controller.signal.aborted && current === version) setStatus(next);
      } catch {
        if (!controller.signal.aborted && current === version) setStatus((s) => ({ ...s, online: null }));
      }
    }
    const remove = listen((event) => {
      if (
        event.type === "ready" ||
        event.type === "party" ||
        (event.type === "receipt" && event.conversation_id === thread)
      ) {
        window.clearTimeout(timer);
        timer = window.setTimeout(update, 120);
      }
    });
    void update();
    const poll = window.setInterval(update, 8000);
    return () => {
      controller.abort();
      remove();
      window.clearInterval(poll);
      window.clearTimeout(timer);
    };
  }, [listen, thread, sent, token]);

  // A background tab, off-screen bubble or inbox preview must not mark a message read.
  useEffect(() => {
    if (!history.current) return;
    const visible = new Set<string>();
    let timer: number,
      active = true;
    async function confirm() {
      if (!active || document.visibilityState !== "visible" || !document.hasFocus()) return;
      const ids = [...visible].filter((key) => !read.current.has(key)).slice(0, 100);
      if (!ids.length) return;
      ids.forEach((id) => read.current.add(id));
      try {
        await confirmMessages(token, thread, ids, "read");
        refresh();
      } catch {
        ids.forEach((id) => read.current.delete(id));
      }
    }
    function schedule() {
      window.clearTimeout(timer);
      timer = window.setTimeout(confirm, 250);
    }
    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        const id = (entry.target as HTMLElement).dataset.incoming!;
        if (entry.isIntersecting && entry.intersectionRect.height > 0) visible.add(id);
        else visible.delete(id);
      }
      schedule();
    });
    history.current.querySelectorAll("[data-incoming]").forEach((node) => observer.observe(node));
    window.addEventListener("focus", schedule);
    document.addEventListener("visibilitychange", schedule);
    const retry = window.setInterval(confirm, 5000);
    return () => {
      active = false;
      observer.disconnect();
      window.clearTimeout(timer);
      window.clearInterval(retry);
      window.removeEventListener("focus", schedule);
      document.removeEventListener("visibilitychange", schedule);
    };
  }, [messages, refresh, thread, token]);

  return { history, status };
}
