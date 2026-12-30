export type Tab = "go" | "communities" | "available" | "inbox" | "profile" | "notifications";

export function BottomNavigation({ tab, setTab, unread = 0 }: { tab: Tab; unread?: number; setTab: (tab: Tab) => void }) {
  return (
    <nav className="tab-bar tab-bar-five" aria-label="Primary">
      <button
        type="button"
        className={`tab-bar-item ${tab === "go" ? "tab-bar-item-active" : ""}`}
        aria-current={tab === "go" ? "page" : undefined}
        onClick={() => setTab("go")}
      >
        <svg className="tab-svg" viewBox="0 0 24 24" aria-hidden="true">
          <path
            d="M4.5 10.8 12 4.5l7.5 6.3V20a1.2 1.2 0 0 1-1.2 1.2h-4.1v-5.1h-4.4v5.1H5.7A1.2 1.2 0 0 1 4.5 20z"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinejoin="round"
          />
        </svg>
        Home
      </button>
      <button
        type="button"
        className={`tab-bar-item ${tab === "communities" ? "tab-bar-item-active" : ""}`}
        aria-current={tab === "communities" ? "page" : undefined}
        onClick={() => setTab("communities")}
      >
        <svg className="tab-svg" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="8.2" cy="8.2" r="2.4" fill="none" stroke="currentColor" strokeWidth="1.9" />
          <circle cx="15.8" cy="8.2" r="2.4" fill="none" stroke="currentColor" strokeWidth="1.9" />
          <circle cx="12" cy="13.8" r="2.4" fill="none" stroke="currentColor" strokeWidth="1.9" />
          <path
            d="M3.8 18.6c.6-2 2.2-3.1 4.4-3.1M20.2 18.6c-.6-2-2.2-3.1-4.4-3.1M8.4 18.6c.5-1.5 1.8-2.4 3.6-2.4s3.1.9 3.6 2.4"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
          />
        </svg>
        Communities
      </button>
      <button
        type="button"
        className={`tab-bar-center ${tab === "available" ? "tab-bar-center-active" : ""}`}
        aria-label="Post"
        aria-current={tab === "available" ? "page" : undefined}
        onClick={() => setTab("available")}
      >
        <span className="tab-bar-plus" aria-hidden>
          +
        </span>
        <span className="tab-bar-center-label">Post</span>
      </button>
      <button
        type="button"
        className={`tab-bar-item ${tab === "inbox" ? "tab-bar-item-active" : ""}`}
        aria-current={tab === "inbox" ? "page" : undefined}
        onClick={() => setTab("inbox")}
      >
        <svg className="tab-svg" viewBox="0 0 24 24" aria-hidden="true">
          <path
            d="M5.2 6.5h13.6A1.7 1.7 0 0 1 20.5 8.2v8.1a1.7 1.7 0 0 1-1.7 1.7H9.1L5 20.4V8.2A1.7 1.7 0 0 1 5.2 6.5Z"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinejoin="round"
          />
        </svg>
        <span>Messages {unread > 0 && <b className="chat-count">{unread}</b>}</span>
      </button>
      <button
        type="button"
        className={`tab-bar-item ${tab === "profile" ? "tab-bar-item-active" : ""}`}
        aria-current={tab === "profile" ? "page" : undefined}
        onClick={() => setTab("profile")}
      >
        <svg className="tab-svg" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="8.2" r="3.1" fill="none" stroke="currentColor" strokeWidth="1.9" />
          <path
            d="M5.2 19.2c1.1-2.6 3.4-4 6.8-4s5.7 1.4 6.8 4"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
          />
        </svg>
        Profile
      </button>
    </nav>
  );
}
