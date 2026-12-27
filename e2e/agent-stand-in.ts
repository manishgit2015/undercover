// Stands in for the agent's service in the end-to-end tests, so they need no
// model and no database. Told that a claim is signed off, it pays the claim.
// Asked to start a run, it keeps what it was asked for, which GET /started shows.
import { type IncomingMessage, createServer } from "node:http";
import { text } from "node:stream/consumers";

const backend = "http://127.0.0.1:8001/api/claims";
// Long enough for a test to see the claim signed off and not yet paid.
const delay = 3000;
const started: { path: string; body: unknown }[] = [];

async function pay(claimId: string) {
  const claim = (await (await fetch(`${backend}/${claimId}`)).json()) as {
    decision: { payout: number };
  };
  await fetch(`${backend}/${claimId}/payment`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amount: claim.decision.payout }),
  });
}

async function answer(request: IncomingMessage): Promise<[number, string]> {
  const path = request.url ?? "";
  if (request.method !== "POST") return [200, JSON.stringify(started)];
  const claimId = /^\/claims\/([\w-]+)\/resume$/.exec(path)?.[1];
  if (claimId) setTimeout(() => void pay(claimId), delay);
  else started.push({ path, body: JSON.parse(await text(request)) });
  return [202, "{}"];
}

createServer((request, response) => {
  void answer(request).then(([status, body]) => {
    response.writeHead(status).end(body);
  });
}).listen(8003, "127.0.0.1");
