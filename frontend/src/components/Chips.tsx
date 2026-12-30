import { feedTabLabel, type FeedMode } from "../lib/labels";

export const FEED_MODE_ORDER: FeedMode[] = ["ALL", "EARN", "MEET", "ACTIVITY"];

interface FeedModeTabsProps {
  value: FeedMode;
  onChange: (mode: FeedMode) => void;
}

export function FeedModeTabs({ value, onChange }: FeedModeTabsProps) {
  return (
    <div className="chip-row chip-row-modes" role="tablist" aria-label="Category">
      {FEED_MODE_ORDER.map((mode) => (
        <button
          key={mode}
          type="button"
          role="tab"
          aria-selected={value === mode}
          data-mode={mode}
          className={`chip chip-mode ${value === mode ? "chip-active" : ""}`}
          onClick={() => onChange(mode)}
        >
          <svg
            className="category-icon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            {mode === "ALL" && (
              <>
                <rect x="3.5" y="3.5" width="7" height="7" rx="1.6" />
                <rect x="13.5" y="3.5" width="7" height="7" rx="1.6" />
                <rect x="3.5" y="13.5" width="7" height="7" rx="1.6" />
                <rect x="13.5" y="13.5" width="7" height="7" rx="1.6" />
              </>
            )}
            {mode === "EARN" && (
              <>
                <circle cx="12" cy="12" r="8.5" />
                <path d="M14.5 9.2c-.5-.8-1.4-1.2-2.5-1.2-1.5 0-2.5.8-2.5 1.9 0 1.2 1 1.6 2.6 2 1.6.4 2.6.9 2.6 2.1 0 1.2-1.1 2-2.7 2-1.2 0-2.2-.5-2.7-1.3M12 6.5v11" />
              </>
            )}
            {mode === "MEET" && (
              <>
                <circle cx="9" cy="8.5" r="3" />
                <path d="M3 19.5c.6-2.9 2.9-4.8 6-4.8s5.4 1.9 6 4.8" />
                <path d="M16.5 6.2a2.5 2.5 0 0 1 0 4.6M18 14.8c1.6.6 2.7 2 3 4.2" />
              </>
            )}
            {mode === "ACTIVITY" && (
              <>
                <path d="M13 2.5 5 13.5h6l-1 8 9-11h-6Z" />
              </>
            )}
          </svg>
          {feedTabLabel(mode)}
        </button>
      ))}
    </div>
  );
}

interface TimeTabsProps {
  value: string;
  onChange: (value: string) => void;
  dashboard?: boolean;
}

const TIME_TAB_LABELS: Record<string, string> = {
  ALL: "Any",
  NOW: "Now",
  TODAY: "Today",
  TOMORROW: "Tomorrow",
  TONIGHT: "Tonight",
  THIS_WEEK: "This Week",
};

export function TimeTabs({ value, onChange, dashboard = false }: TimeTabsProps) {
  const filters = dashboard
    ? ["NOW", "TODAY", "TONIGHT", "THIS_WEEK"]
    : ["ALL", "NOW", "TODAY", "TOMORROW", "TONIGHT", "THIS_WEEK"];
  return (
    <div className="chip-row chip-row-time" role="tablist" aria-label="Time">
      {filters.map((filter) => (
        <button
          key={filter}
          type="button"
          role="tab"
          aria-selected={value === filter}
          className={`chip chip-small ${value === filter ? "chip-active" : ""}`}
          onClick={() => onChange(filter)}
        >
          {TIME_TAB_LABELS[filter] ?? filter}
        </button>
      ))}
    </div>
  );
}
