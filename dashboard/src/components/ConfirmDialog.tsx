import {
  type ReactNode,
  type SyntheticEvent,
  useEffect,
  useId,
  useRef,
} from "react";
import { useSend } from "../useSend";

// Asks before an action that changes the agent or a setting. It stays open with the
// reason when the action is refused.
export function ConfirmDialog({
  title,
  action,
  onConfirm,
  onDone,
  onClose,
  children,
}: Readonly<{
  title: string;
  action: string;
  onConfirm: () => Promise<unknown>;
  onDone: () => void;
  onClose: () => void;
  children: ReactNode;
}>) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const { error, sending, send } = useSend();
  useEffect(() => dialog.current?.showModal(), []);

  const close = () => dialog.current?.close();

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    send(onConfirm(), () => {
      close();
      onDone();
    });
  }

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby={titleId}
      onClose={onClose}
    >
      <form onSubmit={submit}>
        <h2 id={titleId}>{title}</h2>
        {children}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="button" className="button secondary" onClick={close}>
            Cancel
          </button>
          <button type="submit" className="button" disabled={sending}>
            {action}
          </button>
        </div>
      </form>
    </dialog>
  );
}
