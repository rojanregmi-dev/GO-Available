const PREVIEW_KEY = "go-preview-identity";

export type PreviewIdentity = {
  userId: string;
  devUserId: string;
};

export function previewIdentity(): PreviewIdentity {
  const existing = localStorage.getItem(PREVIEW_KEY);
  if (existing) {
    try {
      const parsed = JSON.parse(existing) as PreviewIdentity;
      if (parsed.userId && parsed.devUserId) return parsed;
    } catch {
      localStorage.removeItem(PREVIEW_KEY);
    }
  }
  const created = { userId: crypto.randomUUID(), devUserId: crypto.randomUUID() };
  localStorage.setItem(PREVIEW_KEY, JSON.stringify(created));
  return created;
}
