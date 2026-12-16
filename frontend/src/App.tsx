import { useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { Dashboard } from "./components/Dashboard";
import { HostedSignIn } from "./components/HostedSignIn";
import { authClient } from "./lib/auth";

export default function App() {
  const [session, setSession] = useState<Session | null>(null);

  useEffect(() => {
    if (!authClient) return;
    const { data: { subscription } } = authClient.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => subscription.unsubscribe();
  }, []);

  const preview = import.meta.env.DEV && new URLSearchParams(window.location.search).get("preview") === "discover";
  if (session || preview) {
    return <Dashboard key={session?.user.id ?? "preview"} session={session} />;
  }

  return (
    <main className="app-shell-signin">
      <header className="signin-brand">
        <img
          className="signin-hero"
          src="/go-available-activities.jpg"
          alt=""
          width="1080"
          height="1350"
        />
        <h1>GO <span>AVAILABLE</span></h1>
        <div className="signin-intro">
          <p className="signin-tagline">Your time.<br />More possibilities.</p>
          <p>Find people and plans that fit your free time.</p>
        </div>
      </header>
      <HostedSignIn />
    </main>
  );
}
