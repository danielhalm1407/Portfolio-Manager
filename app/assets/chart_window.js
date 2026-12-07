(function () {
  var node = document.getElementById("popout-chart");
  if (!node) return; // Dash also discovers assets on the dashboard.
  var saved = JSON.parse(sessionStorage.getItem("console.popout") || "null");
  if (!saved) { node.textContent = "Open a chart using Expand on the dashboard."; return; }
  document.getElementById("popout-title").textContent = saved.title;
  document.title = saved.title;
  var loader = document.createElement("script");
  loader.src = saved.plotlySrc;
  loader.onload = function () {
    delete saved.layout.width;
    delete saved.layout.height;
    saved.layout.autosize = true;
    Plotly.newPlot(node, saved.data, saved.layout, {responsive:true, displaylogo:false, scrollZoom:true});
  };
  loader.onerror = function () { node.textContent = "Could not load the local chart library. Reopen from the dashboard."; };
  document.head.appendChild(loader);
})();
