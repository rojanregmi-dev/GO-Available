import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { listMessages, PAGE_SIZE, sendChatItem, type Message } from "../lib/messaging";

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Please try again.";
}

function messageOrder(a: Message, b: Message) {
  const left = a.created_at.replace(/Z$/, "");
  const right = b.created_at.replace(/Z$/, "");
  return left < right ? -1 : left > right ? 1 : a.id.localeCompare(b.id);
}

export function Chat({ token, userId, chat, peerName, senderNames, blocked, busy, onBlock, onBack }:
  { token: string; userId: string; chat: { id: string }; peerName: string; senderNames?: Record<string, string>; blocked?: boolean; busy?: boolean; onBlock?: () => void; onBack: () => void }) {
  const sender = (id: string) => id === userId ? "You" : senderNames ? senderNames[id] || "Guest" : peerName;
  const [messages, setMessages] = useState<Message[]>([]);
  const [canLoadOlder, setCanLoadOlder] = useState(false);
  const [initialLoad, setInitialLoad] = useState(true);
  const [plan, setPlan] = useState(false);
  const [sending, setSending] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [error, setError] = useState("");
  const latest = useRef<string | null>(null);
  const retry = useRef<{ content: string; key: string } | null>(null);
  const lifetime = useRef<AbortController | null>(null);

  const merge = useCallback((items: Message[]) => {
    setMessages((previous) => [...new Map([...previous, ...items].map((item) => [item.id, item])).values()]
      .sort(messageOrder));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller;
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      try {
        const page = await listMessages(token, chat.id, controller.signal);
        if (controller.signal.aborted) return;
        const firstLoad = latest.current === null;
        const unseen = latest.current;
        let older = page;
        const pending = [...page];
        // If more than one page arrived, close the gap before advancing the cursor.
        while (unseen && older.length === PAGE_SIZE && !older.some((item) => item.id === unseen)) {
          older = await listMessages(token, chat.id, controller.signal, older[older.length - 1].id);
          pending.push(...older);
        }
        if (controller.signal.aborted) return;
        merge(pending);
        if (firstLoad) setCanLoadOlder(page.length === PAGE_SIZE);
        latest.current = page[0]?.id ?? null;
        setInitialLoad(false);
      } catch (cause) {
        if (!controller.signal.aborted) { setError(errorText(cause)); setInitialLoad(false); }
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(() => void update(), 4000);
      }
    }
    void update();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [token, chat.id, merge]);

  async function loadOlder() {
    const before = messages[0]?.id;
    const controller = lifetime.current;
    if (!before || !controller || loadingOlder) return;
    setLoadingOlder(true);
    try {
      const page = await listMessages(token, chat.id, controller.signal, before);
      merge(page);
      setCanLoadOlder(page.length === PAGE_SIZE);
    } catch (cause) {
      if (!controller.signal.aborted) setError(errorText(cause));
    } finally { setLoadingOlder(false); }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending || blocked) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const body = String(data.get(plan ? "title" : "body") ?? "").trim();
    if (!body) { setError(plan ? "Enter a plan title." : "Enter a message."); return; }
    const date = String(data.get("planned_at") ?? "");
    const payload = plan ? {
      title: body,
      place: String(data.get("place") ?? "").trim() || null,
      planned_at: date ? new Date(date).toISOString() : null,
    } : { body };
    const kind = plan ? "plans" : "messages";
    const content = JSON.stringify([kind, payload]);
    if (retry.current?.content !== content) retry.current = { content, key: crypto.randomUUID() };
    setSending(true);
    setError("");
    try {
      merge([await sendChatItem(token, chat.id, kind, { ...payload, client_message_id: retry.current.key })]);
      retry.current = null;
      form.reset();
      setPlan(false);
    } catch (cause) { setError(errorText(cause)); }
    finally { setSending(false); }
  }

  return (
    <div className="message-chat">
      <div className="message-section-heading">
        <button className="message-secondary" type="button" onClick={onBack}>Back</button>
        <h2>{peerName}</h2>
        {onBlock && <button className="message-secondary" type="button" disabled={busy || sending} onClick={onBlock}>{blocked ? "Unblock" : "Block"}</button>}
      </div>
      <div className="message-history" aria-label="Chat history">
        {canLoadOlder && <button type="button" className="message-secondary" disabled={loadingOlder} onClick={() => void loadOlder()}>Load earlier</button>}
        {initialLoad && <p>Loading messages…</p>}
        {!initialLoad && messages.length === 0 && <p>Start the conversation.</p>}
        {messages.map((item) => <article key={item.id} className={`message-bubble ${item.sender_user_id === userId ? "message-mine" : ""}`}>
          {item.kind === "PLAN_CARD" ? <>
            <small>Plan · {sender(item.sender_user_id)}</small>
            <strong>{item.payload.title}</strong>
            {item.payload.planned_at && <span>{new Date(item.payload.planned_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</span>}
            {item.payload.place && <span>{item.payload.place}</span>}
          </> : <><small>{sender(item.sender_user_id)}</small><span>{item.body}</span></>}
        </article>)}
      </div>
      {error && <p role="alert" className="message-error">{error}</p>}
      {blocked ? <p>You blocked this member.</p> : <>
        <button type="button" className="message-secondary" disabled={sending} onClick={() => setPlan((value) => !value)}>{plan ? "Write a message" : "Make a plan"}</button>
        <form className="message-composer" key={String(plan)} onSubmit={submit}>
          {plan ? <>
            <label>Plan title<input name="title" required maxLength={200} /></label>
            <label>When <input type="datetime-local" name="planned_at" /></label>
            <label>Where <input name="place" maxLength={200} /></label>
          </> : <label>Message <textarea name="body" required maxLength={6000} rows={2} /></label>}
          <button disabled={sending || busy}>{sending ? "Sending…" : plan ? "Share plan" : "Send"}</button>
        </form>
      </>}
    </div>
  );
}
