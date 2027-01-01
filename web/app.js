import { icon } from "./icons.js";
import { difference, mentioned, scoreVersion, substituteIndex, suggest } from "./matching.js";

const TYPE_ICONS = {
  "verduras": ["root", "#ea7f24", "#5a9e3a"],
  "frutas": ["avocado", "#3f6b2e", "#cfe08a"],
  "carnes": ["steak", "#b5392f", "#e8a79a"],
  "pescados y mariscos": ["fish", "#6a8fae", "#d3dfe6"],
  "lácteos y huevos": ["cheese", "#f0b93a", "#f8d877"],
  "granos, pastas y panes": ["bread", "#c9823a", "#f3dfb0"],
  "legumbres y tofu": ["beans", "#a5452f", "#7a2a1c"],
  "hierbas y especias": ["leaf", "#4f9a3c", "#2f6b28"],
  "salsas y condimentos": ["bottle", "#3a211a", "#c0392b"],
  "dulces y frutos secos": ["jar", "#eba52a", "#b5702a"],
  "bebidas y licores": ["glass", "#e8a56a", "#fbeed0"],
};
const PLURALS = { unidad: "unidades", pizca: "pizcas", "puñado": "puñados" };
const NO_PLURAL = new Set(["g", "kg", "ml", "l", "oz", "lb", "cm"]);
const NOTE_KINDS = { tecnica: "Técnica", razon: "Por qué", error: "Ojo", sustitucion: "Cambio", conservacion: "Conservación", dato: "Dato" };
const STANDINGS = { aparece: "aparece en el video", recomendada: "recomendada", publicidad: "publicidad" };
const FRACTIONS = [[0.25, "¼"], [0.33, "⅓"], [0.5, "½"], [0.67, "⅔"], [0.75, "¾"]];

const $ = (selector) => document.querySelector(selector);
const view = $("#view"), tray = $("#tray"), pot = $("#pot"), status = $("#status");
const esc = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const fold = (text) => text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");
const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;

const data = await (await fetch("data.json")).json();
const staples = new Set(data.staples);
const credits = substituteIndex(data.substitutes);
const icons = new Map(data.types.flatMap((t) => t.ingredients.map((i) => [i.name, i.icon])));
const dishesById = new Map(data.dishes.map((d, n) => [d.id, { ...d, number: n + 1 }]));
const uses = new Map();
for (const dish of data.dishes) {
  for (const name of new Set(dish.versions.flatMap((v) => v.ingredients.map((i) => i.name)))) {
    uses.set(name, (uses.get(name) ?? 0) + 1);
  }
}
const types = data.types
  .map((t) => ({ name: t.name, ingredients: t.ingredients.filter((i) => !staples.has(i.name)).sort((a, b) => uses.get(b.name) - uses.get(a.name)) }))
  .filter((t) => t.ingredients.length);

const held = new Set(load("held").filter((name) => icons.has(name)));
/** Ingredient → version of a dish → the amount it asks for. What is already bought is not kept here: it is what `held` has. */
const shopping = new Map(load("shopping").filter(([name]) => icons.has(name)).map(([name, amounts]) => [name, new Map(amounts)]));
const ui = { type: types[0].name, query: "", last: null, dishQuery: "", kind: null };

function load(key) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? [];
  } catch {
    return [];
  }
}
function save() {
  try {
    localStorage.setItem("held", JSON.stringify([...held]));
    localStorage.setItem("shopping", JSON.stringify([...shopping].map(([name, amounts]) => [name, [...amounts]])));
  } catch {
    // Private browsing: the selection and the list last until the page closes.
  }
}

/** After every change of the selection or the list, because the number to buy depends on both. */
function update() {
  save();
  drawToBuy();
}

// Pantry

function pantry() {
  view.innerHTML = `${banner()}
    <div class="tabs" role="tablist" aria-label="Tipos de alimento"></div>
    <div class="bar"><h1></h1><input class="search" type="search" placeholder="Buscar" aria-label="Buscar ingrediente" value="${esc(ui.query)}"></div>
    <ul class="grid"></ul><p class="note">La sal, el agua y el aceite se dan por hechos.</p>`;
  view.querySelector(".search").addEventListener("input", (event) => {
    ui.query = event.target.value;
    drawGrid();
  });
  drawGrid();
}

function drawGrid() {
  const query = fold(ui.query.trim());
  view.querySelector(".tabs").innerHTML = types
    .map((t) => {
      const chosen = t.ingredients.filter((i) => held.has(i.name)).length;
      return `<button role="tab" data-type="${esc(t.name)}" aria-selected="${!query && t.name === ui.type}" aria-label="${esc(t.name)}">
        ${icon(TYPE_ICONS[t.name], 34)}${chosen ? `<span class="count">${chosen}</span>` : ""}</button>`;
    })
    .join("");
  const shown = query
    ? types.flatMap((t) => t.ingredients).filter((i) => fold(i.name).includes(query))
    : types.find((t) => t.name === ui.type).ingredients;
  view.querySelector("h1").textContent = query ? "Resultados" : ui.type;
  view.querySelector(".grid").innerHTML =
    shown
      .map((i) => `<li><button class="slot" data-ingredient="${esc(i.name)}" aria-pressed="${held.has(i.name)}">${icon(i.icon, 52)}<span>${esc(i.name)}</span></button></li>`)
      .join("") || "<li>Nada con ese nombre.</li>";
}

function drawTray() {
  const onPantry = route().page === "pantry";
  tray.hidden = !onPantry || (!held.size && !ui.last);
  if (tray.hidden) return;
  const preview = ui.last
    ? `${icon(icons.get(ui.last), 40)}<div><b>${esc(ui.last)}</b><small>${count(uses.get(ui.last), "plato lo usa", "platos lo usan")}</small></div>`
    : `<div><b>${count(held.size, "ingrediente elegido", "ingredientes elegidos")}</b></div>`;
  tray.innerHTML = `<div class="inner"><div class="preview">${preview}${held.size ? '<button class="clear">Vaciar</button>' : ""}</div>
    ${held.size ? `<div class="held"><ul aria-label="Ingredientes elegidos">${[...held].reverse().map((name) => `<li><button data-ingredient="${esc(name)}" aria-label="Quitar ${esc(name)}">${icon(icons.get(name), 36)}</button></li>`).join("")}</ul>
    <button class="cook">Cocinar</button></div>` : ""}</div>`;
}

function toggle(name) {
  held.has(name) ? held.delete(name) : held.add(name);
  ui.last = name;
  update();
  const slot = view.querySelector(`.slot[data-ingredient="${CSS.escape(name)}"]`);
  slot?.setAttribute("aria-pressed", held.has(name));
  const tab = types.find((t) => t.ingredients.some((i) => i.name === name));
  const button = view.querySelector(`[data-type="${CSS.escape(tab.name)}"]`);
  const chosen = tab.ingredients.filter((i) => held.has(i.name)).length;
  button?.querySelector(".count")?.remove();
  if (chosen) button?.insertAdjacentHTML("beforeend", `<span class="count">${chosen}</span>`);
  status.textContent = `${name} ${held.has(name) ? "elegido" : "quitado"}. ${count(held.size, "ingrediente", "ingredientes")}.`;
  drawTray();
}

// Suggestions

async function cook() {
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const drops = [...held].slice(-7);
    pot.innerHTML = `<div class="scene">${icon(["d-pot", "#c98b42", "#3a3f45"], 192)}${drops
      .map((name, n) => `<span class="drop" style="--n:${n};--x:${(n - (drops.length - 1) / 2) * 2.6}rem">${icon(icons.get(name), 48)}</span>`)
      .join("")}<p>Cocinando…</p></div>`;
    pot.hidden = false;
    await new Promise((done) => {
      const timer = setTimeout(done, 1500);
      pot.onclick = () => (clearTimeout(timer), done());
    });
    pot.hidden = true;
  }
  location.hash = "#/cocinar";
}

function suggestions() {
  const found = suggest(data, held).slice(0, 40);
  const ready = found.filter((s) => !s.missing.length);
  const close = found.filter((s) => s.missing.length);
  const section = (title, list) => (list.length ? `<h2 class="group">${title}</h2><ul class="dishes">${list.map(suggestionRow).join("")}</ul>` : "");
  view.innerHTML = `${banner()}<a class="back" href="#/">‹&nbsp; Cambiar ingredientes</a>
    <div class="bar"><h1>Con lo que tienes</h1></div>
    ${section("Para cocinar ahora", ready)}${section("Te falta algo", close)}
    ${found.length ? "" : `<div class="empty">${icon(["d-pot", "#c98b42", "#3a3f45"], 120)}<p>Ningún plato tiene como base lo que elegiste. Prueba con una carne, una verdura o un grano.</p></div>`}`;
}

function suggestionRow({ dish, index, missing, swaps, have }) {
  const total = missing.length + swaps.length + have.length;
  const shown = missing.slice(0, 5).map(esc).join(", ") + (missing.length > 5 ? ` y ${missing.length - 5} más` : "");
  return `<li><a href="#/cocinar/${dish.id}${index ? `/${index}` : ""}">${icon(dish.icon, 72)}<div>
    <h2>${esc(dish.name)}</h2>
    <p class="meta">Tienes ${have.length + swaps.length} de ${total}</p>
    ${missing.length ? `<p class="missing"><span class="lack">Falta:</span> ${shown}</p>` : ""}
    ${swaps.map((s) => `<p class="swapped"><span class="swap">Cambio:</span> ${esc(s.have)} por ${esc(s.wanted)}</p>`).join("")}
  </div></a></li>`;
}

// Cookbook

function cookbook() {
  const kinds = [...new Set(data.dishes.map((d) => d.kind))];
  view.innerHTML = `${banner()}<div class="bar"><h1>Recetario</h1><input class="search" type="search" placeholder="Buscar" aria-label="Buscar plato" value="${esc(ui.dishQuery)}"></div>
    <div class="filters" role="group" aria-label="Tipo de plato">${["todo", ...kinds].map((k) => `<button data-kind="${esc(k)}">${esc(k)}</button>`).join("")}</div>
    <p class="note" id="total"></p><ul class="dishes"></ul>
    <footer>Cada receta enlaza el video de donde sale.</footer>`;
  view.querySelector(".search").addEventListener("input", (event) => {
    ui.dishQuery = event.target.value;
    drawDishes();
  });
  drawDishes();
}

function drawDishes() {
  const query = fold(ui.dishQuery.trim());
  const shown = [...dishesById.values()].filter(
    (d) => (!ui.kind || d.kind === ui.kind) && (!query || fold([d.name, ...d.versions.map((v) => v.title)].join(" ")).includes(query)),
  );
  for (const button of view.querySelectorAll("[data-kind]")) {
    button.setAttribute("aria-pressed", button.dataset.kind === (ui.kind ?? "todo"));
  }
  $("#total").textContent = count(shown.length, "plato", "platos");
  view.querySelector(".dishes").innerHTML = shown
    .map((d) => {
      const names = [...new Set(d.versions[0].ingredients.filter((i) => !staples.has(i.name)).sort((a, b) => b.main - a.main).map((i) => i.name))];
      return `<li><a href="#/recetas/${d.id}">${icon(d.icon, 72)}<div><h2>${esc(d.name)}</h2>
        ${d.versions.length > 1 ? `<p class="meta">${count(d.versions.length - 1, "variación", "variaciones")}</p>` : ""}
        <div class="materials">${names.slice(0, 7).map((n) => icon(icons.get(n), 27)).join("")}</div></div></a></li>`;
    })
    .join("");
}

// Recipe

function amount({ quantity, max, unit }) {
  if (quantity === null) return unit ?? "";
  const number = max ? `${decimal(quantity)} a ${decimal(max)}` : decimal(quantity);
  if (!unit) return number;
  const plural = (max ?? quantity) > 1 && !NO_PLURAL.has(unit);
  return `${number} ${plural ? (PLURALS[unit] ?? `${unit}s`) : unit}`;
}

function decimal(value) {
  const whole = Math.floor(value), rest = value - whole;
  const fraction = FRACTIONS.find(([f]) => Math.abs(rest - f) < 0.01);
  if (fraction) return `${whole || ""}${fraction[1]}`;
  return value.toLocaleString("es-CL", { maximumFractionDigits: 2 });
}

const amountText = (ingredient) => amount(ingredient) || "sin cantidad";

/** One row per ingredient. `extra` gives the lines that a page adds under a name, and `added` the names to highlight. */
function ingredientRows(ingredients, extra = () => "", added = []) {
  return ingredients
    .map((i) => {
      const detail = [amountText(i), i.preparation, i.optional && "opcional"].filter(Boolean).map(esc).join(" · ");
      const isNew = added.includes(i.name);
      return `<li${isNew ? ' class="added"' : ""}>${icon(icons.get(i.name), 44)}<div><b>${esc(i.name)}</b><small>${detail}</small>${isNew ? '<small class="tag">se agrega</small>' : ""}${extra(i.name)}</div></li>`;
    })
    .join("");
}

const listed = (names) => names.map(esc).join(", ");

/** What the selection covers of a version. Null when nothing is selected, because everything would be missing. */
function coverage(version) {
  if (!held.size) return null;
  const { have, swaps, missing } = scoreVersion(version, held, staples, credits);
  const swapped = new Map(swaps.map((s) => [s.wanted, `<small><span class="swap">Cambio:</span> ${esc(s.have)}</small>`]));
  return {
    owned: have.length + swaps.length,
    total: have.length + swaps.length + missing.length,
    swaps: swapped,
    tags: new Map([
      ...have.map((name) => [name, '<small class="swap">Tienes</small>']),
      ...swapped,
      ...missing.map((name) => [name, '<small class="lack">Falta</small>']),
    ]),
  };
}

function recipe({ section, id, version }) {
  const dish = dishesById.get(id);
  const current = dish?.versions[version];
  if (!current) {
    view.innerHTML = `<div class="empty"><h1>Esa receta no está</h1><a href="#/recetas">Volver al recetario</a></div>`;
    return;
  }
  const base = dish.versions[0];
  const { adds, drops } = difference(base, current, staples);
  const link = (n) => `#/${section}/${id}${n ? `/${n}` : ""}`;
  const covered = coverage(current);
  const facts = [covered && `Tienes ${covered.owned} de ${covered.total}`, current.servings && count(current.servings, "porción", "porciones"), current.minutes && `${current.minutes} min`].filter(Boolean);
  const others = dish.versions.map((v, n) => ({ v, n })).filter(({ n }) => n !== version);

  view.innerHTML = `${banner()}<a class="back" href="#/${section}">‹&nbsp; ${section === "cocinar" ? "Con lo que tienes" : "Recetario"}</a>
  <article class="card">
    <header>
      <span class="number">${dish.number}</span><h1>${esc(dish.name)}</h1>
      ${icon(dish.icon, 148)}
      ${version ? `<p><b>Variación:</b> ${esc(current.title)}</p>` : ""}
      <p>${esc(current.summary)}</p>
      ${facts.length ? `<p class="facts">${facts.map((f) => `<span>${f}</span>`).join("")}</p>` : ""}
    </header>
    ${dish.versions.length > 1 ? `<div class="versions" role="group" aria-label="Versiones">${dish.versions.map((_, n) => `<a href="${link(n)}" ${n === version ? 'aria-current="true"' : ""}>${n ? `Variación ${n}` : "Base"}</a>`).join("")}</div>` : ""}
    ${current.incomplete ? '<p class="warning">El video deja la receta completa en otro sitio. Aquí está solo lo que muestra.</p>' : ""}
    <h2 class="rule">Ingredientes</h2>
    <ul class="ingredients">${ingredientRows(current.ingredients, (name) => covered?.tags.get(name) ?? "", adds)}</ul>
    <div class="shop">${shopAction(dish, version)}</div>
    ${version && drops.length ? `<p class="note meta">No lleva ${listed(drops)}.</p>` : ""}
    ${current.steps.length ? `<h2 class="rule">Preparación</h2>
      <a class="action" href="${cookLink(section, id, version, 1)}">Cocinar paso a paso</a><ol class="steps">${current.steps.map((s) => `<li><span>${esc(s)}</span></li>`).join("")}</ol>` : ""}
    ${current.notes.length ? `<h2 class="rule">Consejos del video</h2><ul class="tips">${current.notes.map((n) => `<li class="${esc(n.kind)}"><b>${esc(NOTE_KINDS[n.kind])}</b> ${esc(n.text)}</li>`).join("")}</ul>` : ""}
    ${current.brands.length ? `<h2 class="rule">Marcas</h2><ul class="brands">${current.brands.map((b) => `<li class="${esc(b.standing)}"><b>${esc(b.name)}</b> ${esc(b.product)} · <span>${esc(STANDINGS[b.standing])}</span></li>`).join("")}</ul>` : ""}
    <a class="source" href="${esc(current.source.url)}" target="_blank" rel="noopener noreferrer">Ver el video de @${esc(current.source.creator)}</a>
    ${others.length ? `<h2 class="rule">Otras versiones</h2>${others.map(({ v, n }) => variation(base, v, link(n), n)).join("")}` : ""}
  </article>`;
}

function variation(base, v, href, n) {
  const { adds, drops } = difference(base, v, staples);
  return `<section class="variation"><h3>${esc(v.title)}</h3>
    ${n && adds.length ? `<p><span class="swap">Agrega:</span> ${listed(adds)}</p>` : ""}
    ${n && drops.length ? `<p><span class="lack">Sin:</span> ${listed(drops)}</p>` : ""}
    ${n && !adds.length && !drops.length ? "<p>Los mismos ingredientes, con otras cantidades o pasos.</p>" : ""}
    <div class="actions"><a href="${href}">Ver esta versión</a><a href="${esc(v.source.url)}" target="_blank" rel="noopener noreferrer">Video de @${esc(v.source.creator)}</a></div></section>`;
}

// Shopping list

const lacking = (version) => scoreVersion(version, held, staples, credits).missing;
const versionName = (dish, version) => (version ? `${dish.name}, variación ${version}` : dish.name);
const toBuy = () => [...shopping.keys()].filter((name) => !held.has(name)).length;

function shopAction(dish, version) {
  const missing = lacking(dish.versions[version]);
  if (!missing.length) return "";
  if (missing.every((name) => shopping.get(name)?.has(versionName(dish, version)))) return '<a class="action" href="#/compras">Ver la lista de compras</a>';
  return `<button class="action" data-shop>Agregar ${count(missing.length, "ingrediente", "ingredientes")} a las compras</button>`;
}

function addToShopping({ id, version }) {
  const dish = dishesById.get(id), chosen = dish.versions[version];
  const missing = lacking(chosen);
  for (const name of missing) {
    const amounts = chosen.ingredients.filter((i) => i.name === name && !i.optional).map(amountText);
    shopping.set(name, (shopping.get(name) ?? new Map()).set(versionName(dish, version), [...new Set(amounts)].join(" + ")));
  }
  update();
  view.querySelector(".shop").innerHTML = shopAction(dish, version);
  view.querySelector(".shop a").focus({ preventScroll: true });
  status.textContent = `${count(missing.length, "ingrediente agregado", "ingredientes agregados")} a las compras.`;
}

function shoppingList() {
  const groups = data.types.map((t) => ({ name: t.name, items: t.ingredients.filter((i) => shopping.has(i.name)) })).filter((g) => g.items.length);
  view.innerHTML = `${banner()}<div class="bar"><h1>Compras</h1><button class="clear" data-remove-bought>Quitar lo comprado</button></div>
    ${groups.map((g) => `<h2 class="group">${esc(g.name)}</h2><ul class="shopping">${g.items.map(shoppingRow).join("")}</ul>`).join("")}
    ${groups.length ? '<p class="note">Lo que marcas pasa a tus ingredientes.</p>' : `<div class="empty">${icon(TYPE_ICONS.verduras, 120)}<p>No hay nada que comprar. Abre una receta y agrega lo que te falta.</p></div>`}`;
}

function shoppingRow({ name, icon: drawing }) {
  const dishes = [...shopping.get(name)].map(([dish, wanted]) => `<small>${esc(wanted)} · ${esc(dish)}</small>`).join("");
  return `<li><button class="buy" data-buy="${esc(name)}" aria-pressed="${held.has(name)}">${icon(drawing, 44)}<span><b>${esc(name)}</b>${dishes}</span></button>
    <button class="remove" data-remove="${esc(name)}" aria-label="Quitar ${esc(name)} de la lista">×</button></li>`;
}

function buy(name, button) {
  held.has(name) ? held.delete(name) : held.add(name);
  button.setAttribute("aria-pressed", held.has(name));
  update();
}

function removeFromShopping(names) {
  for (const name of names) shopping.delete(name);
  shoppingList();
  update();
  view.focus({ preventScroll: true });
}

function drawToBuy() {
  $("#to-buy").textContent = toBuy() || "";
  const removeBought = view.querySelector("[data-remove-bought]");
  if (removeBought) removeBought.hidden = toBuy() === shopping.size;
}

// Cook mode: one step at a time, with the screen on

const cookLink = (section, id, version, step) => `#/${section}/${id}/${version}/${step}`;

function steps({ section, id, version, step }) {
  const current = dishesById.get(id)?.versions[version];
  const text = current?.steps[step - 1];
  if (!text) return recipe({ section, id, version });
  const names = mentioned(text, current.ingredients);
  const swaps = coverage(current)?.swaps ?? new Map();
  const rows = (ingredients) => ingredientRows(ingredients, (name) => swaps.get(name) ?? "");
  const last = step === current.steps.length;
  const leave = `#/${section}/${id}${version ? `/${version}` : ""}`;
  view.innerHTML = `${banner()}<div class="cooking">
    <a class="back" href="${leave}" data-replace>‹&nbsp; ${esc(current.title)}</a>
    <h1>Paso ${step} de ${current.steps.length}</h1>
    <p class="step">${esc(text)}</p>
    ${names.length ? `<h2>Nombrados en este paso</h2><ul class="ingredients">${rows(current.ingredients.filter((i) => names.includes(i.name)))}</ul>` : ""}
    <details><summary>Todos los ingredientes</summary><ul class="ingredients">${rows(current.ingredients)}</ul></details>
  </div>
  <div class="stepper">
    ${step > 1 ? `<a href="${cookLink(section, id, version, step - 1)}" data-replace>Anterior</a>` : ""}
    <a class="next" href="${last ? leave : cookLink(section, id, version, step + 1)}" data-replace ${last ? "data-finish" : ""}>${last ? "Terminar" : "Siguiente"}</a>
  </div>`;
}

let cooking = false, screenLock = null;

/** The browser drops the lock when the app is hidden, and refuses it with a low battery. Cooking goes on without it. */
async function keepScreenOn() {
  if (!cooking || document.hidden || (screenLock && !screenLock.released)) return;
  try {
    const lock = await navigator.wakeLock.request("screen");
    if (cooking && (!screenLock || screenLock.released)) screenLock = lock;
    else lock.release();
  } catch {
    screenLock = null;
  }
}

function setCooking(on) {
  cooking = on;
  if (on) return keepScreenOn();
  screenLock?.release();
  screenLock = null;
}
document.addEventListener("visibilitychange", keepScreenOn);

// Navigation

function route() {
  const [, section, id, version, step] = location.hash.split("/");
  if (section === "compras") return { page: "shoppingList", section };
  const page = { cocinar: "suggestions", recetas: "cookbook" }[section];
  if (page && id) return { page: step ? "steps" : "recipe", section, id: decodeURIComponent(id), version: Number(version ?? 0), step: Number(step) };
  return { page: page ?? "pantry", section };
}

const banner = () => (data.demo ? '<p class="demo">Demo con recetas inventadas</p>' : "");
const PAGES = { pantry, suggestions, cookbook, recipe, steps, shoppingList };
const TABS = { recetas: "#/recetas", compras: "#/compras" };
const scrolls = new Map();
const DOUBLE_TAP_MS = 500;
let shownHash = null, finishedAt = -Infinity;

function render() {
  if (shownHash !== null) scrolls.set(shownHash, scrollY);
  const current = route();
  PAGES[current.page](current);
  setCooking(Boolean(view.querySelector(".stepper")));
  if (cooking && shownHash === view.querySelector(".back").hash) history.replaceState({ recipe: shownHash }, "");
  drawTray();
  drawToBuy();
  for (const link of document.querySelectorAll("nav a")) {
    const active = link.hash === (TABS[current.section] ?? "#/");
    active ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
  }
  scrollTo(0, ["recipe", "steps"].includes(current.page) ? 0 : (scrolls.get(location.hash) ?? 0));
  if (shownHash !== null) view.focus({ preventScroll: true });
  shownHash = location.hash;
}

document.addEventListener("click", (event) => {
  if (event.timeStamp - finishedAt < DOUBLE_TAP_MS) return event.preventDefault();
  const link = event.target.closest("a[data-replace]");
  if (link) {
    // Cook mode is one entry of the history, so the back button of the phone leaves it at once. The entry keeps
    // the recipe that opened it, also after a reload, and leaving goes back to that recipe.
    event.preventDefault();
    if ("finish" in link.dataset) finishedAt = event.timeStamp;
    if (link.hash === history.state?.recipe) return history.back();
    history.replaceState(history.state, "", link.href);
    render();
    return;
  }
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.ingredient) toggle(button.dataset.ingredient);
  else if (button.dataset.type) {
    Object.assign(ui, { type: button.dataset.type, query: "" });
    view.querySelector(".search").value = "";
    drawGrid();
    view.querySelector('[aria-selected="true"]').scrollIntoView({ inline: "center", block: "nearest" });
  } else if (button.dataset.kind) {
    ui.kind = button.dataset.kind === "todo" ? null : button.dataset.kind;
    drawDishes();
  } else if (button.dataset.buy) buy(button.dataset.buy, button);
  else if (button.dataset.remove) removeFromShopping([button.dataset.remove]);
  else if ("removeBought" in button.dataset) removeFromShopping([...shopping.keys()].filter((name) => held.has(name)));
  else if ("shop" in button.dataset) addToShopping(route());
  else if (button.matches(".cook")) cook();
  else if (button.matches(".clear")) {
    held.clear();
    ui.last = null;
    update();
    drawGrid();
    drawTray();
  }
});
addEventListener("hashchange", render);
render();
