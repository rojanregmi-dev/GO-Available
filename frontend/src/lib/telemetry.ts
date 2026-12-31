let report: ((kind: string, id: string) => void) | undefined;

export async function startTracking() {
  const dsn = import.meta.env.VITE_SENTRY_DSN;
  if (!dsn) return;
  const sdk = await import("@sentry/browser");
  sdk.init({ dsn, defaultIntegrations: false, sendDefaultPii: false,
    beforeSend(event) {
      delete event.request;
      delete event.user;
      delete event.breadcrumbs;
      delete event.extra;
      delete event.contexts;
      for (const error of event.exception?.values ?? []) {
        error.value = "Browser exception";
        for (const frame of error.stacktrace?.frames ?? []) {
          if (frame.filename) frame.filename = frame.filename.split(/[?#]/)[0];
        }
      }
      return event;
    },
  });
  report = (kind, id) => sdk.captureMessage(kind, { level: "error", tags: { request_id: id } });
  function capture(error: unknown, kind: string) {
    if (error instanceof Error) sdk.captureException(error);
    else sdk.captureMessage(kind, "error");
  }
  window.addEventListener("error", event => capture(event.error, "Uncaught browser error"));
  window.addEventListener("unhandledrejection", event => capture(event.reason, "Unhandled rejection"));
}

export async function apiFetch(url: string, options: RequestInit = {}) {
  const id = crypto.randomUUID().replaceAll("-", "");
  const headers = new Headers(options.headers);
  headers.set("X-Request-ID", id);
  try {
    const response = await fetch(url, { ...options, headers });
    if (response.status >= 500) report?.("GO API " + response.status, id);
    return response;
  } catch (error) {
    if (!options.signal?.aborted) report?.("GO API network error", id);
    throw error;
  }
}
