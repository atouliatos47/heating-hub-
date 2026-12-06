// Light or dark screen.
//
// This file is loaded at the very top of every page, before the page is drawn.
// If we waited until the end, the page would first show in light colours,
// then jump to dark - an ugly flash.
//
// Each phone remembers its own choice in "localStorage" (a small store inside
// the browser). So each person can choose what they like.

// The colour of the iPhone's top bar for each theme (same as the page background)
const THEME_COLOURS = { light: "#f3ecdf", dark: "#2a1e17" };

function getTheme() {
  try {
    return localStorage.getItem("theme") === "dark" ? "dark" : "light";
  } catch (error) {
    return "light";                 // some private browsing modes block localStorage
  }
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;      // the CSS reacts to data-theme="dark"
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", THEME_COLOURS[theme]);
}

function saveTheme(theme) {
  try {
    localStorage.setItem("theme", theme);
  } catch (error) {
    // Can't save. The choice still works until the page is closed.
  }
  applyTheme(theme);
}

applyTheme(getTheme());
