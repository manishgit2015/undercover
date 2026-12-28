import { type SyntheticEvent, useState } from "react";
import { api } from "../api";
import { useHandler } from "../handler";

// Signs off a held payout as the handler who is signed in.
export function SignOffForm({
  claimId,
  onSignedOff,
}: Readonly<{ claimId: string; onSignedOff: () => void }>) {
  const handler = useHandler();
  const [error, setError] = useState<string>();
  const [sending, setSending] = useState(false);

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setSending(true);
    api.signOff(claimId).then(onSignedOff, (reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Sign-off failed");
      setSending(false);
    });
  }

  return (
    <form className="form" onSubmit={submit}>
      <button type="submit" className="button" disabled={sending}>
        Sign off
      </button>
      <p className="small muted">As {handler.name}</p>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
