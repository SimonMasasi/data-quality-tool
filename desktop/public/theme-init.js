// Applies the saved theme before the app bundle loads, so dark mode starts dark
// instead of flashing light. A plain file rather than an inline script because
// the production CSP only allows scripts from 'self'.
// Keep the key and rules in step with src/lib/theme.ts.
(function () {
  try {
    var saved = localStorage.getItem("dq.theme");
    var dark = saved === "dark" || (saved !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    if (dark) document.documentElement.classList.add("dark");
  } catch (e) {
    // Fall back to light; the app applies the theme again when it starts.
  }
})();
