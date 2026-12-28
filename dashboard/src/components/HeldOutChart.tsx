import type { ConfigurationVersion, Objectives, VersionScores } from "../api";
import { grade, percent, versionState } from "../format";

const LEFT = 48;
const TOP = 24;
const PLOT = 130;
const SLOT = 96;
const BAR = 24;
const NAMES = 44;
const LIMIT_LABEL = 130;
const FEWEST_SLOTS = 3;

interface Bar {
  version: number;
  state: string;
  value: number | null;
}

// Each version's scores on the held-out claims. Accuracy and grade have different
// units, so they're two charts.
export function HeldOutChart({
  scores,
  versions,
  objectives,
}: Readonly<{
  scores: VersionScores[];
  versions: ConfigurationVersion[];
  objectives: Objectives;
}>) {
  const bars = (measure: "accuracy" | "grade"): Bar[] =>
    scores.flatMap(({ version, held_out: heldOut }) => {
      const found = versions.find((v) => v.version === version);
      return heldOut && found
        ? [{ version, state: versionState(found)[1], value: heldOut[measure] }]
        : [];
    });
  if (bars("accuracy").length === 0)
    return (
      <p className="muted">
        No version has been scored in a round yet. A round scores the current
        version first.
      </p>
    );
  return (
    <div className="charts">
      <BarChart
        title="Accuracy"
        bars={bars("accuracy")}
        ticks={[0, 0.5, 1]}
        objective={objectives.accuracy}
        show={(value) => (value === null ? "Not scored" : percent(value))}
      />
      <BarChart
        title="Grade, of 3"
        bars={bars("grade")}
        ticks={[0, 1, 2, 3]}
        objective={objectives.grade}
        show={grade}
      />
    </div>
  );
}

function BarChart({
  title,
  bars,
  ticks,
  objective,
  show,
}: Readonly<{
  title: string;
  bars: Bar[];
  ticks: number[];
  objective: number;
  show: (value: number | null) => string;
}>) {
  const most = ticks.at(-1) ?? 1;
  const y = (value: number) => TOP + PLOT * (1 - value / most);
  const right = LEFT + SLOT * Math.max(bars.length, FEWEST_SLOTS);
  const width = right + LIMIT_LABEL;
  const height = TOP + PLOT + NAMES;
  const spoken = bars.map(
    (bar) => `version ${String(bar.version)} ${show(bar.value)}`,
  );
  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      <div className="table-scroll">
        <svg
          role="img"
          aria-label={`${title} on the held-out set: ${spoken.join(", ")}. The objective is ${show(objective)}.`}
          width={width}
          height={height}
          viewBox={`0 0 ${String(width)} ${String(height)}`}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line
                className="chart-grid"
                x1={LEFT}
                x2={right}
                y1={y(tick)}
                y2={y(tick)}
              />
              <text
                className="chart-tick"
                x={LEFT - 8}
                y={y(tick)}
                textAnchor="end"
                dominantBaseline="middle"
              >
                {tick <= 1 && most === 1 ? percent(tick) : tick}
              </text>
            </g>
          ))}
          {bars.map((bar, position) => (
            <Column
              key={bar.version}
              bar={bar}
              middle={LEFT + SLOT * (position + 0.5)}
              top={y(bar.value ?? 0)}
              label={show(bar.value)}
            />
          ))}
          <line
            className="chart-objective"
            x1={LEFT}
            x2={right}
            y1={y(objective)}
            y2={y(objective)}
          />
          <text
            className="chart-tick"
            x={right + 8}
            y={y(objective)}
            dominantBaseline="middle"
          >
            Objective {show(objective)}
          </text>
        </svg>
      </div>
    </figure>
  );
}

const ROUND = 4;

function Column({
  bar,
  middle,
  top,
  label,
}: Readonly<{ bar: Bar; middle: number; top: number; label: string }>) {
  const base = TOP + PLOT;
  const height = base - top;
  const corner = Math.min(ROUND, height);
  const left = middle - BAR / 2;
  const outline = [
    `M${String(left)} ${String(base)}`,
    `v${String(corner - height)}`,
    `q0 ${String(-corner)} ${String(corner)} ${String(-corner)}`,
    `h${String(BAR - 2 * corner)}`,
    `q${String(corner)} 0 ${String(corner)} ${String(corner)}`,
    `V${String(base)}z`,
  ].join("");
  return (
    <g className="chart-column">
      <title>{`Version ${String(bar.version)}, ${bar.state}: ${label}`}</title>
      <rect
        className="chart-hit"
        x={middle - SLOT / 2}
        y={TOP}
        width={SLOT}
        height={PLOT + NAMES}
      />
      {height > 0 && <path d={outline} />}
      <text className="chart-value" x={middle} y={top - 7} textAnchor="middle">
        {label}
      </text>
      <text x={middle} y={base + 18} textAnchor="middle">
        Version {bar.version}
      </text>
      <text className="chart-tick" x={middle} y={base + 35} textAnchor="middle">
        {bar.state}
      </text>
    </g>
  );
}
