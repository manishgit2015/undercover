import { type SyntheticEvent, useState } from "react";
import { api, type SettingsRecord } from "../api";
import {
  type FieldName,
  type Form,
  changes,
  fields,
  fromForm,
  measureNames,
  measures,
  toForm,
  unitLabels,
} from "../settings";
import { ConfirmDialog } from "./ConfirmDialog";

export function SettingsForm({
  settings,
  readOnly,
  onSaved,
}: Readonly<{
  settings: SettingsRecord;
  readOnly: boolean;
  onSaved: () => void;
}>) {
  const [form, setForm] = useState(() => toForm(settings));
  const [asking, setAsking] = useState(false);
  const changed = changes(settings, fromForm(form));

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setAsking(true);
  }

  const input = (name: FieldName) => (
    <NumberInput
      name={name}
      form={form}
      onChange={(value) => {
        setForm((typed) => ({ ...typed, [name]: value }));
      }}
    />
  );
  const labelled = (name: FieldName) => (
    <label>
      {fields[name].label}
      {input(name)}
    </label>
  );

  return (
    <section className="panel" aria-labelledby="settings-title">
      <h2 id="settings-title">Platform settings</h2>
      <form onSubmit={submit}>
        <fieldset className="settings-group" disabled={readOnly}>
          <legend>Payouts</legend>
          <p className="panel-lead">
            The agent holds a payout over the approval limit until a senior
            handler signs it off. A payout already held stays held.
          </p>
          <div className="settings-fields">
            {labelled("payout_approval_limit")}
          </div>
        </fieldset>
        <fieldset className="settings-group" disabled={readOnly}>
          <legend>What a new version must do to be kept</legend>
          <p className="panel-lead">
            It must meet every objective and improve at least one measure by
            more than its noise, and no measure may get worse by more than its
            tolerance. Cost and time are compared as a part of the version
            before.
          </p>
          <div className="table-scroll">
            <table className="table margins" aria-label="The rule">
              <thead>
                <tr>
                  <th>Measure</th>
                  <th>Objective, at least</th>
                  <th>Noise</th>
                  <th>Tolerance</th>
                </tr>
              </thead>
              <tbody>
                {measureNames.map((measure) => (
                  <tr key={measure}>
                    <td>{measures[measure].name}</td>
                    <td>
                      {(measure === "accuracy" || measure === "grade") &&
                        input(`objectives.${measure}`)}
                    </td>
                    <td>{input(`noise.${measure}`)}</td>
                    <td>{input(`tolerance.${measure}`)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </fieldset>
        <fieldset className="settings-group" disabled={readOnly}>
          <legend>Improvement rounds</legend>
          <p className="panel-lead">
            The spending limit covers the improver, its evaluations and the
            judge. Changing how many claim agents work at once changes the time
            each claim takes, so times before and after don't compare.
          </p>
          <div className="settings-fields">
            {labelled("spending_limit")}
            {labelled("agents")}
          </div>
        </fieldset>
        {!readOnly && (
          <div className="actions settings-actions">
            <button
              type="submit"
              className="button"
              disabled={changed.length === 0}
            >
              Save changes
            </button>
            <button
              type="button"
              className="button secondary"
              disabled={changed.length === 0}
              onClick={() => {
                setForm(toForm(settings));
              }}
            >
              Undo changes
            </button>
          </div>
        )}
      </form>
      {asking && (
        <ConfirmDialog
          title="Change the settings?"
          action="Change the settings"
          onConfirm={() => api.changeSettings(fromForm(form))}
          onDone={onSaved}
          onClose={() => {
            setAsking(false);
          }}
        >
          <ul className="plain-list">
            {changed.map((change) => (
              <li key={change}>{change}</li>
            ))}
          </ul>
          <p className="muted">
            The change is recorded with your name. It applies to the next
            decision and the next round.
          </p>
        </ConfirmDialog>
      )}
    </section>
  );
}

function NumberInput({
  name,
  form,
  onChange,
}: Readonly<{
  name: FieldName;
  form: Form;
  onChange: (value: string) => void;
}>) {
  const { label, unit, min, max } = fields[name];
  return (
    <span className="number">
      <input
        type="number"
        aria-label={label}
        min={min}
        max={max}
        step={unit === "agents" ? 1 : "any"}
        required
        value={form[name]}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
      <span className="unit">{unitLabels[unit]}</span>
    </span>
  );
}
