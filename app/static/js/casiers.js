// Le plan est remplacé après chaque geste : un casier plus large que l'écran garde sa position de défilement.
const reperes = new Map();
document.addEventListener("htmx:beforeSwap", (event) => {
  if (event.detail.target.id !== "plan") return;
  document.querySelectorAll("#plan .casier").forEach((c) => reperes.set(c.id, c.scrollLeft));
});
document.addEventListener("htmx:afterSwap", (event) => {
  if (event.detail.target.id !== "plan") return;
  document.querySelectorAll("#plan .casier").forEach((c) => (c.scrollLeft = reperes.get(c.id) ?? 0));
});
