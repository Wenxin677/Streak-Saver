// Registers the service worker, only on https or localhost. Fails silently.
(function () {
  if (!("serviceWorker" in navigator)) return;
  var host = location.hostname;
  var local = host === "localhost" || host === "127.0.0.1" || host === "[::1]";
  if (location.protocol !== "https:" && !local) return;
  try {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {});
  } catch (e) {}
})();
