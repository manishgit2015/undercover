import { type SyntheticEvent, useState } from "react";
import { signIn, signInNotice } from "../auth";

export function SignInPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(signInNotice);
  const [sending, setSending] = useState(false);

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setSending(true);
    setError(undefined);
    signIn(email, password).catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Sign-in failed");
      setSending(false);
    });
  }

  return (
    <main className="sign-in">
      <form className="panel sign-in-form" onSubmit={submit}>
        <p className="brand">
          UnderCover <span className="tagline">claims platform</span>
        </p>
        <h1>Sign in</h1>
        <label>
          Email address
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
            }}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
          />
        </label>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="button" disabled={sending}>
          {sending ? "Signing in..." : "Sign in"}
        </button>
        <p className="small muted">
          For UnderCover's claims handlers. If you can't sign in, ask the IT
          team.
        </p>
      </form>
    </main>
  );
}
