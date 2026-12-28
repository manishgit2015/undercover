// Stands in for the agent's service in the end-to-end tests, so they need no
// model and no database. Told that a claim is signed off, it pays the claim.
// Asked to start a run, it keeps what it was asked for, which GET /started shows.
// It records a round and a handler's decision on a proposal with the backend, as the
// service does, and leaves the rest of the round to the test.
import { type IncomingMessage, createServer } from "node:http";
import { text } from "node:stream/consumers";

const backend = "http://127.0.0.1:8001/api";
// Long enough for a test to see the claim signed off and not yet paid.
const delay = 3000;
const started: { path: string; body: unknown }[] = [];

async function pay(claimId: string) {
  const claim = (await (
    await fetch(`${backend}/claims/${claimId}`)
  ).json()) as {
    decision: { payout: number };
  };
  await fetch(`${backend}/claims/${claimId}/payment`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amount: claim.decision.payout }),
  });
}

async function record(path: string, body: object): Promise<[number, string]> {
  const response = await fetch(`${backend}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return [response.ok ? 202 : response.status, await response.text()];
}

async function answer(request: IncomingMessage): Promise<[number, string]> {
  const path = request.url ?? "";
  if (request.method !== "POST") return [200, JSON.stringify(started)];
  const claimId = /^\/claims\/([\w-]+)\/resume$/.exec(path)?.[1];
  if (claimId) {
    setTimeout(() => void pay(claimId), delay);
    return [202, "{}"];
  }
  const body = JSON.parse(await text(request)) as object;
  if (path === "/rounds")
    return record(path, { ...body, thread_id: "stand-in" });
  if (path.startsWith("/proposals/")) return record(path, body);
  started.push({ path, body });
  return [202, "{}"];
}

createServer((request, response) => {
  void answer(request).then(([status, body]) => {
    response.writeHead(status).end(body);
  });
}).listen(8003, "127.0.0.1");
