// Stands in for the agent's service in the end-to-end tests, so they need no
// model and no database. Told that a claim is signed off, it pays the claim.
import { createServer } from "node:http";

const backend = "http://127.0.0.1:8001/api/claims";
// Long enough for a test to see the claim signed off and not yet paid.
const delay = 3000;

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

createServer((request, response) => {
  const claimId = /^\/claims\/([\w-]+)\/resume$/.exec(request.url ?? "")?.[1];
  if (request.method === "POST" && claimId) {
    setTimeout(() => void pay(claimId), delay);
    response.writeHead(202).end("{}");
  } else {
    response.writeHead(200).end("{}");
  }
}).listen(8003, "127.0.0.1");
