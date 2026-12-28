import type { ReactNode } from "react";
import { Link } from "react-router";

// The top of every page: where it sits, its title and what it's for.
export function PageHeader({
  title,
  parent,
  chip,
  children,
}: Readonly<{
  title: string;
  parent?: { to: string; name: string };
  chip?: ReactNode;
  children?: ReactNode;
}>) {
  return (
    <div className="page-header">
      {parent && (
        <p className="small">
          <Link to={parent.to}>{parent.name}</Link>
        </p>
      )}
      <div className="page-title">
        <h1>{title}</h1>
        {chip}
      </div>
      {children && <p className="lead">{children}</p>}
    </div>
  );
}
