import { settings as s, esc, toast } from "./util.js";
import { defaults, options, categories, serverAddress } from "./dearrow-policy.js";
import { label as l } from "./dearrow.js";

export const categoryName = id => ({ funny: l("Divertente","Funny"), creative: l("Creativo","Creative"),
  clever: l("Ingegnoso","Clever"), descriptive: l("Descrittivo","Descriptive"), other: l("Altro","Other") })[id];

const parts = [
  ["titles", ["daTitles", "daCrowd", "daFormat", "daFormatOriginal", "daFormatCustom", "daEmoji", "daUntranslated", "daLines"]],
  ["thumbs", ["dearrowThumbs", "daFallback", "daAvatar", "daNoAB", "daSaturation", "daService"]],
  ["community", ["daCasual", "daCasualThumb", "daCasualFormat", "daRemember", "daPrivateVotes"]],
  ["advanced", ["daOriginal", "daHide", "daHover", "daAlways", "daDataServer", "daThumbServer"]],
];

export function daControls({ tog, row, sel, thumbnailSwitch }) {
  function control(id) {
    if (id === "dearrowThumbs") return thumbnailSwitch;
    const [key, , it, en, subIt, subEn, choices] = options.find(([name]) => name === id);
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
  }
  return parts.map(([id, keys]) =>
    `<fieldset class="da-options sx-panel" id="sx-dearrow-${id}" hidden${s.dearrow ? "" : " disabled"}>${keys.map(control).join("")}</fieldset>`
  ).join("");
}

export function setupDeArrow(page, signal) {
  const group = page.querySelector("#sx-dearrow");
  const master = group.querySelector('[data-k="dearrow"]');
  const hide = group.querySelector('[data-k="hideThumbs"]');
  const general = group.querySelector('[data-part="general"]');
  function sync() {
    master.checked = s.dearrow;
    hide.checked = s.hideThumbs;
    hide.disabled = s.dearrow;
    for (const field of group.querySelectorAll(".da-options")) field.disabled = !s.dearrow;
    for (const b of group.querySelectorAll("[data-part]")) b.disabled = b !== general && !s.dearrow;
    if (!s.dearrow && general.getAttribute("aria-pressed") === "false") general.click();
  }
  sync();
  addEventListener("settings", ({detail}) => {
    if (detail === "dearrow" || detail === "hideThumbs") sync();
  }, {signal});
  group.addEventListener("click", e => {
    if (!s.dearrow) return;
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
    if (!s.dearrow) return;
    const t = e.target, c = t.dataset.daCategory;
    if (t.type !== "number") return;
    t.value = Math.max(+t.min, Math.min(+t.max, Math.round(+t.value)));
    if (c) s.daThresholds = { ...s.daThresholds, [c]: +t.value };
  });
}
