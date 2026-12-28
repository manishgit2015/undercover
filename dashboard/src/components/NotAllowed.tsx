import { useHandler } from "../handler";

// Says what the signed-in handler can't do, and why.
export function NotAllowed({ action }: Readonly<{ action: string }>) {
  const handler = useHandler();
  return (
    <p className="not-allowed">
      {handler.name}, you can't {action}. Only a handler who can sign off
      payouts over the approval limit can.
    </p>
  );
}
