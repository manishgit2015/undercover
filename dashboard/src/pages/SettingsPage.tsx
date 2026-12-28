import {
  api,
  type AllowedModel,
  type PlatformSettings,
  type SettingsRecord,
} from "../api";
import { AppearancePanel } from "../components/AppearancePanel";
import { Message } from "../components/Message";
import { NotAllowed } from "../components/NotAllowed";
import { PageHeader } from "../components/PageHeader";
import { SettingsForm } from "../components/SettingsForm";
import { dateTime, money } from "../format";
import { useHandler } from "../handler";
import { changes } from "../settings";
import { useLoad } from "../useLoad";

export function SettingsPage() {
  const handler = useHandler();
  const { data: settings, error, reload } = useLoad(api.getSettings);
  return (
    <>
      <PageHeader title="Settings">
        The limits the claims platform works within. A change applies to the
        next decision and the next improvement round.
      </PageHeader>
      <div className="stack">
        {!handler.can_approve_over_limit && (
          <NotAllowed action="change these settings" />
        )}
        {settings ? (
          <>
            <SettingsForm
              key={settings.current.settings_id}
              settings={settings.current}
              readOnly={!handler.can_approve_over_limit}
              onSaved={reload}
            />
            <Models models={settings.models} />
            <History settings={settings} />
          </>
        ) : (
          <Message error={error} />
        )}
        <AppearancePanel />
      </div>
    </>
  );
}

function Models({ models }: Readonly<{ models: AllowedModel[] }>) {
  return (
    <section className="panel" aria-labelledby="models-title">
      <h2 id="models-title">Models the claim agent may use</h2>
      <p className="panel-lead">
        Our IT team keeps this list, so it can't be changed here. Prices are in
        US dollars per million tokens.
      </p>
      <div className="table-scroll">
        <table className="table" aria-label="Models">
          <thead>
            <tr>
              <th>Model</th>
              <th>Reasoning efforts</th>
              <th className="num">Input price</th>
              <th className="num">Output price</th>
            </tr>
          </thead>
          <tbody>
            {models.map((model) => (
              <tr key={model.model}>
                <td className="mono">{model.model}</td>
                <td>{model.reasoning_efforts.join(", ")}</td>
                <td className="num mono">{money(model.input_price)}</td>
                <td className="num mono">{money(model.output_price)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function History({ settings }: Readonly<{ settings: PlatformSettings }>) {
  const { current, earlier } = settings;
  return (
    <section className="panel" aria-labelledby="history-title">
      <h2 id="history-title">Changes so far</h2>
      {earlier.length === 0 ? (
        <p className="muted">
          No change yet. These are the settings the platform started with.
        </p>
      ) : (
        <div className="table-scroll">
          <table className="table" aria-label="Changes">
            <thead>
              <tr>
                <th>When</th>
                <th>Who</th>
                <th>What changed</th>
              </tr>
            </thead>
            <tbody>
              {[current, ...earlier.slice(0, -1)].map((record, position) => (
                <ChangeRow
                  key={record.settings_id}
                  record={record}
                  before={earlier[position]}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ChangeRow({
  record,
  before,
}: Readonly<{ record: SettingsRecord; before?: SettingsRecord }>) {
  return (
    <tr>
      <td className="nowrap">
        {record.changed_at && dateTime(record.changed_at)}
      </td>
      <td className="nowrap">{record.changed_by}</td>
      <td>
        {before &&
          changes(before, record).map((change) => <p key={change}>{change}</p>)}
      </td>
    </tr>
  );
}
