// Applies the saved light/dark choice before the page paints, so it never flashes.
// Loaded without "defer" in <head>; a file rather than inline so the Content Security
// Policy can forbid inline scripts.
try {
  var savedTheme = localStorage.getItem("anvil-theme");
  if (savedTheme) document.documentElement.dataset.theme = savedTheme;
} catch (e) { /* storage may be blocked */ }
