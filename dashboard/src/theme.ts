// The appearance, which each browser remembers. index.html applies the choice before
// the page is drawn, so the key there must be the same.
export type Theme = "light" | "dark" | "computer";

const KEY = "undercover-theme";

export function savedTheme(): Theme {
  const saved = localStorage.getItem(KEY);
  return saved === "light" || saved === "dark" ? saved : "computer";
}

export function chooseTheme(theme: Theme) {
  if (theme === "computer") {
    localStorage.removeItem(KEY);
    delete document.documentElement.dataset.theme;
  } else {
    localStorage.setItem(KEY, theme);
    document.documentElement.dataset.theme = theme;
  }
}
