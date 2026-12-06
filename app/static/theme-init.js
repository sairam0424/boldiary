// A classic script, loaded before the style sheet so the saved theme is on <html> before the first paint.
// Light is the default: only a saved "dark" turns dark on. Anything else, or storage that throws, stays light.
(function () {
  try {
    if (window.localStorage.getItem("bd-theme") === "dark")
      document.documentElement.setAttribute("data-theme", "dark");
  } catch (error) {
    // storage is blocked (private mode): the page stays light
  }
})();
