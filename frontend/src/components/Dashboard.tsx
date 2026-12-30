import { useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { DiscoverPage } from "../pages/DiscoverPage";
import { PostPage } from "../pages/PostPage";
import { ProfilePage } from "../pages/ProfilePage";
import { MessagesPage } from "../pages/MessagesPage";
import { authClient } from "../lib/auth";
import { previewIdentity } from "../lib/previewIdentity";
import { ensureAccount, type GoAccount } from "../lib/account";
import { BottomNavigation, type Tab } from "./BottomNavigation";
import "./dashboard.css";
import { LiveInbox, useLiveInbox } from "../hooks/useLiveInbox";

const sectionTitles: Record<"communities" | "notifications", string> = {
  communities: "Communities",
  notifications: "Notifications",
};

export function Dashboard({ session }: { session: Session | null }) {
  const [tab, setTab] = useState<Tab>("go");
  const [partyTarget, setPartyTarget] = useState<string | null>(null);
  const user = session?.user;
  const token = session?.access_token ?? null;
  const [account, setAccount] = useState<GoAccount | null>(null);
  const [revision, setRevision] = useState(0);
  const [signOutError, setSignOutError] = useState(false);

  useEffect(() => {
    if (!user || !token) {
      setAccount(null);
      return;
    }
    let active = true;
    const name = typeof user.user_metadata.display_name === "string" ? user.user_metadata.display_name : "";
    ensureAccount(token, user.email ?? "", name)
      .then((next) => {
        if (active) setAccount(next);
      })
      .catch(() => {
        if (active) setAccount(null);
      });
    return () => {
      active = false;
    };
  }, [user, token]);

  const live = useLiveInbox(token, account?.user_id);
  const preview = previewIdentity();
  const profileUserId = account?.user_id ?? preview.userId;
  const displayName = account?.display_name || (typeof user?.user_metadata.display_name === "string" ? user.user_metadata.display_name : "") || "You";

  function showParty(id: string) {
    setPartyTarget(id);
    setTab("inbox");
    live.refresh();
  }

  return (
    <LiveInbox.Provider value={live}>
    <div className="dashboard">
      <header className="dashboard-header">
        <button className="dashboard-wordmark" type="button" aria-label="GO Available home" onClick={() => setTab("go")}>
          <span aria-hidden="true">G<span className="dashboard-brand-switch" /></span>
          <small>AVAILABLE</small>
        </button>
        <div className="dashboard-header-actions">
          {user ? (
            <button type="button" className="dashboard-auth" onClick={async () => {
              const signedOut = await logOut();
              setSignOutError(!signedOut);
            }}>Log out</button>
          ) : (
            <button type="button" className="dashboard-auth" onClick={logIn}>Log in</button>
          )}
          <button type="button" className="dashboard-notifications" aria-label="Notifications" onClick={() => setTab("notifications")}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></svg>
          </button>
          <button type="button" className="dashboard-avatar" aria-label="Profile" onClick={() => setTab("profile")}>{initials(displayName)}</button>
        </div>
      </header>
      {signOutError && <p className="dashboard-auth-error" role="alert">Couldn’t sign out. Try again.</p>}
      <main className="dashboard-content">
        <div hidden={tab !== "go"}><DiscoverPage active={tab === "go"} revision={revision} token={token} userId={account?.user_id} onParty={showParty} /></div>
        {tab === "available" && (
          <PostPage
            token={token}
            email={user?.email ?? ""}
            displayName={displayName === "You" ? "" : displayName}
            onPosted={(listing) => {
              setRevision((value) => value + 1);
              if (listing.mode === "ACTIVITY" && token) showParty(listing.id);
              else setTab("profile");
            }}
          />
        )}
        {tab === "profile" && (
          <>
          <ProfilePage
            userId={profileUserId}
            name={displayName}
            revision={revision}
            signedIn
            onCreate={() => setTab("available")}
            token={token}
            onParty={showParty}
          />
          {account && <p>Your username is <strong>@{account.username}</strong></p>}
          </>
        )}
        {tab === "inbox" && <MessagesPage key={partyTarget} token={token} userId={account?.user_id ?? null} initialPartyId={partyTarget} />}
        {(tab === "communities" || tab === "notifications") && (
          <section className="dashboard-section">
            <h1>{sectionTitles[tab]}</h1>
            <p>This section is a navigation preview.</p>
            <button type="button" onClick={() => setTab("go")}>Back to Home</button>
          </section>
        )}
      </main>
      <BottomNavigation tab={tab} setTab={(next) => {
        setPartyTarget(null);
        if (next === "go") setRevision((value) => value + 1);
        setTab(next);
      }} unread={live.threads.reduce((n,t) => n+t.unread,0)} />
    </div>
    </LiveInbox.Provider>
  );
}

function logIn() {
  window.location.assign("/");
}

async function logOut() {
  const result = await authClient?.auth.signOut({ scope: "local" });
  if (result?.error) return false;
  window.location.assign("/");
  return true;
}

function initials(name: string) {
  const letters = name.split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase() ?? "").join("");
  return letters || "GO";
}
