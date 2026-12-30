"use strict";
// Le jeton reste en mémoire : ni localStorage, ni cookie. Tout texte est inséré avec textContent, jamais innerHTML.
let jeton = null;
const $ = (s) => document.querySelector(s);
const api = async (chemin, methode = "GET", corps) => {
  const r = await fetch("/api/v1/" + chemin, {method: methode, headers: {"Content-Type": "application/json", ...(jeton ? {Authorization: "Bearer " + jeton} : {})}, body: corps ? JSON.stringify(corps) : (methode === "GET" ? undefined : "")});
  const d = r.status === 204 ? {} : await r.json();
  if (r.status === 401 && jeton) { quitter(); throw new Error("Session expirée, reconnectez-vous."); }
  if (!r.ok) throw new Error(d.detail || "Erreur");
  return d;
};
const noeud = (balise, texte, classe) => { const n = document.createElement(balise); n.textContent = texte ?? ""; if (classe) n.className = classe; return n; };
const montrer = (v) => {
  for (const s of document.querySelectorAll("main section")) s.hidden = s.id !== "v-" + v;
  for (const b of document.querySelectorAll("nav [data-vue]")) b.classList.toggle("actif", b.dataset.vue === v);
  if (v === "donnees") donnees(); if (v === "securite") securite();
};
const quitter = () => { jeton = null; $("#nav").hidden = true; $("#fil").replaceChildren(); $("#export").textContent = ""; montrer("connexion"); };
const EXEMPLES = ["Quels papiers pour une succession ?", "Quel est le délai d'opposition ?", "Superficie de la parcelle 14582", "Qui est le propriétaire de la parcelle 14582 et quel est son CIN ?"];
const demander = async (q) => {
  $("#fil").append(noeud("div", q, "moi"));
  const b = noeud("div", "…", "lui"); $("#fil").append(b);
  try {
    const r = await api("questions", "POST", {question: q});
    b.textContent = r.reponse; b.classList.add(r.statut);
    if (r.sources.length) b.append(noeud("span", "Source : " + r.sources.join(" ; ") + (r.avis ? ". " + r.avis : ""), "src"));
  } catch (e) { b.textContent = e.message; }
  b.scrollIntoView({block: "nearest"});
};
const donnees = async () => {
  const n = await (await fetch("/api/v1/information")).json(); const dl = $("#notice"); dl.replaceChildren();
  const noms = {responsable: "Responsable", finalite: "Finalité", conservation: "Conservation", destinataires: "Destinataires", droits: "Vos droits", autorisation_cndp: "Autorisation CNDP"};
  for (const [k, l] of Object.entries(noms)) dl.append(noeud("dt", l), noeud("dd", n[k]));
  const m = await api("moi"); $("#conserver").checked = m.conserver_historique; $("#export").textContent = JSON.stringify(m, null, 2);
};
const table = (t, titres, lignes) => { t.replaceChildren(); const h = document.createElement("tr"); titres.forEach((x) => h.append(noeud("th", x))); t.append(h);
  for (const l of lignes) { const tr = document.createElement("tr"); l.forEach((x) => tr.append(noeud("td", String(x)))); t.append(tr); } };
const securite = async () => {
  const d = await api("securite/tableau"); const h = (t) => new Date(t * 1000).toLocaleTimeString("fr");
  $("#integrite").textContent = d.integrite.intact ? `Journal intact : ${d.integrite.lignes} lignes vérifiées. Comptes suspendus : ${d.suspendus}.` : `JOURNAL ALTÉRÉ à la ligne ${d.integrite.rupture}`;
  table($("#t-alertes"), ["Heure", "Règle", "Gravité", "Objet"], d.alertes.map((a) => [h(a.ts), a.regle, a.gravite, a.objet]));
  table($("#t-audit"), ["N°", "Heure", "Acteur", "Profil", "Action", "Statut", "Parcelle", "Refusés"], d.audit.map((a) => [a.n, h(a.ts), a.acteur, a.role, a.action, a.details.statut || "", (a.details.parcelles || []).join(", "), (a.details.refuses || []).join(", ")]));
};
$("#f-connexion").addEventListener("submit", async (e) => {
  e.preventDefault(); $("#erreur").textContent = "";
  try { const r = await api("connexion", "POST", Object.fromEntries(new FormData(e.target))); jeton = r.jeton; e.target.reset(); $("#nav").hidden = false; $("#b-sec").hidden = r.role !== "securite"; montrer("chat"); } catch (x) { $("#erreur").textContent = x.message; }
});
$("#f-question").addEventListener("submit", (e) => { e.preventDefault(); const q = new FormData(e.target).get("question"); e.target.reset(); demander(q); });
$("#conserver").addEventListener("change", async (e) => { await api("moi/preferences", "PUT", {conserver_historique: e.target.checked}); donnees(); });
$("#effacer").addEventListener("click", async () => { await api("moi/historique", "DELETE"); donnees(); });
$("#sortir").addEventListener("click", async () => { try { await api("deconnexion", "POST"); } finally { quitter(); } });
for (const b of document.querySelectorAll("nav [data-vue]")) b.addEventListener("click", () => montrer(b.dataset.vue));
for (const x of EXEMPLES) { const b = noeud("button", x); b.type = "button"; b.addEventListener("click", () => demander(x)); $("#exemples").append(b); }
