import { useEffect, useState, type FormEvent } from "react";
import type { Session } from "@supabase/supabase-js";
import { DiscoverPage } from "../pages/DiscoverPage";
import { PostPage } from "../pages/PostPage";
import { ProfilePage } from "../pages/ProfilePage";
import { MessagesPage } from "../pages/MessagesPage";
import { CommunitiesPage } from "../pages/CommunitiesPage";
import { NotificationsPage } from "../pages/NotificationsPage";
import { authClient } from "../lib/auth";
import { previewIdentity } from "../lib/previewIdentity";
import { avatarSrc, ensureAccount, updateAccount, type GoAccount } from "../lib/account";
import type { NoticeTarget } from "../lib/notifications";
import { PoliciesPage, type PolicySection } from "../pages/PoliciesPage";
import { BottomNavigation, type Tab } from "./BottomNavigation";
import "./dashboard.css";
import { LiveInbox, useLiveInbox } from "../hooks/useLiveInbox";
import { useNotifications } from "../hooks/useNotifications";

export function Dashboard({ session }: { session: Session | null }) {
  const [tab, setTab] = useState<Tab>("go");
  const [partyTarget, setPartyTarget] = useState<string | null>(null);
  const [peerTarget, setPeerTarget] = useState<string | null>(null);
  const [conversationTarget, setConversationTarget] = useState<string | null>(null);
  const [communityPeer, setCommunityPeer] = useState<string | null>(null);
  const [communityGroup, setCommunityGroup] = useState<string | null>(null);
  const user = session?.user;
  const token = session?.access_token ?? null;
  const [account, setAccount] = useState<GoAccount | null>(null);
  const [revision, setRevision] = useState(0);
  const [signOutError, setSignOutError] = useState(false);
  const [policy, setPolicy] = useState<PolicySection | null>(null);

  useEffect(() => {
    if (!user || !token) {
      setAccount(null);
      return;
    }
    let active = true;
    const name = typeof user.user_metadata.display_name === "string" ? user.user_metadata.display_name : "";
    const dateOfBirth =
      typeof user.user_metadata.date_of_birth === "string" ? user.user_metadata.date_of_birth : "";
    ensureAccount(token, user.email ?? "", name, dateOfBirth)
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
  const notices = useNotifications(token, account?.user_id, live);
  useEffect(() => {
    if (tab === "notifications") void notices.refresh().catch(() => {});
  }, [tab, notices.refresh]);
  const preview = previewIdentity();
  const profileUserId = account?.user_id ?? preview.userId;
  const displayName =
    account?.display_name ||
    (typeof user?.user_metadata.display_name === "string" ? user.user_metadata.display_name : "") ||
    "You";
  const photo = avatarSrc(account);

  function showParty(id: string) {
    setPeerTarget(null);
    setConversationTarget(null);
    setCommunityPeer(null);
    setCommunityGroup(null);
    setPartyTarget(id);
    setTab("inbox");
    live.refresh();
  }

  function openMessage(peerId: string) {
    setPartyTarget(null);
    setConversationTarget(null);
    setCommunityPeer(null);
    setCommunityGroup(null);
    setPeerTarget(peerId);
    setTab("inbox");
    live.refresh();
  }

  function openNotice(target: NoticeTarget) {
    if (target.tab === "go") {
      setTab("go");
      return;
    }
    if (target.tab === "communities") {
      setPartyTarget(null);
      setPeerTarget(null);
      setConversationTarget(null);
      setCommunityPeer(target.peerId ?? null);
      setCommunityGroup(target.communityId ?? null);
      setTab("communities");
      return;
    }
    setCommunityPeer(null);
    setCommunityGroup(null);
    setPartyTarget(target.partyId ?? null);
    setPeerTarget(target.peerId ?? null);
    setConversationTarget(target.conversationId ?? null);
    setTab("inbox");
    live.refresh();
  }

  if (user && token && account && !account.date_of_birth) {
    return (
      <DateOfBirthGate
        token={token}
        onSaved={setAccount}
        onSignOut={async () => {
          const signedOut = await logOut();
          setSignOutError(!signedOut);
        }}
      />
    );
  }

  return (
    <LiveInbox.Provider value={live}>
      <div className="dashboard">
        <header className="dashboard-header">
          <div className="dashboard-header-inner">
            <button
              className="dashboard-wordmark"
              type="button"
              aria-label="GO Available home"
              onClick={() => {
                setPartyTarget(null);
                setPeerTarget(null);
                setConversationTarget(null);
                setCommunityPeer(null);
                setCommunityGroup(null);
                setPolicy(null);
                setTab("go");
              }}
            >
              <span className="dashboard-wordmark-top" aria-hidden="true">
                G<span className="dashboard-brand-switch" />
              </span>
              <small>AVAILABLE</small>
            </button>
            <div className="dashboard-header-actions">
              {user ? (
                <button
                  type="button"
                  className="dashboard-auth"
                  onClick={async () => {
                    const signedOut = await logOut();
                    setSignOutError(!signedOut);
                  }}
                >
                  Log out
                </button>
              ) : (
                <button type="button" className="dashboard-auth dashboard-auth-primary" onClick={logIn}>
                  Log in
                </button>
              )}
              <button
                type="button"
                className={`dashboard-icon-btn ${tab === "notifications" ? "is-active" : ""}`}
                aria-label="Notifications"
                aria-pressed={tab === "notifications"}
                onClick={() => {
                  setPolicy(null);
                  setTab("notifications");
                }}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
                  <path d="M10.3 21a1.9 1.9 0 0 0 3.4 0" />
                </svg>
                {notices.unread > 0 && (
                  <b className="dashboard-notice-dot">{notices.unread > 99 ? "99+" : notices.unread}</b>
                )}
              </button>
              <button
                type="button"
                className={`dashboard-avatar ${tab === "profile" ? "is-active" : ""}`}
                aria-label="Profile"
                onClick={() => {
                  setPolicy(null);
                  setTab("profile");
                }}
              >
                {photo ? <img src={photo} alt="" /> : initials(displayName)}
              </button>
            </div>
          </div>
        </header>
        {signOutError && (
          <p className="dashboard-auth-error" role="alert">
            Couldn’t sign out. Try again.
          </p>
        )}
        <main className="dashboard-content">
          {policy ? (
            <PoliciesPage section={policy} onBack={() => setPolicy(null)} onOpen={setPolicy} />
          ) : null}
          <div hidden={tab !== "go" || policy !== null}>
            <DiscoverPage
              active={tab === "go"}
              revision={revision}
              token={token}
              userId={account?.user_id}
              onParty={showParty}
            />
          </div>
          {tab === "available" && !policy && (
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
          {tab === "profile" && !policy && (
            <ProfilePage
              userId={profileUserId}
              name={displayName}
              username={account?.username}
              revision={revision}
              signedIn={Boolean(user)}
              onCreate={() => setTab("available")}
              token={token}
              onParty={showParty}
              onOpenPolicies={setPolicy}
              account={account}
              onAccountChange={setAccount}
            />
          )}
          {tab === "inbox" && !policy && (
            <MessagesPage
              key={`${partyTarget ?? ""}:${peerTarget ?? ""}:${conversationTarget ?? ""}`}
              token={token}
              userId={account?.user_id ?? null}
              initialPartyId={partyTarget}
              initialPeerId={peerTarget}
              initialConversationId={conversationTarget}
            />
          )}
          {tab === "notifications" && !policy && (
            <NotificationsPage
              token={token}
              items={notices.items}
              unread={notices.unread}
              onRefresh={notices.refresh}
              onOpen={openNotice}
            />
          )}
          {tab === "communities" && !policy && (
            <CommunitiesPage
              key={`${communityPeer ?? ""}:${communityGroup ?? "directory"}`}
              token={token}
              userId={account?.user_id ?? null}
              initialPeerId={communityPeer}
              initialCommunityId={communityGroup}
              onMessage={openMessage}
              onParty={showParty}
            />
          )}
        </main>
        <BottomNavigation
          tab={tab}
          setTab={(next) => {
            setPolicy(null);
            setPartyTarget(null);
            setPeerTarget(null);
            setConversationTarget(null);
            setCommunityPeer(null);
            setCommunityGroup(null);
            if (next === "go") setRevision((value) => value + 1);
            setTab(next);
            window.scrollTo({ top: 0 });
          }}
          unread={live.threads.reduce((n, t) => n + t.unread, 0)}
        />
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

function DateOfBirthGate({
  token,
  onSaved,
  onSignOut,
}: {
  token: string;
  onSaved: (account: GoAccount) => void;
  onSignOut: () => Promise<void>;
}) {
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!dateOfBirth) {
      setError("Enter your date of birth.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      onSaved(await updateAccount(token, { date_of_birth: dateOfBirth }));
    } catch (next) {
      setError(next instanceof Error ? next.message : "Date of birth could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="app-shell-signin">
      <section className="signin-card" aria-labelledby="dob-heading">
        <h2 id="dob-heading">Add your date of birth</h2>
        <p className="signin-detail">This stays on your account and is not shown to other people.</p>
        <form className="signin-form" onSubmit={save}>
          <label htmlFor="account-dob">
            Date of birth
            <input
              id="account-dob"
              name="dateOfBirth"
              type="date"
              autoComplete="bday"
              max={new Date().toISOString().slice(0, 10)}
              value={dateOfBirth}
              onChange={(event) => setDateOfBirth(event.target.value)}
              required
            />
          </label>
          <button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Continue"}
          </button>
        </form>
        {error && <p role="alert">{error}</p>}
        <button type="button" className="dashboard-auth" onClick={() => void onSignOut()}>
          Log out
        </button>
      </section>
    </main>
  );
}

function initials(name: string) {
  const letters = name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
  return letters || "GO";
}
