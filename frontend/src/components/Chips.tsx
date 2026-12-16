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
          <svg className="category-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            {mode === "ALL" ? <><path d="M5 13v-3a7 7 0 0 1 14 0v3M5 12H3v6h4v-6H5m14 0h2v6h-4v-6h2M17 19c-1 2-4 2-6 2"/><circle cx="12" cy="10" r="3"/></> : null}
            {mode === "EARN" ? <><path d="m8 3 2 4h4l2-4zM9 8c-2 3-5 5-5 9 0 5 16 5 16 0 0-4-3-6-5-9Z"/><path d="M14 12h-3a1.5 1.5 0 0 0 0 3h2a1.5 1.5 0 0 1 0 3h-3m2-7v8"/></> : null}
            {mode === "MEET" ? <><circle cx="9" cy="7" r="3"/><path d="M2 21v-3a7 7 0 0 1 14 0v3ZM16 4a3 3 0 0 1 0 6m2 3c3 0 4 3 4 6h-3"/></> : null}
            {mode === "ACTIVITY" ? <><circle cx="15" cy="4" r="2"/><path d="m8 8 4-2 3 5 5 1m-8-6-3 8 5 3-2 5m-3-8-3 5H2M8 8l-3 4"/></> : null}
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
  const filters = dashboard ? ["NOW", "TODAY", "TONIGHT", "THIS_WEEK"] : ["ALL", "NOW", "TODAY", "TOMORROW", "TONIGHT", "THIS_WEEK"];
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
