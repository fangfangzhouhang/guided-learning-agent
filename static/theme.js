/* Apply the saved palette before the first paint, even on deep links. */
(() => {
  const key = "guided-learning.theme";
  const root = document.documentElement;
  function apply(value) {
    root.dataset.theme = value === "dark" ? "dark" : "light";
    document.querySelectorAll("[data-palette]").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.palette === root.dataset.theme));
    });
  }
  try { apply(localStorage.getItem(key)); } catch { apply("light"); }
  document.addEventListener("DOMContentLoaded", () => {
    apply(root.dataset.theme);
    document.querySelectorAll("[data-palette]").forEach(button => {
      button.addEventListener("click", () => {
        apply(button.dataset.palette);
        try { localStorage.setItem(key, root.dataset.theme); } catch { /* session-only */ }
      });
    });
  });
  window.addEventListener("storage", event => {
    if (event.key === key) apply(event.newValue);
  });
})();
