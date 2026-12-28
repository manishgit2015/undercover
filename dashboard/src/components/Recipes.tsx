import { useCallback, useState } from "react";
import { api, type Recipe } from "../api";
import { dateTime } from "../format";
import { useLoad } from "../useLoad";
import { Diff } from "./Diff";
import { Message } from "./Message";

// Every version of the recipe the improver follows, newest first.
export function Recipes({ recipes }: Readonly<{ recipes: Recipe[] }>) {
  return (
    <section className="panel" aria-labelledby="recipes-title">
      <h2 id="recipes-title">The improver's recipe</h2>
      <p className="panel-lead">
        What the improver follows in a round. A new version is followed from the
        next round.
      </p>
      <ul className="reads" aria-label="Recipes">
        {recipes.map((recipe) => (
          <RecipeEntry key={recipe.version} recipe={recipe} />
        ))}
      </ul>
    </section>
  );
}

function RecipeEntry({ recipe }: Readonly<{ recipe: Recipe }>) {
  const [open, setOpen] = useState(false);
  return (
    <li>
      <details
        onToggle={(event) => {
          setOpen(event.currentTarget.open);
        }}
      >
        <summary>
          <strong>Version {recipe.version}</strong>{" "}
          <span className="muted small">
            {recipe.approved_by && recipe.approved_at
              ? `Approved by ${recipe.approved_by}, ${dateTime(recipe.approved_at)}`
              : "The first version"}
          </span>
        </summary>
        <p className="prose">{recipe.reason}</p>
        {open && recipe.version > 1 && <WhatChanged version={recipe.version} />}
        <h3 className="spaced">The whole recipe</h3>
        <pre className="instructions">{recipe.recipe}</pre>
      </details>
    </li>
  );
}

function WhatChanged({ version }: Readonly<{ version: number }>) {
  const load = useCallback(() => api.getRecipeDiff(version), [version]);
  const { data: diff, error } = useLoad(load);
  return (
    <>
      <h3 className="spaced">What changed from version {version - 1}</h3>
      {diff ? (
        <Diff
          label={`Changes in version ${String(version)}`}
          lines={diff.lines}
        />
      ) : (
        <Message error={error} />
      )}
    </>
  );
}
