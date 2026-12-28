// Stands in for the judge in the end-to-end tests. It grades every explanation a B,
// on the handler's grounds but not the handler's section.
import { createServer } from "node:http";

const answer = {
  model: "stand-in",
  answers: {
    grade: {
      type: "score",
      score: 1.8,
      probabilities: { 0: 0.05, 1: 0.1, 2: 0.85, 3: 0 },
    },
    same_grounds: { type: "noul", noul: 0.9 },
    same_section: { type: "noul", noul: 0.1 },
  },
  usage: { input_tokens: 400, output_tokens: 3, cost: 0.00004 },
};

createServer((_, response) => {
  response
    .writeHead(200, { "Content-Type": "application/json" })
    .end(JSON.stringify(answer));
}).listen(8006, "127.0.0.1");
