import * as Sentry from "@sentry/react";

const dsn = import.meta.env.VITE_SENTRY_DSN;
if (dsn) {
  Sentry.init({
    dsn,
    dataCollection: { userInfo: false, cookies: false, httpBodies: [] },
    integrations: [
      Sentry.browserTracingIntegration(),
      Sentry.replayIntegration(),
    ],
    tracesSampleRate: import.meta.env.DEV ? 1.0 : 0.1,
    tracePropagationTargets: [/^\//, /^http:\/\/127\.0\.0\.1/, /^http:\/\/localhost/],
    replaysSessionSampleRate: 0.1,
    replaysOnErrorSampleRate: 1.0,
    beforeSend(event) {
      delete event.request;
      delete event.user;
      delete event.breadcrumbs;
      delete event.extra;
      delete event.contexts;
      for (const error of event.exception?.values ?? []) {
        for (const frame of error.stacktrace?.frames ?? []) {
          if (frame.filename) frame.filename = frame.filename.split(/[?#]/)[0];
        }
      }
      return event;
    },
  });
}

export function startTracking() {
  return Boolean(dsn);
}

export async function apiFetch(url: string, options: RequestInit = {}) {
  const id = crypto.randomUUID().replaceAll("-", "");
  const headers = new Headers(options.headers);
  headers.set("X-Request-ID", id);
  try {
    const response = await fetch(url, { ...options, headers });
    if (response.status >= 500) {
      Sentry.captureMessage("GO API " + response.status, {
        level: "error",
        tags: { request_id: id },
      });
    }
    return response;
  } catch (error) {
    if (!options.signal?.aborted) {
      Sentry.captureException(error, { tags: { request_id: id } });
    }
    throw error;
  }
}
