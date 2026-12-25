const models = JSON.parse(document.getElementById("models")?.textContent || "{}");
const byBody = JSON.parse(document.getElementById("by-body")?.textContent || "{}");
const car = document.querySelector("#id_car_key");
function showOptions(reset) {
  const model = models[car.value];
  document.querySelector("#years").textContent = model ? model.year_from + " — " + model.year_to : "";
  const codes = byBody[car.value] || [];
  for (const select of document.querySelectorAll(".option select")) {
    if (reset) select.value = "";
    select.closest(".option").hidden = !codes.includes(select.name.slice(3));
  }
  const head = document.querySelector("#id_head_unit");
  if (reset) head.value = "";
  for (const option of head.options) {
    option.hidden = Boolean(option.value && model && !codes.includes(option.value));
  }
  document.querySelector("#equipment").hidden = !codes.length;
}
if (car) {
  showOptions(false);
  car.addEventListener("change", () => showOptions(true));
}
for (const range of document.querySelectorAll("input[type=range]")) {
  const update = () => {
    const value = Math.round(range.value * 100) + "%";
    range.nextElementSibling.value = value;
    range.style.setProperty("--fill", value);
  };
  range.addEventListener("input", update);
  update();
}
document.querySelector('a[href="#how"]').onclick = () => document.querySelector("#how").open = true;
document.querySelector("#rank")?.addEventListener("submit", () => {
  document.querySelector(".primary").textContent = "Подбираем…";
});
