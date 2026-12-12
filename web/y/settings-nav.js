export function setupSettingsNav(page) {
  const { history, location } = window;
  const nav = page.querySelector(".sx-nav nav");
  const cards = [...page.querySelectorAll(".sx-card")];
  // Keep the controls mounted so switching categories preserves edits and async account data.
  function selectCategory(id) {
    const current = cards.find((card) => card.dataset.sx === id) || cards[0];
    for (const card of cards) card.hidden = card !== current;
    for (const button of nav.children) {
      const active = button.dataset.go === current.dataset.sx;
      button.classList.toggle("on", active);
      button.setAttribute("aria-pressed", String(active));
      if (active) button.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }
  nav.onclick = (event) => {
    const button = event.target.closest("[data-go]");
    if (!button) return;
    const id = button.dataset.go;
    selectCategory(id);
    // Back still leaves settings in one step. Restore this category on reload or return.
    history.replaceState({ ...history.state, settingsCategory: id }, "");
    window.scrollTo(0, 0);
  };
  const linked = location.hash.startsWith("#sx-") ? location.hash.slice(4) : null;
  const category = cards.find(card => linked === card.dataset.sx || linked?.startsWith(card.dataset.sx + "-"));
  selectCategory(history.state?.settingsCategory || category?.dataset.sx);
}

export function setupSubnav(page) {
  const { history } = window;
  for (const nav of page.querySelectorAll(".sx-subnav")) {
    const category = nav.closest("[data-sx]").dataset.sx;
    const buttons = [...nav.querySelectorAll("[data-part]")];
    const select = chosen => {
      for (const button of buttons) {
        const panel = page.querySelector("#" + button.getAttribute("aria-controls"));
        button.setAttribute("aria-pressed", String(button === chosen));
        panel.hidden = button !== chosen;
      }
    };
    const saved = history.state?.settingsParts?.[category];
    const initial = buttons.find(button => saved ? button.dataset.part === saved :
      "#" + button.getAttribute("aria-controls") === window.location.hash);
    select(initial && !initial.disabled ? initial : buttons[0]);
    for (const button of buttons) button.onclick = () => {
      if (button.disabled) return;
      select(button);
      const parts = { ...history.state?.settingsParts, [category]: button.dataset.part };
      history.replaceState({ ...history.state, settingsParts: parts }, "");
    };
  }
}
