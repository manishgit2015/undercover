// Stands in for Supabase Auth in the end-to-end tests. It signs tokens with a key of
// its own, serves the public half for the backend to check them with, and answers the
// browser's cross-origin checks. Every handler's password is the one below.
import { generateKeyPairSync, sign } from "node:crypto";
import { type IncomingMessage, createServer } from "node:http";
import { text } from "node:stream/consumers";

const PORT = 8005;
const PASSWORD = "stand-in-password";
const issuer = `http://127.0.0.1:${String(PORT)}/auth/v1`;
const keys = generateKeyPairSync("ec", { namedCurve: "P-256" });
const header = { alg: "ES256", typ: "JWT", kid: "stand-in" };

const encoded = (part: object) =>
  Buffer.from(JSON.stringify(part)).toString("base64url");

function session(email: string) {
  const issuedAt = Math.floor(Date.now() / 1000);
  const expiresAt = issuedAt + 3600;
  const claims = {
    iss: issuer,
    aud: "authenticated",
    iat: issuedAt,
    exp: expiresAt,
    email,
  };
  const unsigned = `${encoded(header)}.${encoded(claims)}`;
  const signature = sign("sha256", Buffer.from(unsigned), {
    key: keys.privateKey,
    dsaEncoding: "ieee-p1363",
  });
  return {
    access_token: `${unsigned}.${signature.toString("base64url")}`,
    token_type: "bearer",
    expires_in: 3600,
    expires_at: expiresAt,
    // The stand-in's refresh token is the email address it was given for.
    refresh_token: email,
    user: { id: email, aud: "authenticated", email },
  };
}

async function answer(request: IncomingMessage): Promise<[number, object?]> {
  if (request.method === "GET") {
    const key = keys.publicKey.export({ format: "jwk" });
    return [200, { keys: [{ ...key, ...header, use: "sig" }] }];
  }
  const signsIn = request.url?.startsWith("/auth/v1/token");
  if (request.method !== "POST" || !signsIn) return [204];
  const sent = JSON.parse(await text(request)) as {
    email?: string;
    password?: string;
    refresh_token?: string;
  };
  if (sent.refresh_token) return [200, session(sent.refresh_token)];
  if (sent.email && sent.password === PASSWORD)
    return [200, session(sent.email)];
  return [400, { error_code: "invalid_credentials", msg: "Not right" }];
}

const crossOrigin = (request: IncomingMessage) => ({
  "Access-Control-Allow-Origin": "http://localhost:5174",
  "Access-Control-Allow-Headers":
    request.headers["access-control-request-headers"] ?? "",
  "Access-Control-Allow-Methods": "GET, POST",
  "Access-Control-Expose-Headers": "x-supabase-api-version",
});

createServer((request, response) => {
  void answer(request).then(([status, body]) => {
    response.writeHead(status, {
      ...crossOrigin(request),
      "Content-Type": "application/json",
      "x-supabase-api-version": "2024-01-01",
    });
    response.end(body && JSON.stringify(body));
  });
}).listen(PORT, "127.0.0.1");
