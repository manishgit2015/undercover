// What a page shows while it has no data: that it's loading, or why it couldn't load
// and what to do.
export function Message({ error }: Readonly<{ error?: Error }>) {
  if (!error)
    return (
      <p className="message" role="status">
        Loading...
      </p>
    );
  return (
    <div className="message">
      <p role="alert">{error.message}</p>
      <p>
        Refresh the page to try again. If it keeps happening, tell the IT team
        that the claims platform isn't answering.
      </p>
    </div>
  );
}
