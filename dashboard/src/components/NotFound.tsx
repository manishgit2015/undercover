import { Link } from "react-router";
import { PageHeader } from "./PageHeader";

// Says that there's nothing at this address, and where to go instead.
export function NotFound({
  what,
  parent,
}: Readonly<{ what: string; parent: { to: string; name: string } }>) {
  return (
    <PageHeader title={`${what} not found`}>
      There's nothing at this address.{" "}
      <Link to={parent.to}>Go to {parent.name}</Link>
    </PageHeader>
  );
}
