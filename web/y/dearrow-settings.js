import { settings as s, esc, toast } from "./util.js";
import { defaults, options, categories, serverAddress } from "./dearrow-policy.js";
import { label as l } from "./dearrow.js";

export const categoryName = id => ({ funny: l("Divertente","Funny"), creative: l("Creativo","Creative"),
  clever: l("Ingegnoso","Clever"), descriptive: l("Descrittivo","Descriptive"), other: l("Altro","Other") })[id];

export function daControls({ tog, row, sel }) {
  const html = options.map(([key, value, it, en, subIt, subEn, choices]) => {
    const title = l(it, en), sub = l(subIt, subEn) || "";
    if (choices) return row(title, sel(key, choices.map(([k,a,b]) => [k,l(a,b)])), sub, "wide da-choice");
    if (key === "daSaturation") return row(title,
      '<label class="da-percent"><input aria-label="' + title + ' (%)" type="number" min="0" max="100" step="1" data-k="daSaturation" value="' + (+s[key]) + '">%</label>');
    if (key.endsWith("Server")) return row(title, '<div class="da-endpoint"><input aria-label="' + title +
      '" maxlength="300" type="url" value="' + esc(s[key]) + '"><button data-save-da="' + key + '">' + l("Salva","Save") +
      '</button><button data-reset-da="' + key + '">' + l("Reimposta","Reset") + '</button></div>', "", "wide");
    if (key === "daCasual") return tog(key, title, sub) + '<details><summary>' + l("Voti minimi per categoria", "Minimum votes per category") + '</summary>' +
      categories.map(c => row(categoryName(c), '<input type="number" min="1" max="100" data-da-category="' + c + '" value="' +
        +(s.daThresholds?.[c] ?? 1) + '">')).join("") + '</details>';
    return tog(key, title, sub);
  }).join("");
  return '<fieldset class="da-options">' + html + '<p class="sx-note">' +
    l("Le ricerche usano quattro caratteri dell’hash. I server personalizzati ricevono richieste dirette dal dispositivo e devono consentire CORS.",
      "Lookups use four hash characters. Custom servers receive direct requests from this device and need CORS.") +
    ' <a href="https://dearrow.ajay.app/" target="_blank" rel="noopener">DeArrow</a></p></fieldset>';
}

export function setupDeArrow(page) {
  const group = page.querySelector(".da-options");
  function sync() {
    group.disabled = !s.dearrow;
    page.querySelector('[data-k="dearrowThumbs"]').disabled = !s.dearrow;
  }
  sync();
  page.querySelector('[data-k="dearrow"]').addEventListener("change", () => queueMicrotask(sync));
  group.addEventListener("click", e => {
    const { saveDa, resetDa } = e.target.dataset;
    const k = saveDa || resetDa;
    if (!k) return;
    const input = e.target.parentNode.querySelector("input");
    const value = resetDa ? defaults[k] : serverAddress(input.value);
    if (!value) return toast(l("Inserisci un indirizzo HTTPS valido, senza parametri.", "Enter a valid HTTPS address without parameters."));
    input.value = s[k] = value;
    toast(l("Salvato", "Saved"));
  });
  group.addEventListener("change", e => {
    const t = e.target, c = t.dataset.daCategory;
    if (t.type !== "number") return;
    t.value = Math.max(+t.min, Math.min(+t.max, Math.round(+t.value)));
    if (c) s.daThresholds = { ...s.daThresholds, [c]: +t.value };
  });
}
