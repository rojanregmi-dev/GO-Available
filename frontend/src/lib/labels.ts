export type FeedMode = "ALL" | "EARN" | "ACTIVITY" | "MEET";

export const FEED_TAB_LABELS: Record<FeedMode, string> = {
  ALL: "All",
  EARN: "Earn",
  ACTIVITY: "Activities",
  MEET: "Meet",
};

export function feedTabLabel(mode: FeedMode): string {
  return FEED_TAB_LABELS[mode];
}
