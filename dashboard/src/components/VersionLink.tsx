import { Link } from "react-router";

export function VersionLink({ version }: Readonly<{ version: number }>) {
  return (
    <Link className="nowrap" to={`/configuration/${String(version)}`}>
      Version {version}
    </Link>
  );
}
