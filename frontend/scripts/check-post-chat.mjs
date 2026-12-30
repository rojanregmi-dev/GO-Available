import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { access, mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [origin, fixture] = process.argv.slice(2);
const sessions = JSON.parse(await readFile(fixture, "utf8"));
const chromePath = process.env.GOA_CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
await access(chromePath);
const profile = await mkdtemp(join(tmpdir(), "goa-chat-browser-"));
const chrome = spawn(chromePath, [
  "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--remote-debugging-pipe", `--user-data-dir=${profile}`, "about:blank",
], { stdio: ["ignore", "ignore", "ignore", "pipe", "pipe"] });
let nextId = 0, buffer = "";
const pending = new Map();
chrome.stdio[4].setEncoding("utf8");
chrome.stdio[4].on("data", (chunk) => {
  buffer += chunk;
  for (let index; (index = buffer.indexOf("\0")) >= 0;) {
    const reply = JSON.parse(buffer.slice(0, index));
    buffer = buffer.slice(index + 1);
    if (reply.method === "Page.javascriptDialogOpening") {
      void send("Page.handleJavaScriptDialog", { accept: true }, reply.sessionId);
      continue;
    }
    const handlers = pending.get(reply.id);
    if (!handlers) continue;
    pending.delete(reply.id);
    if (reply.error) handlers.reject(new Error(reply.error.message));
    else handlers.resolve(reply.result);
  }
});
function send(method, params = {}, sessionId) {
  const id = ++nextId;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    chrome.stdio[3].write(JSON.stringify({ id, method, params, sessionId }) + "\0");
  });
}
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const timeout = setTimeout(() => { chrome.kill(); process.exitCode = 1; }, 120000);

async function actor(name) {
  const { browserContextId } = await send("Target.createBrowserContext");
  const { targetId } = await send("Target.createTarget", { url: "about:blank", browserContextId });
  const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
  const call = (method, params) => send(method, params, sessionId);
  async function run(expression) {
    const answer = await call("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (answer.exceptionDetails) throw new Error(answer.exceptionDetails.exception?.description ?? answer.exceptionDetails.text);
    return answer.result.value;
  }
  async function wait(expression) {
    for (let attempt = 0; attempt < 200; attempt++) {
      if (await run(expression)) return;
      await pause(100);
    }
    throw new Error(`${name} waited for ${expression}: ${await run("document.body.innerText")}`);
  }
  async function click(text, scope = "button") {
    const selector = `[...document.querySelectorAll(${JSON.stringify(scope)})].find(el => (el.textContent.trim() === ${JSON.stringify(text)} || el.getAttribute("aria-label") === ${JSON.stringify(text)}) && !el.disabled)`;
    await wait(`!!(${selector})`);
    await run(`(${selector}).click()`);
  }
  async function field(name, value) {
    const selector = `document.querySelector('[name="${name}"]')`;
    await wait(`!!${selector}`);
    await run(`${selector}.value = ${JSON.stringify(value)}`);
  }
  const visible = (text, selector = "body") =>
    wait(`[...document.querySelectorAll(${JSON.stringify(selector)})].some(el => el.textContent.includes(${JSON.stringify(text)}))`);

  await call("Emulation.setDeviceMetricsOverride", { width: 430, height: 932, deviceScaleFactor: 1, mobile: true });
  await call("Page.enable");
  await call("Page.navigate", { url: origin });
  await wait(`location.origin === ${JSON.stringify(origin)} && !!document.querySelector("#root")`);
  await run(`localStorage.setItem("sb-127-auth-token", ${JSON.stringify(JSON.stringify(sessions[name]))})`);
  await call("Page.reload", { ignoreCache: true });
  await wait("!!document.querySelector('nav')");
  return { run, wait, click, field, visible, call };
}

try {
  const host = await actor("host");
  const first = await actor("guest1");
  const second = await actor("guest2");
  const title = "Flow check " + Date.now();
  await host.click("Post", "nav button");
  await host.field("title", title);
  await host.field("place", "Rec Center");
  await host.field("capacity", "1");
  await host.field("latitude", "29.88");
  await host.field("longitude", "-97.94");
  await host.click("Post", ".post-panel button[type=submit]");
  await host.visible(title, ".message-section-heading h2");
  await host.visible("No join requests yet.");
  console.log("PASS browser: create activity opens host request management.");

  async function joinFromFeed(actor, button) {
    await actor.click("Home", "nav button");
    await actor.visible(title, ".discovery-card");
    const card = `[...document.querySelectorAll('.discovery-card')].find(el => el.textContent.includes(${JSON.stringify(title)}))`;
    const action = `[...${card}.querySelectorAll('button')].find(el => el.textContent === ${JSON.stringify(button)})`;
    await actor.wait(`!!(${action})`);
    await actor.run(`(${action}).click()`);
  }
  await joinFromFeed(first, "Request to join");
  await first.visible("Your request is pending.", "[role=status]");
  await host.click("Accept");
  // No Messages/Parties navigation or manual Open chat click for the guest.
  await first.visible("You’re in!", ".party-welcome");
  await first.field("body", "I am in!");
  await first.click("Send");
  await host.click("Open party chat");
  await host.visible("I am in!", ".message-history");
  console.log("PASS browser: approval automatically opens the guest's shared chat.");

  await joinFromFeed(second, "Join waitlist");
  await second.visible("You’re on the waitlist.", "[role=status]");
  console.log("PASS browser: full activity routes the guest to the waitlist.");
  await first.click("Back", ".message-chat button");
  await first.click("Leave party");
  await first.visible("Your parties", ".message-section-heading h2");
  const row = `[...document.querySelectorAll('.message-person')].find(el => el.textContent.includes(${JSON.stringify(title)}))`;
  await first.wait(`!(${row})`);
  console.log("PASS browser: guest leaves and returns to party list.");
  async function returnToRequests() {
    await host.click("Back", ".message-chat button");
    const requests = `[...((${row})?.querySelectorAll('button:enabled') ?? [])].find(el => el.textContent === "Requests")`;
    await host.wait(`!!(${requests})`);
    await host.run(`(${requests}).click()`);
    await host.visible(title, ".message-section-heading h2");
  }
  await returnToRequests();
  await host.visible("Choose any waiting guest to fill a spot.");
  await host.click("Accept");
  await second.visible("You’re in!", ".party-welcome");
  await second.visible("I am in!", ".message-history");
  await second.click("Make a plan");
  await second.field("title", "Meet at the entrance");
  await second.click("Share plan");
  await host.click("Open party chat");
  await host.visible("Meet at the entrance", ".message-history");
  assert.equal(await host.run("document.documentElement.scrollWidth === innerWidth"), true);
  await returnToRequests();
  await host.click("Close post");
  await host.visible("This activity is closed to new guests.");
  await host.click("Direct messages", ".message-tab-bar button");
  await host.run("document.querySelectorAll('.message-tab-bar button')[1].click()");
  await host.visible("Your parties", ".message-section-heading h2");
  await second.visible("Meet at the entrance", ".message-history");
  console.log("PASS browser: full activity waitlist, leave, host-selected replacement, automatic chat, earlier history, plan, close.");
} finally {
  clearTimeout(timeout);
  chrome.kill();
  await new Promise(resolve => chrome.once("close", resolve));
  await rm(profile, { recursive: true, force: true, maxRetries: 8, retryDelay: 200 }).catch(() => {});
}
