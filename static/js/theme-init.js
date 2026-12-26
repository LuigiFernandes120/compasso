/*
 * Tema salvo, aplicado antes da primeira pintura (evita o "flash" do tema errado).
 *
 * É carregado sem `defer` no começo do <head>: o navegador espera por ele. Fica num arquivo,
 * e não embutido na página, para a política de conteúdo proibir scripts embutidos
 * (apps/core/middleware.py). O resto da lógica está em theme.js.
 */
(function () {
  var pref = "auto";
  try { pref = localStorage.getItem("compasso-theme") || "auto"; } catch (e) {}
  if (pref !== "light" && pref !== "dark") {
    pref = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.documentElement.setAttribute("data-bs-theme", pref);
})();
