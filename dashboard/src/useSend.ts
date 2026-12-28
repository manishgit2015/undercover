import { useState } from "react";

// Sends something to the backend once at a time, and keeps the reason if it's refused.
export function useSend() {
  const [error, setError] = useState<string>();
  const [sending, setSending] = useState(false);

  function send(request: Promise<unknown>, onSent: () => void) {
    setSending(true);
    setError(undefined);
    request
      .then(onSent, (reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "It wasn't sent");
      })
      .finally(() => {
        setSending(false);
      });
  }
  return { error, sending, send };
}
