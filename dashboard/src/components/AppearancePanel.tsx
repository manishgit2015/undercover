import { useState } from "react";
import { type Theme, chooseTheme, savedTheme } from "../theme";

const themes: Record<Theme, string> = {
  light: "Light",
  dark: "Dark",
  computer: "Same as the computer",
};

export function AppearancePanel() {
  const [theme, setTheme] = useState(savedTheme);
  return (
    <section className="panel" aria-labelledby="appearance-title">
      <h2 id="appearance-title">Appearance</h2>
      <p className="panel-lead">Kept in this browser, for you only.</p>
      <div className="choices" role="radiogroup" aria-label="Appearance">
        {(Object.keys(themes) as Theme[]).map((name) => (
          <label key={name}>
            <input
              type="radio"
              name="theme"
              checked={theme === name}
              onChange={() => {
                chooseTheme(name);
                setTheme(name);
              }}
            />
            {themes[name]}
          </label>
        ))}
      </div>
    </section>
  );
}
