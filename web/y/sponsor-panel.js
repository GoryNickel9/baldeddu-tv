import { dialog, player } from "./core.js";
import { settings, incognito, esc, toast } from "./util.js";
import { SB_CATS } from "./player.js";
import { label as l } from "./dearrow.js";
import { contributorId, sponsorReport } from "./sponsor-report.js";

export function openSponsor(v) {
  const media = player.video;
  const current = () => settings.sponsor && !incognito.on && !player.live && !player.info?.liveNow && player.info?.videoId === v.id;
  if (!current() || !(media.duration > 0) || !Number.isFinite(media.duration)) {
    toast(l("Durata non disponibile", "Duration unavailable"));
    return;
  }
  player.sponsorPreview = null;
  const draft = player.sponsorDraft ??= { start: "", end: "", category: "sponsor", busy: false };
  if (draft.busy) return;
  const boundary = (key, label) => `<div class="da-line"><label>${label} (s)
    <input name="${key}" inputmode="decimal" autocomplete="off"></label>
    <button data-now="${key}">${l("Qui", "Now")}</button></div>`;
  const { box, close } = dialog(`<div class="dh"><b>SponsorBlock</b><button data-close>✕</button></div>
    <p class="sb-title">${esc(v.title)}</p>
    <select aria-label="${l("Categoria", "Category")}"></select>
    ${boundary("start", l("Inizio", "Start"))}${boundary("end", l("Fine", "End"))}
    <p role="status"></p>
    <a target="_blank" rel="noopener noreferrer" href="https://wiki.sponsor.ajay.app/w/Guidelines">${l("Linee guida di SponsorBlock", "SponsorBlock guidelines")}</a>
    <div class="sb-actions"><button class="sb-review">${l("Anteprima", "Preview")}</button>
    <button class="sb-submit">${l("Invia", "Send")}</button></div>`, { cls: "da-panel sb-panel" });
  const select = box.querySelector("select"), status = box.querySelector("[role=status]");
  const review = box.querySelector(".sb-review"), submit = box.querySelector(".sb-submit");
  const report = () => current() && draft === player.sponsorDraft && sponsorReport(v.id, media.duration, draft, SB_CATS);
  function update() {
    const valid = report();
    review.disabled = submit.disabled = draft.busy || !valid;
    status.textContent = valid ? "" : l("Indica inizio e fine in ordine, entro ", "Enter start before end, within ") + media.duration.toFixed(2) + " s";
  }
  for (const [key, [label]] of Object.entries(SB_CATS)) select.add(new Option(label, key));
  select.value = draft.category;
  select.onchange = () => { draft.category = select.value; update(); };
  for (const input of box.querySelectorAll("input")) {
    input.value = draft[input.name];
    input.oninput = () => { draft[input.name] = input.value; update(); };
    box.querySelector(`[data-now="${input.name}"]`).onclick = () => {
      if (!current()) return;
      input.value = String(Math.floor(media.currentTime * 1000) / 1000);
      input.oninput();
    };
  }
  update();
  review.onclick = () => {
    const body = report();
    if (!body || draft.busy) return;
    const [a, b] = body.segments[0].segment;
    close();
    player.sponsorPreview = video => {
      if (!current()) { player.sponsorPreview = null; return; }
      if (video.ended || (!video.seeking && video.currentTime >= b)) {
        player.sponsorPreview = null;
        video.pause();
        if (!document.querySelector("#modal.show") && player.mode !== "mini") openSponsor(v);
      }
    };
    player.seek(a);
    player.play();
  };
  submit.onclick = async () => {
    const body = report();
    if (!body || draft.busy) return;
    const summary = select.selectedOptions[0].text + " · " + body.segments[0].segment.join(" – ") + " s";
    if (!confirm(summary + "\n\n" + l("Il segmento sarà pubblico. Inviare a SponsorBlock l’ID del video, la durata, il segmento e il tuo ID casuale locale?",
      "This segment will be public. Send the video ID, duration, segment and your local random ID to SponsorBlock?"))) return;
    if (!report()) return;
    draft.busy = true;
    update();
    box.querySelectorAll("select, input, [data-now]").forEach(el => { el.disabled = true; });
    try {
      const response = await fetch("https://sponsor.ajay.app/api/skipSegments", {
        method: "POST", credentials: "omit", redirect: "error", referrerPolicy: "no-referrer",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, userID: contributorId(localStorage) }),
      });
      if (!response.ok) throw Object.assign(new Error(), { status: response.status });
      if (draft === player.sponsorDraft) player.sponsorDraft = null;
      close();
      toast(l("Segmento inviato a SponsorBlock", "Segment sent to SponsorBlock"));
    } catch (e) {
      draft.busy = false;
      box.querySelectorAll("select, input, [data-now]").forEach(el => { el.disabled = false; });
      update();
      const error = e.status === 409 ? l("Segmento già presente.", "Segment already exists.")
        : e.status === 429 ? l("Troppi invii. Riprova più tardi.", "Rate limit reached. Try later.")
        : [400, 403].includes(e.status) ? l("SponsorBlock ha rifiutato il segmento. Controlla le linee guida.", "Segment rejected. Check the guidelines.")
        : l("Invio non confermato. Controlla la connessione.", "Submission unconfirmed. Check your connection.");
      if (box.isConnected) status.textContent = error;
      else toast(error);
    }
  };
}
