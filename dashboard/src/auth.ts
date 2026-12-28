import { AuthApiError, createClient } from "@supabase/supabase-js";

// Every call the dashboard makes to Supabase, which it uses only to sign in.
const url = import.meta.env.VITE_SUPABASE_URL ?? "";
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? "";
const isSetUp = url.startsWith("http") && URL.canParse(url) && key !== "";
// createClient throws without an address, which would leave the page blank. With this
// one the sign-in page shows, and says what's missing.
const supabase = isSetUp
  ? createClient(url, key)
  : createClient("https://not-set-up.invalid", "none");

const WRONG_PASSWORD = "That email address or password isn't right.";
const NO_ANSWER =
  "The sign-in service can't be reached. Try again in a minute.";
const NOT_SET_UP =
  "Sign-in isn't set up. Tell the IT team that VITE_SUPABASE_URL or VITE_SUPABASE_PUBLISHABLE_KEY is missing.";
const ENDED =
  "Your sign-in isn't valid any more. Sign in again. If this keeps happening, check that this computer's clock is right, then ask the IT team.";

let ended = false;

// What the sign-in page has to say before anyone uses it, if anything.
export function signInNotice(): string | undefined {
  if (!isSetUp) return NOT_SET_UP;
  return ended ? ENDED : undefined;
}

export async function signIn(email: string, password: string): Promise<void> {
  if (!isSetUp) throw new Error(NOT_SET_UP);
  const { error } = await supabase.auth.signInWithPassword({ email, password });
  if (!error) {
    ended = false;
    return;
  }
  const refused =
    error instanceof AuthApiError && error.code === "invalid_credentials";
  throw new Error(refused ? WRONG_PASSWORD : NO_ANSWER);
}

// Signs out of this browser, and leaves the handler's other sign-ins alone.
export async function signOut(): Promise<void> {
  await supabase.auth.signOut({ scope: "local" });
}

// Signs out because the backend no longer accepts the sign-in, and has the sign-in
// page say so.
export async function endSignIn(): Promise<void> {
  ended = true;
  await signOut();
}

// The session's token, which the client renews before it expires.
export async function accessToken(): Promise<string> {
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? "";
}

// Tells the listener who is signed in, now and whenever it changes: their email
// address, or null for nobody. Returns what stops it.
export function watchSignIn(
  listener: (email: string | null) => void,
): () => void {
  const { data } = supabase.auth.onAuthStateChange((_, session) => {
    listener(session?.user.email ?? null);
  });
  return () => {
    data.subscription.unsubscribe();
  };
}
