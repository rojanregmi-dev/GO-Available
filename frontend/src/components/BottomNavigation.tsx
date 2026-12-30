export type Tab = "go" | "communities" | "available" | "inbox" | "profile" | "notifications";

export function BottomNavigation({ tab, setTab, unread = 0 }: { tab: Tab; unread?: number; setTab: (tab: Tab) => void }) {
  return (
    <nav className="tab-bar tab-bar-five" aria-label="Primary">
      <div className="tab-bar-inner">
        <button
          type="button"
          className={`tab-bar-item ${tab === "go" ? "tab-bar-item-active" : ""}`}
          aria-current={tab === "go" ? "page" : undefined}
          onClick={() => setTab("go")}
        >
          <svg className="tab-svg" viewBox="0 0 24 24" aria-hidden="true">
            <path
              d="M3.5 10.5 12 3.8l8.5 6.7V19a1.8 1.8 0 0 1-1.8 1.8H14.5v-5.6a.8.8 0 0 0-.8-.8h-3.4a.8.8 0 0 0-.8.8v5.6H5.3A1.8 1.8 0 0 1 3.5 19Z"
              fill={tab === "go" ? "currentColor" : "none"}
              fillOpacity={tab === "go" ? "0.14" : "0"}
              stroke="currentColor"
              strokeWidth="1.85"
              strokeLinejoin="round"
            />
          </svg>
          <span>Home</span>
        </button>
        <button
          type="button"
          className={`tab-bar-item ${tab === "communities" ? "tab-bar-item-active" : ""}`}
          aria-current={tab === "communities" ? "page" : undefined}
          onClick={() => setTab("communities")}
        >
          <svg className="tab-svg" viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="9" cy="8" r="3" fill="none" stroke="currentColor" strokeWidth="1.85" />
            <path
              d="M3 19.2c.4-3 2.8-5.1 6-5.1s5.6 2.1 6 5.1"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.85"
              strokeLinecap="round"
            />
            <circle cx="16.8" cy="9.2" r="2.2" fill="none" stroke="currentColor" strokeWidth="1.85" />
            <path
              d="M17.2 14.3c2.2.4 3.6 2 3.8 4.4"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.85"
              strokeLinecap="round"
            />
          </svg>
          <span>Communities</span>
        </button>
        <button
          type="button"
          className={`tab-bar-center ${tab === "available" ? "tab-bar-center-active" : ""}`}
          aria-label="Post"
          aria-current={tab === "available" ? "page" : undefined}
          onClick={() => setTab("available")}
        >
          <span className="tab-bar-plus" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
              <path d="M12 5v14M5 12h14" />
            </svg>
          </span>
          <span className="tab-bar-center-label">Post</span>
        </button>
        <button
          type="button"
          className={`tab-bar-item ${tab === "inbox" ? "tab-bar-item-active" : ""}`}
          aria-current={tab === "inbox" ? "page" : undefined}
          onClick={() => setTab("inbox")}
        >
          <span className="tab-icon-wrap">
            <svg className="tab-svg" viewBox="0 0 24 24" aria-hidden="true">
              <path
                d="M4.5 6.8A2.3 2.3 0 0 1 6.8 4.5h10.4a2.3 2.3 0 0 1 2.3 2.3v7.9a2.3 2.3 0 0 1-2.3 2.3H9.3l-4.2 3.2c-.3.2-.6 0-.6-.3Z"
                fill={tab === "inbox" ? "currentColor" : "none"}
                fillOpacity={tab === "inbox" ? "0.14" : "0"}
                stroke="currentColor"
                strokeWidth="1.85"
                strokeLinejoin="round"
              />
            </svg>
            {unread > 0 && <b className="tab-unread-dot">{unread > 99 ? "99+" : unread}</b>}
          </span>
          <span>Messages</span>
        </button>
        <button
          type="button"
          className={`tab-bar-item ${tab === "profile" ? "tab-bar-item-active" : ""}`}
          aria-current={tab === "profile" ? "page" : undefined}
          onClick={() => setTab("profile")}
        >
          <svg className="tab-svg" viewBox="0 0 24 24" aria-hidden="true">
            <circle
              cx="12"
              cy="8"
              r="3.4"
              fill={tab === "profile" ? "currentColor" : "none"}
              fillOpacity={tab === "profile" ? "0.14" : "0"}
              stroke="currentColor"
              strokeWidth="1.85"
            />
            <path
              d="M5 19.6c.9-3.1 3.7-5 7-5s6.1 1.9 7 5"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.85"
              strokeLinecap="round"
            />
          </svg>
          <span>Profile</span>
        </button>
      </div>
    </nav>
  );
}
