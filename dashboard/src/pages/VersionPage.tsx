import { useCallback } from "react";
import { useParams } from "react-router";
import { api } from "../api";
import { VersionChip } from "../components/Chips";
import { ConfigurationDiffView } from "../components/ConfigurationDiffView";
import { Message } from "../components/Message";
import { NotFound } from "../components/NotFound";
import { PageHeader } from "../components/PageHeader";
import { VersionFacts } from "../components/VersionFacts";
import { useLoad } from "../useLoad";

const parent = { to: "/configuration", name: "Configuration" };

export function VersionPage() {
  const { version: wanted = "" } = useParams();
  const { data: versions, error } = useLoad(api.listConfigurations);
  if (!versions) return <Message error={error} />;
  const version = versions.find((v) => String(v.version) === wanted);
  if (!version)
    return (
      <NotFound
        what="Version"
        parent={{ ...parent, name: "the configuration" }}
      />
    );

  return (
    <>
      <PageHeader
        title={`Version ${String(version.version)}`}
        parent={parent}
        chip={<VersionChip version={version} />}
      >
        One version of what the claim agent works from, and what it changed.
      </PageHeader>
      <div className="stack">
        <section className="panel" aria-labelledby="about-title">
          <h2 id="about-title">About this version</h2>
          <VersionFacts version={version} />
        </section>
        {version.based_on !== null && (
          <WhatChanged
            key={version.version}
            version={version.version}
            basedOn={version.based_on}
          />
        )}
        <section className="panel" aria-labelledby="instructions-title">
          <h2 id="instructions-title">Instructions</h2>
          <pre className="instructions scroll-box">{version.instructions}</pre>
        </section>
      </div>
    </>
  );
}

function WhatChanged({
  version,
  basedOn,
}: Readonly<{ version: number; basedOn: number }>) {
  const load = useCallback(() => api.getConfigurationDiff(version), [version]);
  const { data: diff, error } = useLoad(load);
  return (
    <section className="panel" aria-labelledby="diff-title">
      <h2 id="diff-title">What changed from version {basedOn}</h2>
      {diff ? <ConfigurationDiffView diff={diff} /> : <Message error={error} />}
    </section>
  );
}
