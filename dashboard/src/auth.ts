import { AuthApiError, createClient } from "@supabase/supabase-js";

// Every call the dashboard makes to Supabase, which it uses only to sign in.
const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY,
);

const WRONG_PASSWORD = "That email address or password isn't right.";
const NO_ANSWER =
  "The sign-in service can't be reached. Try again in a minute.";

export async function signIn(email: string, password: string): Promise<void> {
  const { error } = await supabase.auth.signInWithPassword({ email, password });
  if (!error) return;
  const refused =
    error instanceof AuthApiError && error.code === "invalid_credentials";
  throw new Error(refused ? WRONG_PASSWORD : NO_ANSWER);
}

// Signs out of this browser, and leaves the handler's other sign-ins alone.
export async function signOut(): Promise<void> {
  await supabase.auth.signOut({ scope: "local" });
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
