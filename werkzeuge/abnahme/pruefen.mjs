// Abnahme der Oberfläche im Browser: Überlappung, waagerechtes Scrollen,
// Konsolenfehler, Bedienung ohne JavaScript, Druck und Bildschirmfotos.
//
//   node werkzeuge/abnahme/pruefen.mjs --basis http://127.0.0.1:PORT --aus docs/screenshots
//
// Umgebung: SW_ABNAHME_PASSWORT (Pflicht, wie bei daten.py), PLAYWRIGHT_PFAD (Ordner des
// Pakets „playwright“, sonst wird „playwright“ normal aufgelöst), CHROMIUM_PFAD (sonst der
// Browser von Playwright). Weitere Schalter: --druck <ordner> für die Druck-PDFs (Vorgabe:
// temporärer Ordner), --alle-fotos für Bildschirmfotos jeder Seite in jeder Breite.
// Der Exit-Code ist 1, sobald eine Prüfung fehlschlägt; die Fehler stehen am Ende als Liste.

import { mkdirSync, mkdtempSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";

const require = createRequire(import.meta.url);

function argument(name, vorgabe) {
  const i = process.argv.indexOf(name);
  if (i === -1) return vorgabe;
  return process.argv[i + 1];
}

const BASIS = (argument("--basis", "") || "").replace(/\/$/, "");
const AUS = argument("--aus", "");
const DRUCK = argument("--druck", "") || mkdtempSync(path.join(tmpdir(), "schulwissen-druck-"));
const ALLE_FOTOS = process.argv.includes("--alle-fotos");
const PASSWORT = process.env.SW_ABNAHME_PASSWORT || "";
const EMAIL = "abnahme@example.org";
const LANGER_TITEL = "Schuleingangsphasenkonzept und Jahrgangsmischungsorganisationsrichtlinien";

if (!BASIS || !AUS || !PASSWORT) {
  console.error(
    "Aufruf: SW_ABNAHME_PASSWORT=… node werkzeuge/abnahme/pruefen.mjs --basis URL --aus ORDNER",
  );
  process.exit(2);
}
mkdirSync(AUS, { recursive: true });
mkdirSync(DRUCK, { recursive: true });

const { chromium } = require(process.env.PLAYWRIGHT_PFAD || "playwright");
const startoptionen = process.env.CHROMIUM_PFAD ? { executablePath: process.env.CHROMIUM_PFAD } : {};

const BREITEN = [1920, 1280, 390];
const HOEHE = { 1920: 1080, 1280: 800, 390: 844 };
// Bildschirmfotos fürs Repository (die übrigen nur mit --alle-fotos).
const FOTOS = new Set([
  "start", "bereich", "seite", "bearbeiten", "suche", "dateien", "arbeitsplan", "verwaltung",
  "konzept",
]);
const FOTO_BREITEN = new Set([1920, 390]);

const fehler = [];
const notiz = (text) => console.log(text);
function melden(wo, text) {
  fehler.push(`${wo}: ${text}`);
  console.log(`  FEHLER ${text}`);
}

// --- Prüfungen im Browser --------------------------------------------------

// Bedienelemente, die sich mehr als 2 px überschneiden. Verglichen werden die
// Zeilenstücke (getClientRects), damit umbrechender Linktext kein Fehler ist.
function ueberlappungen() {
  const sichtbar = (el) =>
    el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) &&
    el.getBoundingClientRect().width > 2 && el.getBoundingClientRect().height > 2;
  const els = [...document.querySelectorAll("a, button, summary, input, select, textarea")]
    .filter((el) => el.type !== "hidden" && sichtbar(el));
  const name = (el) => {
    const klasse = el.className && typeof el.className === "string"
      ? "." + el.className.trim().split(/\s+/).join(".") : "";
    const text = (el.innerText || el.value || el.getAttribute("aria-label") || el.name || "")
      .trim().replace(/\s+/g, " ").slice(0, 40);
    return `${el.tagName.toLowerCase()}${klasse} „${text}“`;
  };
  const stuecke = els.map((el) => [...el.getClientRects()].filter((r) => r.width > 0 && r.height > 0));
  const treffer = [];
  for (let i = 0; i < els.length; i++) {
    for (let j = i + 1; j < els.length; j++) {
      const a = els[i], b = els[j];
      if (a.contains(b) || b.contains(a)) continue;
      // Ein Bedienelement in einem anderen (etwa input in label in summary) zählt nicht.
      if (a.closest("label")?.contains(b) || b.closest("label")?.contains(a)) continue;
      let gefunden = false;
      for (const ra of stuecke[i]) {
        for (const rb of stuecke[j]) {
          const w = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
          const h = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
          if (w > 2 && h > 2) gefunden = true;
        }
      }
      if (gefunden) treffer.push(`${name(a)} überlappt ${name(b)}`);
    }
  }
  return treffer;
}

// Knopfartige Elemente, die sich berühren oder weniger als 4 px Abstand haben (die
// Beschwerde der Schule: „Knöpfe kleben aneinander“). Knopfartig sind button, Absende-Felder,
// .knopf/.knopf-zweit sowie summary und a mit sichtbarem Rahmen (☰, Lupe, Personenmenü).
// Paare, die sich in beiden Richtungen > 2 px schneiden, meldet schon ueberlappungen().
function knopfabstaende() {
  const MINDEST = 4;
  const sichtbar = (el) =>
    el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) &&
    el.getBoundingClientRect().width > 2 && el.getBoundingClientRect().height > 2;
  const knopfartig = (el) => {
    if (el.matches('button, input[type="submit"], input[type="button"], .knopf, .knopf-zweit')) return true;
    if (!el.matches("summary, a")) return false;
    const stil = getComputedStyle(el);
    const farbe = stil.borderTopColor.match(/[\d.]+/g) || [];
    return parseFloat(stil.borderTopWidth) > 0 && stil.borderTopStyle !== "none" && (farbe.length < 4 || +farbe[3] > 0);
  };
  const name = (el) => {
    const klasse = typeof el.className === "string" && el.className.trim()
      ? "." + el.className.trim().split(/\s+/).join(".") : "";
    const text = (el.innerText || el.value || el.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ").slice(0, 40);
    return `${el.tagName.toLowerCase()}${klasse} „${text}“`;
  };
  const els = [...document.querySelectorAll("button, input, a, summary, .knopf, .knopf-zweit")]
    .filter((el) => el.type !== "hidden" && knopfartig(el) && sichtbar(el));
  const kaesten = els.map((el) => el.getBoundingClientRect());
  const treffer = [];
  for (let i = 0; i < els.length; i++) {
    for (let j = i + 1; j < els.length; j++) {
      const a = els[i], b = els[j];
      if (a.contains(b) || b.contains(a)) continue;
      const ra = kaesten[i], rb = kaesten[j];
      const waagerecht = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left); // > 0: überdecken sich in x
      const senkrecht = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top); // > 0: überdecken sich in y
      if (waagerecht > 2 && senkrecht > 2) continue; // echte Überlappung, meldet ueberlappungen()
      // Abstand auf der anderen Achse: negativ heißt, sie schneiden sich (≤ 2 px).
      let abstand = null;
      if (waagerecht > 0) abstand = -senkrecht; // übereinander
      else if (senkrecht > 0) abstand = -waagerecht; // nebeneinander
      if (abstand !== null && abstand < MINDEST) {
        treffer.push(`${name(a)} und ${name(b)} nur ${abstand.toFixed(1)} px auseinander`);
      }
    }
  }
  return treffer;
}

// Text, der in Randspalte, Listen, Titeln oder Kopf über seinen Kasten hinausläuft:
// Jedes Textstück wird mit dem Inhaltsbereich seines nächsten Block-Elternteils verglichen.
// (Absichtlich überstehende Hover-Flächen wie in der Bereichsliste zählen so nicht.)
function ueberlaeufe() {
  const treffer = [];
  const auswahl = ".kopf, .raster__rand, .liste-ruhig, .liste, h1, h2, h3";
  const gesehen = new Set();
  for (const wurzel of document.querySelectorAll(auswahl)) {
    const gang = document.createTreeWalker(wurzel, NodeFilter.SHOW_TEXT);
    for (let knoten = gang.nextNode(); knoten; knoten = gang.nextNode()) {
      if (gesehen.has(knoten) || !knoten.textContent.trim()) continue;
      gesehen.add(knoten);
      let block = knoten.parentElement;
      if (!block.checkVisibility()) continue;
      while (block && getComputedStyle(block).display.startsWith("inline") && block !== wurzel) {
        block = block.parentElement;
      }
      const stil = getComputedStyle(block);
      if (stil.overflowX !== "visible" || stil.textOverflow === "ellipsis") continue;
      const kasten = block.getBoundingClientRect();
      const links = kasten.left + parseFloat(stil.borderLeftWidth) + parseFloat(stil.paddingLeft);
      const rechts = kasten.right - parseFloat(stil.borderRightWidth) - parseFloat(stil.paddingRight);
      const bereich = document.createRange();
      bereich.selectNodeContents(knoten);
      for (const r of bereich.getClientRects()) {
        if (r.width > 0 && (r.right > rechts + 1 || r.left < links - 1)) {
          const klasse = typeof block.className === "string" ? block.className : "";
          treffer.push(`${block.tagName.toLowerCase()}.${klasse}: „${knoten.textContent.trim().slice(0, 50)}“ (${Math.round(r.right - rechts)} px)`);
          break;
        }
      }
    }
  }
  return treffer;
}

// Kontrast der kleinen Randüberschriften (Text gegen den ersten deckenden Hintergrund).
function randkontraste() {
  const farbe = (s) => s.match(/[\d.]+/g).map(Number);
  const hell = ([r, g, b]) => {
    const k = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * k(r) + 0.7152 * k(g) + 0.0722 * k(b);
  };
  const ergebnis = [];
  for (const el of document.querySelectorAll(".rand-abschnitt__titel")) {
    if (!el.checkVisibility()) continue;
    let hg = el, wert = null;
    while (hg) {
      const f = farbe(getComputedStyle(hg).backgroundColor);
      if (f.length < 4 || f[3] > 0.99) { wert = f; break; }
      hg = hg.parentElement;
    }
    wert = wert || [255, 255, 255];
    const [l1, l2] = [hell(farbe(getComputedStyle(el).color)), hell(wert)].sort((x, y) => y - x);
    ergebnis.push({ text: el.innerText.trim(), verhaeltnis: (l1 + 0.05) / (l2 + 0.05) });
  }
  return ergebnis;
}

// --- Ablauf -----------------------------------------------------------------

async function anmelden(browser) {
  const kontext = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const seite = await kontext.newPage();
  await seite.goto(`${BASIS}/anmelden`);
  await seite.fill('input[name="username"]', EMAIL);
  await seite.fill('input[name="password"]', PASSWORT);
  await Promise.all([seite.waitForURL((u) => !u.pathname.startsWith("/anmelden")), seite.click('button[type="submit"]')]);
  const zustand = await kontext.storageState();
  await kontext.close();
  return zustand;
}

async function adressen(browser, zustand) {
  const kontext = await browser.newContext({ storageState: zustand });
  const seite = await kontext.newPage();
  await seite.goto(`${BASIS}/bereiche/`);
  const bereich = await seite.locator(".bereichsuebersicht a", { hasText: /^Konzepte$/ }).first().getAttribute("href");
  await seite.goto(BASIS + bereich);
  const seitenadresse = await seite.locator("a", { hasText: LANGER_TITEL }).first().getAttribute("href");
  // Förderkonzept mit Kapiteln: Hauptseite, Unterkapitel „Lesepaten“ und Druckansicht.
  const konzeptadresse = await seite.locator("a", { hasText: "Förderkonzept" }).first().getAttribute("href");
  await seite.goto(BASIS + konzeptadresse);
  const kapiteladresse = await seite.locator("nav.konzept-inhalt a", { hasText: "Lesepaten" }).first().getAttribute("href");
  await kontext.close();
  const s = seitenadresse.replace(/\/?$/, "/");
  const k = konzeptadresse.replace(/\/?$/, "/");
  return [
    ["start", "/"],
    ["bereiche", "/bereiche/"],
    ["bereich", bereich],
    ["seite", s],
    ["bearbeiten", `${s}bearbeiten/`],
    ["neue-seite", "/seiten/neu"],
    ["neue-seite-formular", "/seiten/neu?vorlage="],
    ["verlauf", `${s}verlauf/`],
    ["beschluesse", "/beschluesse/"],
    ["suche", "/suche/?q=Schuleingangsphase"],
    ["dateien", "/dateien/"],
    ["arbeitsplaene", "/arbeitsplaene/"],
    ["arbeitsplan", "/arbeitsplaene/mathematik/"],
    ["verwaltung", "/verwaltung/"],
    ["konzept-haupt", k],
    ["konzept", kapiteladresse],
    ["konzept-druck", `${k}drucken/`],
    ["anmeldung", "/anmelden"],
  ];
}

async function seitePruefen(kontext, breite, name, adresse) {
  const wo = `${name} @ ${breite}`;
  notiz(`${wo}  ${adresse}`);
  const seite = await kontext.newPage();
  const konsole = [];
  seite.on("console", (m) => { if (m.type() === "error") konsole.push(m.text()); });
  seite.on("pageerror", (e) => konsole.push(String(e)));
  const antwort = await seite.goto(BASIS + adresse, { waitUntil: "networkidle" });
  if (!antwort || antwort.status() !== 200) melden(wo, `Status ${antwort ? antwort.status() : "ohne Antwort"}`);
  await seite.evaluate(() => document.fonts.ready);

  const { scrollWidth, innerWidth } = await seite.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth,
  }));
  if (scrollWidth > innerWidth) melden(wo, `waagerechtes Scrollen (${scrollWidth} > ${innerWidth} px)`);
  for (const t of await seite.evaluate(ueberlappungen)) melden(wo, `Überlappung: ${t}`);
  for (const t of await seite.evaluate(knopfabstaende)) melden(wo, `Knöpfe ohne Lücke: ${t}`);
  for (const t of await seite.evaluate(ueberlaeufe)) melden(wo, `Text läuft über: ${t}`);
  for (const k of await seite.evaluate(randkontraste)) {
    if (k.verhaeltnis < 4.5) melden(wo, `Kontrast „${k.text}“ nur ${k.verhaeltnis.toFixed(2)}:1`);
  }
  for (const k of konsole) melden(wo, `Konsole: ${k}`);

  if (name === "seite" && breite === 390) {
    // Lesereihenfolge Inhalt → Rand; „Bearbeiten“ steht am Handy über dem Text.
    const reihenfolge = await seite.evaluate(() => {
      const haupt = document.querySelector(".raster__haupt");
      const rand = document.querySelector(".raster__rand");
      const bearbeiten = [...document.querySelectorAll("a")].find(
        (a) => a.checkVisibility() && a.innerText.trim() === "Bearbeiten");
      const text = document.querySelector(".text");
      return {
        domReihenfolge: !!(haupt && rand && haupt.compareDocumentPosition(rand) & Node.DOCUMENT_POSITION_FOLLOWING),
        bearbeitenOben: !!(bearbeiten && text && bearbeiten.getBoundingClientRect().bottom <= text.getBoundingClientRect().top),
      };
    });
    if (!reihenfolge.domReihenfolge) melden(wo, "Randspalte steht im DOM nicht nach dem Inhalt");
    if (!reihenfolge.bearbeitenOben) melden(wo, "„Bearbeiten“ steht am Handy nicht über dem Text");
  }

  if (FOTOS.has(name) && FOTO_BREITEN.has(breite) || ALLE_FOTOS) {
    await seite.screenshot({ path: path.join(AUS, `neu-${name}-${breite}.png`), fullPage: true });
  }
  await seite.close();
}

async function ohneJavaScript(browser, zustand, seitenadresse) {
  const wo = "ohne JavaScript @ 390";
  notiz(wo);
  const kontext = await browser.newContext({
    storageState: zustand, javaScriptEnabled: false, viewport: { width: 390, height: 844 },
  });
  const seite = await kontext.newPage();
  await seite.goto(`${BASIS}/`);
  await seite.click(".kopf__menue > summary");
  if (!(await seite.locator(".kopf__menueliste").isVisible())) melden(wo, "☰-Menü geht nicht auf");
  else if (!(await seite.locator(".kopf__menueliste a", { hasText: "Bereiche" }).isVisible())) {
    melden(wo, "☰-Menü zeigt „Bereiche“ nicht");
  }

  // Hochladen in der Randspalte schickt normal ab; danach wieder entfernen.
  const dateiname = `abnahme-ohne-js-${Date.now()}.txt`;
  await seite.goto(BASIS + seitenadresse);
  await seite.setInputFiles("#anhang-dateien", {
    name: dateiname, mimeType: "text/plain", buffer: Buffer.from("Probe ohne JavaScript"),
  });
  const [antwort] = await Promise.all([
    seite.waitForNavigation(),
    seite.locator(".anhaenge__hochladen button[type=submit]").click(),
  ]);
  if (!antwort || antwort.status() !== 200) melden(wo, `Hochladen: Status ${antwort && antwort.status()}`);
  const zeile = seite.locator(".anhaenge__liste li", { hasText: dateiname });
  if ((await zeile.count()) !== 1) {
    melden(wo, "hochgeladene Datei erscheint nicht auf der Seite");
  } else {
    await Promise.all([seite.waitForNavigation(), zeile.locator("button[type=submit]").click()]);
    if (await seite.locator(".anhaenge__liste li", { hasText: dateiname }).count()) {
      melden(wo, "Probedatei ließ sich nicht wieder entfernen");
    }
  }
  await kontext.close();
}

async function drucken(browser, zustand, seitenadresse, konzeptdruck) {
  const kontext = await browser.newContext({ storageState: zustand, viewport: { width: 1280, height: 800 } });
  const seite = await kontext.newPage();
  for (const [name, adresse, querformat] of [
    ["seite", seitenadresse, false],
    ["seite-quer", seitenadresse, true],
    ["arbeitsplan", "/arbeitsplaene/mathematik/drucken/", false],
    ["konzept", konzeptdruck, false],
  ]) {
    const wo = `Druck ${name}`;
    notiz(wo);
    // Fenster so breit wie die bedruckte Fläche (A4 bei 96 dpi), damit Breiten-Regeln wie im
    // Druck greifen: Hochformat mit 15 mm Rand (schmaler als 64rem), Querformat randlos
    // (breiter als 64rem, also mit Randspalten-Raster, das der Druck aufheben muss).
    await seite.setViewportSize(querformat ? { width: 1123, height: 794 } : { width: 680, height: 1009 });
    await seite.goto(BASIS + adresse, { waitUntil: "networkidle" });
    await seite.emulateMedia({ media: "print" });
    const zustandDruck = await seite.evaluate(() => {
      const weg = (sel) => [...document.querySelectorAll(sel)].every((el) => !el.checkVisibility());
      const haupt = document.querySelector(".raster__haupt");
      const main = document.querySelector("main");
      return {
        kopfWeg: weg(".kopf") && weg(".kopf__menue"),
        knoepfeWeg: weg(".nur-schmal") && weg(".seite__aktionen"),
        randWeg: weg(".raster__rand"),
        voll: !haupt || haupt.getBoundingClientRect().width >= main.clientWidth * 0.95,
      };
    });
    if (!zustandDruck.kopfWeg) melden(wo, "Kopfleiste oder ☰ im Druck sichtbar");
    if (!zustandDruck.randWeg) melden(wo, "Randspalte im Druck sichtbar");
    if (!zustandDruck.knoepfeWeg) melden(wo, "Aktionsknöpfe (Bearbeiten …) im Druck sichtbar");
    if (!zustandDruck.voll) melden(wo, "Seitentext füllt im Druck nicht die Breite");
    if (name === "konzept") {
      // Kapitel nummeriert und vollständig; jedes Kapitel der ersten Ebene auf neuer Seite.
      const gliederung = await seite.evaluate(() => ({
        h2: [...document.querySelectorAll("main h2")].map((h) => h.innerText.trim()),
        h3: [...document.querySelectorAll("main h3")].map((h) => h.innerText.trim()),
        umbruch: [...document.querySelectorAll(".konzept-druck__kapitel")]
          .every((el) => getComputedStyle(el).breakBefore === "page"),
      }));
      const h2 = ["1 Diagnose", "2 Förderung im Unterricht", "3 Zusammenarbeit mit Eltern"];
      const h3 = ["2.1 Lesepaten", "2.2 Rechenförderung"];
      if (JSON.stringify(gliederung.h2) !== JSON.stringify(h2)) melden(wo, `Kapitel: ${gliederung.h2.join(", ")}`);
      if (JSON.stringify(gliederung.h3) !== JSON.stringify(h3)) melden(wo, `Unterkapitel: ${gliederung.h3.join(", ")}`);
      if (!gliederung.umbruch) melden(wo, "kein Seitenumbruch vor einem Kapitel");
    }
    const rand = querformat ? "0" : "15mm";
    await seite.pdf({
      path: path.join(DRUCK, `neu-druck-${name}.pdf`), format: "A4", landscape: querformat,
      printBackground: true, margin: { top: rand, right: rand, bottom: rand, left: rand },
    });
    await seite.emulateMedia({ media: "screen" });
  }
  await kontext.close();
  notiz(`Druck-PDFs in ${DRUCK}`);
}

const browser = await chromium.launch(startoptionen);
try {
  const zustand = await anmelden(browser);
  const liste = await adressen(browser, zustand);
  const seitenadresse = liste.find(([n]) => n === "seite")[1];
  for (const breite of BREITEN) {
    const angemeldet = await browser.newContext({ storageState: zustand, viewport: { width: breite, height: HOEHE[breite] } });
    const gast = await browser.newContext({ viewport: { width: breite, height: HOEHE[breite] } });
    for (const [name, adresse] of liste) {
      await seitePruefen(name === "anmeldung" ? gast : angemeldet, breite, name, adresse);
    }
    await angemeldet.close();
    await gast.close();
  }
  await ohneJavaScript(browser, zustand, seitenadresse);
  const konzeptdruck = liste.find(([n]) => n === "konzept-druck")[1];
  await drucken(browser, zustand, seitenadresse, konzeptdruck);
} catch (e) {
  fehler.push(`Abbruch: ${e && e.stack ? e.stack : e}`);
} finally {
  await browser.close();
}

if (fehler.length) {
  console.log(`\n${fehler.length} Fehler:`);
  for (const f of fehler) console.log(`- ${f}`);
  process.exit(1);
}
console.log("\nAlles in Ordnung.");
