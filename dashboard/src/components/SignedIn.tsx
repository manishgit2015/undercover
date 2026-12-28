import { type ReactNode, useEffect, useState } from "react";
import { api } from "../api";
import { signOut, watchSignIn } from "../auth";
import { HandlerContext } from "../handler";
import { SignInPage } from "../pages/SignInPage";
import { useLoad } from "../useLoad";
import { Message } from "./Message";

// Shows its children to a signed-in handler, and the sign-in page to anyone else.
export function SignedIn({ children }: Readonly<{ children: ReactNode }>) {
  const [email, setEmail] = useState<string | null>();
  useEffect(() => watchSignIn(setEmail), []);

  if (email === undefined) return null;
  if (email === null) return <SignInPage />;
  return <ForHandler key={email}>{children}</ForHandler>;
}

function ForHandler({ children }: Readonly<{ children: ReactNode }>) {
  const { data: handler, error, reload } = useLoad(api.getSignedInHandler);
  if (handler)
    return <HandlerContext value={handler}>{children}</HandlerContext>;
  return (
    <main className="page">
      <Message error={error} />
      {error && (
        <div className="actions">
          <button type="button" className="button" onClick={reload}>
            Try again
          </button>
          <button
            type="button"
            className="button secondary"
            onClick={() => void signOut()}
          >
            Sign out
          </button>
        </div>
      )}
    </main>
  );
}
