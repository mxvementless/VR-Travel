(() => {
  const node = document.getElementById("panorama-viewer");
  const scenes = JSON.parse(document.getElementById("vr-scenes-data").textContent);
  const controls = [...document.querySelectorAll("[data-scene-id]")];
  const label = document.getElementById("panorama-demo");
  const viewer = pannellum.viewer(node, {
    default: { firstScene: node.dataset.firstScene, sceneFadeDuration: 450, autoLoad: true, escapeHTML: true },
    scenes,
  });
  controls.forEach((button) => {
    button.addEventListener("click", () => viewer.loadScene(button.dataset.sceneId));
  });
  viewer.on("scenechange", (id) => {
    controls.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.sceneId === id)));
    label.hidden = controls.find((button) => button.dataset.sceneId === id)?.dataset.demo !== "yes";
  });
})();
