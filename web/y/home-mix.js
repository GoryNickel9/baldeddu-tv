// Home settings supplied by a compatible account. The server validates the same five shares.
export function mountHomeMix(box, data, { lang, save, notify, panel }) {
  if (!data.homeMix || !data.mixDefaults || box.querySelector("[data-home-mix]")) return;
  const it = lang.startsWith("it");
  const tr = (italian, english) => (it ? italian : english);
  const lanes = [
    ["interests", tr("Interessi personali", "Your interests")],
    ["subscriptions", tr("Iscrizioni", "Subscriptions")],
    ["related", tr("Correlati ai video recenti", "Related to recent watches")],
    ["discovery", tr("Canali affini da scoprire", "Similar channels to discover")],
    ["explore", tr("Esplorazione casuale", "Random picks")],
  ];
  const section = document.createElement("div");
  section.dataset.homeMix = "";
  section.innerHTML = panel("mix", "home", tr("Composizione della Home", "Home mix"), "", `
    <label class="sx-row">
      <span class="sx-tx"><b>${tr("Usa le percentuali per fonte", "Set a share for each source")}</b>
      <small>${tr("Disattiva per ordinare i video senza quote. Gli Shorts restano separati.", "Turn off to rank without quotas. Shorts stay separate.")}</small></span>
      <input type="checkbox" class="sw" data-mix-enable>
    </label>
    <div data-mix-rows>
      ${lanes
        .map(
          ([key, label]) => `<label class="sx-row" style="padding:8px 0;min-height:54px">
        <span class="sx-tx"><b>${label}</b><small data-preview></small></span>
        <span class="sx-range" style="gap:8px"><input aria-label="${label}" type="range" min="0" max="100" step="5" data-share="${key}" style="width:clamp(72px,28vw,220px);height:32px"><output style="min-width:42px"></output></span>
      </label>`,
        )
        .join("")}
      <p class="sx-note" style="margin:8px 0">${tr("Ogni 5% vale un video su 20. Se una fonte si esaurisce, le altre fonti attive coprono i posti liberi.", "Each 5% is one video in 20. Other active sources fill any empty slots.")}</p>
    </div>
    <div class="sx-row" style="flex-wrap:wrap;gap:12px">
      <span class="sx-tx" role="status" aria-live="polite"><b data-total></b><small data-hint></small></span>
      <div style="display:flex;flex-wrap:wrap;gap:8px">
        <button type="button" class="pill ghost" data-mix-default>${tr("Predefiniti", "Defaults")}</button>
        <button type="button" class="pill" data-mix-save>${tr("Salva", "Save")}</button>
      </div>
    </div>`);
  const q = (selector) => section.querySelector(selector);
  const enable = q("[data-mix-enable]");
  const apply = q("[data-mix-save]");
  const reset = q("[data-mix-default]");
  const sliders = Array.from(section.querySelectorAll("[data-share]"));
  let current = data;
  let busy = false;
  const shares = () => Object.fromEntries(sliders.map((el) => [el.dataset.share, Number(el.value)]));
  const redraw = () => {
    const values = shares();
    const total = Object.values(values).reduce((a, b) => a + b, 0);
    const changed =
      enable.checked !== current.mixEnabled ||
      (enable.checked && lanes.some(([key]) => values[key] !== current.homeMix[key]));
    const active = Object.values(values).filter(value => value > 0).length;
    q("[data-summary]").textContent = enable.checked
      ? tr(`Fonti attive ${active} su ${lanes.length}`, `${active} of ${lanes.length} sources active`)
      : tr("Ordine senza quote", "Rank without quotas");
    q("[data-mix-rows]").hidden = !enable.checked;
    for (const el of sliders) {
      const percent = values[el.dataset.share];
      el.disabled = busy;
      el.nextElementSibling.textContent = percent + "%";
      el.setAttribute("aria-valuetext", percent + "%");
      el.closest("label").querySelector("[data-preview]").textContent = tr(percent / 5 + " su 20", percent / 5 + " of 20");
    }
    const diff = 100 - total;
    q("[data-total]").textContent = enable.checked
      ? tr("Totale ", "Total ") + total + "%"
      : tr("Ordine precedente", "Previous order");
    q("[data-hint]").textContent =
      enable.checked && diff
        ? (diff > 0 ? tr("Aggiungi ", "Add ") : tr("Riduci di ", "Reduce by ")) + Math.abs(diff) + "%"
        : changed
          ? tr("Modifiche da salvare", "Unsaved changes")
          : "";
    apply.disabled = busy || !changed || (enable.checked && total !== 100);
    apply.style.opacity = apply.disabled ? "0.55" : "1";
    enable.disabled = reset.disabled = busy;
  };
  const set = (values, active) => {
    enable.checked = active;
    for (const el of sliders) el.value = values[el.dataset.share];
    redraw();
  };
  section.addEventListener("input", redraw);
  reset.onclick = () => set(current.mixDefaults, true);
  apply.onclick = async () => {
    if (busy || apply.disabled) return;
    busy = true;
    redraw();
    try {
      const r = await save({ mixEnabled: enable.checked, homeMix: enable.checked ? shares() : current.homeMix });
      if (!r?.homeMix) throw new Error(tr("Impostazioni non disponibili", "Settings unavailable"));
      current = r;
      set(r.homeMix, r.mixEnabled);
      notify(tr("Preferenze della Home salvate", "Home preferences saved"));
    } catch (e) {
      notify(e.message);
    } finally {
      busy = false;
      redraw();
    }
  };
  set(data.homeMix, data.mixEnabled);
  box.append(section);
}
