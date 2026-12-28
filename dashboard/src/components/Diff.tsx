import type { DiffLine } from "../api";

const signs = { added: "+", removed: "\u2212", same: "", gap: "" };

// What changed in a text, with a sign as well as a color.
export function Diff({
  label,
  lines,
}: Readonly<{ label: string; lines: DiffLine[] }>) {
  if (lines.length === 0) return <p className="muted">The text is the same.</p>;
  return (
    <div className="diff">
      <table aria-label={label}>
        <tbody>
          {lines.map((line, position) => (
            <tr key={position} className={`diff-${line.kind}`}>
              <td className="diff-line">{line.old_line}</td>
              <td className="diff-line">{line.new_line}</td>
              <td className="diff-sign">{signs[line.kind]}</td>
              <td className="diff-text">
                {line.kind === "gap" ? "Unchanged lines" : line.text}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
