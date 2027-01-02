import { useEffect, useRef } from "react";

export type PolicySection = "privacy" | "age" | "rules" | "disclaimer";

const sections: { id: PolicySection; label: string }[] = [
  { id: "privacy", label: "Privacy Policy" },
  { id: "age", label: "Age" },
  { id: "rules", label: "Rules" },
  { id: "disclaimer", label: "Disclaimer" },
];

export function PoliciesPage({
  section,
  onBack,
  onOpen,
}: {
  section: PolicySection;
  onBack: () => void;
  onOpen: (section: PolicySection) => void;
}) {
  const opened = useRef(false);
  const page = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!opened.current) {
      opened.current = true;
      const frame = requestAnimationFrame(() => window.scrollTo({ top: 0, left: 0 }));
      const timer = window.setTimeout(() => window.scrollTo({ top: 0, left: 0 }), 50);
      return () => {
        cancelAnimationFrame(frame);
        window.clearTimeout(timer);
      };
    }
    document.getElementById(section)?.scrollIntoView({ block: "start" });
  }, [section]);

  return (
    <main className="legal-page" ref={page}>
      <div className="legal-page-inner">
        <button className="legal-back" type="button" onClick={onBack}>
          Back
        </button>
        <p className="legal-kicker">GO Available</p>
        <h1>Privacy, age, and rules</h1>
        <p className="legal-updated">Last updated January 1, 2027</p>
        <nav className="legal-toc" aria-label="On this page">
          {sections.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-current={item.id === section ? "true" : undefined}
              onClick={() => onOpen(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <article className="legal-body">
          <section id="privacy">
            <h2>Privacy Policy</h2>
            <p>
              This policy explains what GO Available stores when you create an account, post a plan,
              or send a message. It applies to the account, discovery, messaging, and social services
              that power this app.
            </p>
            <h3>Information we collect</h3>
            <ul>
              <li>
                <strong>Account.</strong> Your email, display name, username, date of birth, and
                profile photo. Email sign-in and Google sign-in are handled by the sign-in provider.
              </li>
              <li>
                <strong>Posts.</strong> The title, place, note, photo, time, type, and map
                coordinates of a plan you create.
              </li>
              <li>
                <strong>Location.</strong> The location you allow, or the coordinates you type, so a
                post can be placed and nearby plans can be shown.
              </li>
              <li>
                <strong>People and plans.</strong> Join requests, who you accept, friendships,
                blocks, communities, and calendar entries you add.
              </li>
              <li>
                <strong>Chats.</strong> Direct messages, party chats, and plan cards, including who
                sent them and when.
              </li>
            </ul>
            <h3>How it is used</h3>
            <p>
              We use this information to run your account, show posts, open chats, and let people
              coordinate a time and place. Location is used to place a post and to filter nearby
              plans. It is not used to track you in the background.
            </p>
            <h3>Who can see it</h3>
            <p>
              Your name, username, photo, and open posts can be seen by other signed-in people.
              Party chat is limited to the host and accepted guests. A direct chat opens after a
              friendship is accepted. A block stops that person from messaging you.
            </p>
            <h3>How long it is kept</h3>
            <p>
              Posts and chats are kept for 30 days, then removed from the database. That includes
              post photos, join requests, party chats, and messages older than 30 days. You can
              delete a post you created at any time. Delete removes that post, its photo, its join
              requests, and its party chat immediately.
            </p>
            <h3>What we do not do</h3>
            <p>
              GO Available does not sell your account, posts, location, or chats. Message text stays
              in the messaging database. Live delivery notices do not carry the message itself.
            </p>
          </section>

          <section id="age">
            <h2>Age</h2>
            <p>
              GO Available is for people who are 18 or older. It is a place to post local plans,
              meet other adults, and coordinate in person. It is not directed to children.
            </p>
            <p>
              Sign-up asks for your date of birth so the app can record that you are old enough to
              use it. Do not create an account, post a plan, or join a meetup if you are under 18.
              Do not invite a minor into a chat or a meetup.
            </p>
            <p>
              Meetups are between the people who choose to go. GO Available does not supervise them,
              verify every age in person, or provide a chaperone.
            </p>
          </section>

          <section id="rules">
            <h2>Rules</h2>
            <ol>
              <li>Post only plans you intend to host. Keep the title, place, time, photo, and note accurate.</li>
              <li>Use your own name and photo. Do not pretend to be someone else.</li>
              <li>You can delete a post you created. Delete removes it from the database, including the photo, join requests, and party chat.</li>
              <li>Posts and chats are removed automatically after 30 days.</li>
              <li>Closing a post stops new requests. It is different from deleting it. Accepted guests keep that chat until you delete the post or it reaches 30 days.</li>
              <li>Meet in a public place when you can, and leave if a plan no longer feels right.</li>
              <li>No harassment, threats, hate, sexual content involving anyone under 18, scams, or illegal offers.</li>
              <li>Do not post another person’s private information, photos, or messages without their permission.</li>
              <li>The host decides who joins an activity. A guest can leave. A declined or canceled request does not open the chat.</li>
            </ol>
          </section>

          <section id="disclaimer">
            <h2>Disclaimer</h2>
            <p>
              GO Available helps people find and coordinate local plans. It does not employ the
              people you meet, guarantee a job or a meetup, or supervise what happens in person.
            </p>
            <p>
              You are responsible for the plans you post, the people you accept, and the places you
              choose. Agreements about work, money, rides, or meeting up are between those people.
            </p>
            <p>
              By creating an account or continuing to use GO Available, you agree to this Privacy
              Policy, the age requirement, these rules, and this disclaimer.
            </p>
          </section>
        </article>
      </div>
    </main>
  );
}
