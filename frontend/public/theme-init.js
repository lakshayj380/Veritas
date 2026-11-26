// Apply the saved preference before the application renders, under the existing CSP.
try {
  const appearance = localStorage.getItem("medshield-appearance");
  document.documentElement.dataset.theme = appearance === "light" || appearance === "dark"
    ? appearance : (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
} catch {
  document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}
