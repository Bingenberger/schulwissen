/* Schulwissen – kleine Helfer für die Oberfläche.
 *
 * Schlagwort-Eingabe: Aus dem Textfeld „Schlagworte“ (Komma-getrennt) werden
 * Pillen mit einem Eingabefeld daneben. Enter oder Komma fügt ein Schlagwort
 * hinzu, Rücktaste im leeren Feld entfernt das letzte. Vorschläge kommen vom
 * Server (data-vorschlaege). Ohne JavaScript bleibt das einfache Textfeld.
 */
(function () {
  "use strict";

  function teilen(wert) {
    const liste = [];
    wert.split(",").forEach((w) => {
      w = w.trim().replace(/\s+/g, " ");
      if (w && !liste.includes(w)) liste.push(w);
    });
    return liste;
  }

  function schlagworteAufbauen(feld) {
    const quelle = feld.querySelector("input[data-schlagworte]");
    if (!quelle || feld.dataset.fertig) return;
    feld.dataset.fertig = "ja";
    const adresse = feld.dataset.vorschlaege;
    let worte = teilen(quelle.value);

    const rahmen = document.createElement("div");
    rahmen.className = "schlagwort-eingabe";
    const pillen = document.createElement("ul");
    pillen.className = "schlagwort-eingabe__pillen";
    pillen.setAttribute("aria-label", "Gewählte Schlagworte");
    const eingabe = document.createElement("input");
    eingabe.type = "text";
    eingabe.id = quelle.id;
    eingabe.autocomplete = "off";
    eingabe.placeholder = "Schlagwort eingeben …";
    eingabe.setAttribute("role", "combobox");
    eingabe.setAttribute("aria-autocomplete", "list");
    eingabe.setAttribute("aria-expanded", "false");
    const hilfe = feld.querySelector(".feld__hilfe");
    if (hilfe) {
      hilfe.textContent = "Mit Enter oder Komma hinzufügen.";
      hilfe.id = quelle.id + "_hilfe";
      eingabe.setAttribute("aria-describedby", hilfe.id);
    }
    const liste = document.createElement("ul");
    liste.className = "schlagwort-eingabe__vorschlaege";
    liste.id = quelle.id + "_vorschlaege";
    liste.setAttribute("role", "listbox");
    liste.hidden = true;
    eingabe.setAttribute("aria-controls", liste.id);

    // Das ursprüngliche Feld trägt weiter den Wert, ist aber unsichtbar.
    quelle.type = "hidden";
    quelle.removeAttribute("id");
    rahmen.append(pillen, eingabe);
    quelle.after(rahmen, liste);

    let aktiv = -1;
    let timer;
    let anfrage = 0;

    function schreiben() {
      quelle.value = worte.join(", ");
      pillen.replaceChildren(
        ...worte.map((wort, i) => {
          const li = document.createElement("li");
          li.className = "schlagwort";
          li.append(wort);
          const weg = document.createElement("button");
          weg.type = "button";
          weg.className = "schlagwort__weg";
          weg.textContent = "×";
          weg.setAttribute("aria-label", `„${wort}“ entfernen`);
          weg.addEventListener("click", () => {
            worte.splice(i, 1);
            schreiben();
            eingabe.focus();
          });
          li.append(weg);
          return li;
        }),
      );
    }

    function hinzufuegen(text) {
      teilen(text).forEach((w) => {
        if (!worte.some((x) => x.toLowerCase() === w.toLowerCase())) worte.push(w);
      });
      eingabe.value = "";
      schliessen();
      schreiben();
    }

    function schliessen() {
      liste.hidden = true;
      liste.replaceChildren();
      aktiv = -1;
      eingabe.setAttribute("aria-expanded", "false");
      eingabe.removeAttribute("aria-activedescendant");
    }

    function markieren(index) {
      const optionen = [...liste.children];
      if (!optionen.length) return;
      aktiv = (index + optionen.length) % optionen.length;
      optionen.forEach((o, i) => o.setAttribute("aria-selected", String(i === aktiv)));
      eingabe.setAttribute("aria-activedescendant", optionen[aktiv].id);
    }

    function zeigen(vorschlaege) {
      const neu = vorschlaege.filter((v) => !worte.includes(v));
      if (!neu.length || document.activeElement !== eingabe) return schliessen();
      liste.replaceChildren(
        ...neu.map((v, i) => {
          const li = document.createElement("li");
          li.id = `${liste.id}_${i}`;
          li.setAttribute("role", "option");
          li.setAttribute("aria-selected", "false");
          li.textContent = v;
          li.addEventListener("mousedown", (e) => {
            e.preventDefault();
            hinzufuegen(v);
          });
          return li;
        }),
      );
      aktiv = -1;
      liste.hidden = false;
      eingabe.setAttribute("aria-expanded", "true");
    }

    function laden() {
      if (!adresse) return;
      const nummer = ++anfrage;
      const url = `${adresse}?q=${encodeURIComponent(eingabe.value.trim())}`;
      fetch(url, { headers: { Accept: "application/json" }, credentials: "same-origin" })
        .then((r) => (r.ok ? r.json() : { vorschlaege: [] }))
        .then((d) => nummer === anfrage && zeigen(d.vorschlaege || []))
        .catch(schliessen);
    }

    eingabe.addEventListener("input", () => {
      if (eingabe.value.includes(",")) return hinzufuegen(eingabe.value);
      clearTimeout(timer);
      timer = setTimeout(laden, 150);
    });
    eingabe.addEventListener("focus", laden);
    eingabe.addEventListener("blur", () => {
      if (eingabe.value.trim()) hinzufuegen(eingabe.value);
      schliessen();
    });
    eingabe.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (liste.hidden) return laden();
        markieren(aktiv + (e.key === "ArrowDown" ? 1 : -1));
      } else if (e.key === "Enter") {
        e.preventDefault(); // Enter speichert nicht das ganze Formular.
        if (!liste.hidden && aktiv >= 0) hinzufuegen(liste.children[aktiv].textContent);
        else if (eingabe.value.trim()) hinzufuegen(eingabe.value);
      } else if (e.key === "Escape") {
        schliessen();
      } else if (e.key === "Backspace" && !eingabe.value && worte.length) {
        worte.pop();
        schreiben();
      }
    });
    // Ein angefangenes Wort nicht verlieren, wenn direkt gespeichert wird.
    quelle.form?.addEventListener("submit", () => {
      if (eingabe.value.trim()) hinzufuegen(eingabe.value);
    });
    rahmen.addEventListener("click", (e) => {
      if (e.target === rahmen || e.target === pillen) eingabe.focus();
    });

    schreiben();
  }

  /* Seitenwahl für „Verwandte Seiten“: Titel tippen, aus der Liste wählen,
   * die Seite wird sofort verbunden (Formular per HTMX). Ohne JavaScript
   * schickt das Formular den getippten Titel, der Server sucht ihn. */
  function seitenwahlAufbauen(formular) {
    if (formular.dataset.fertig) return;
    formular.dataset.fertig = "ja";
    const eingabe = formular.querySelector('input[name="suche"]');
    const nach = formular.querySelector('input[name="nach"]');
    const liste = document.createElement("ul");
    liste.className = "schlagwort-eingabe__vorschlaege";
    liste.id = eingabe.id + "_liste";
    liste.setAttribute("role", "listbox");
    liste.hidden = true;
    formular.append(liste);
    eingabe.setAttribute("role", "combobox");
    eingabe.setAttribute("aria-autocomplete", "list");
    eingabe.setAttribute("aria-expanded", "false");
    eingabe.setAttribute("aria-controls", liste.id);

    let treffer = [];
    let aktiv = -1;
    let timer;
    let anfrage = 0;

    function schliessen() {
      liste.hidden = true;
      liste.replaceChildren();
      aktiv = -1;
      eingabe.setAttribute("aria-expanded", "false");
      eingabe.removeAttribute("aria-activedescendant");
    }
    function waehlen(seite) {
      nach.value = seite.id;
      eingabe.value = seite.titel;
      schliessen();
      formular.requestSubmit();
    }
    function zeigen() {
      if (!treffer.length || document.activeElement !== eingabe) return schliessen();
      liste.replaceChildren(
        ...treffer.map((seite, i) => {
          const li = document.createElement("li");
          li.id = `${liste.id}_${i}`;
          li.setAttribute("role", "option");
          li.setAttribute("aria-selected", "false");
          li.textContent = seite.titel;
          li.addEventListener("mousedown", (e) => {
            e.preventDefault();
            waehlen(seite);
          });
          return li;
        }),
      );
      aktiv = -1;
      liste.hidden = false;
      eingabe.setAttribute("aria-expanded", "true");
    }
    function laden() {
      const nummer = ++anfrage;
      const q = encodeURIComponent(eingabe.value.trim());
      fetch(`${formular.dataset.seitensuche}&q=${q}`, { credentials: "same-origin" })
        .then((r) => (r.ok ? r.json() : { seiten: [] }))
        .then((d) => {
          if (nummer !== anfrage) return;
          treffer = d.seiten || [];
          zeigen();
        })
        .catch(schliessen);
    }

    eingabe.addEventListener("input", () => {
      nach.value = "";
      clearTimeout(timer);
      timer = setTimeout(laden, 150);
    });
    eingabe.addEventListener("focus", laden);
    eingabe.addEventListener("blur", schliessen);
    eingabe.addEventListener("keydown", (e) => {
      const optionen = [...liste.children];
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && optionen.length) {
        e.preventDefault();
        aktiv = (aktiv + (e.key === "ArrowDown" ? 1 : -1) + optionen.length) % optionen.length;
        optionen.forEach((o, i) => o.setAttribute("aria-selected", String(i === aktiv)));
        eingabe.setAttribute("aria-activedescendant", optionen[aktiv].id);
      } else if (e.key === "Enter" && !liste.hidden && aktiv >= 0) {
        e.preventDefault();
        waehlen(treffer[aktiv]);
      } else if (e.key === "Escape") {
        schliessen();
      }
    });
  }

  /* Verwaltung: Redirect-URI kopieren. Ohne JavaScript bleibt der Knopf
   * versteckt, und die Adresse lässt sich im Feld markieren. */
  function kopierknopfAufbauen(knopf) {
    if (knopf.dataset.fertig) return;
    knopf.dataset.fertig = "ja";
    const feld = document.getElementById(knopf.dataset.kopieren);
    if (!feld) return;
    knopf.hidden = false;
    feld.addEventListener("focus", () => feld.select());
    knopf.addEventListener("click", () => {
      feld.select();
      const fertig = () => {
        knopf.textContent = "Kopiert ✓";
        setTimeout(() => (knopf.textContent = "Kopieren"), 2000);
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(feld.value).then(fertig, () => feld.select());
      } else if (document.execCommand && document.execCommand("copy")) {
        fertig();
      }
    });
  }

  /* Verwaltung: Ordner im Baum auswählen füllt das Formular darunter,
   * ohne die Seite neu zu laden (ohne JavaScript: Link mit ?wahl=). */
  document.addEventListener("click", (e) => {
    const link = e.target.closest && e.target.closest("[data-ordner-wahl]");
    const pfad = document.getElementById("id_pfad");
    const name = document.getElementById("id_name");
    if (!link || !pfad || !name) return;
    e.preventDefault();
    pfad.value = link.dataset.ordnerWahl;
    name.value = link.dataset.ordnerWahl.split("/").pop();
    name.focus();
    name.select();
    pfad.closest("form").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  /* Zu große Dateien gar nicht erst losschicken: Der Proxy davor würde sie
   * abweisen, und die getippte Seite wäre weg. Die Grenze steht am Feld
   * (data-max-bytes, aus SW_ANHANG_MAX_MB); der Server prüft trotzdem. */
  function mb(byte) {
    return (byte / (1024 * 1024)).toFixed(1).replace(/\.0$/, "").replace(".", ",");
  }

  function dateiPruefen(feld) {
    const grenze = Number(feld.dataset.maxBytes);
    const dateien = [...(feld.files || [])];
    let text = "";
    if (grenze > 0) {
      const zuGross = dateien.find((d) => d.size > grenze);
      const summe = dateien.reduce((s, d) => s + d.size, 0);
      if (zuGross) {
        text =
          `„${zuGross.name}“ ist zu groß. Eine Datei darf höchstens ${mb(grenze)} MB haben. ` +
          "Lege große Dateien bitte in die Nextcloud und verknüpfe sie.";
      } else if (summe > grenze) {
        text =
          `Zusammen sind die Dateien größer als ${mb(grenze)} MB. ` +
          "Wähle bitte weniger auf einmal aus und lade den Rest danach hoch.";
      }
    }
    const id = (feld.id || feld.name) + "_zu_gross";
    let meldung = document.getElementById(id);
    if (text && !meldung) {
      meldung = document.createElement("span");
      meldung.id = id;
      meldung.className = "feld__fehler";
      meldung.setAttribute("role", "alert");
      feld.after(meldung);
      const beschrieben = feld.getAttribute("aria-describedby");
      feld.setAttribute("aria-describedby", beschrieben ? `${beschrieben} ${id}` : id);
    }
    if (meldung) {
      meldung.textContent = text;
      meldung.hidden = !text;
    }
    if (text) feld.setAttribute("aria-invalid", "true");
    else feld.removeAttribute("aria-invalid");
    feld.setCustomValidity(text);
    return !text;
  }

  document.addEventListener("change", (e) => {
    if (e.target.matches && e.target.matches("input[type=file][data-max-bytes]")) {
      dateiPruefen(e.target);
    }
    // Auswahllisten mit data-sofort-absenden (z. B. Gremienfilter) schicken ihr
    // Formular gleich ab; ohne JavaScript gibt es dafür einen Knopf.
    if (e.target.matches && e.target.matches("select[data-sofort-absenden]") && e.target.form) {
      e.target.form.requestSubmit ? e.target.form.requestSubmit() : e.target.form.submit();
    }
  });
  // Auch beim Abschicken (vor HTMX, das am Formular selbst lauscht).
  document.addEventListener(
    "submit",
    (e) => {
      const felder = [...e.target.querySelectorAll("input[type=file][data-max-bytes]")];
      const falsch = felder.filter((f) => !dateiPruefen(f));
      if (falsch.length) {
        e.preventDefault();
        e.stopImmediatePropagation();
        falsch[0].focus();
      }
    },
    true,
  );

  /* Scheitert eine HTMX-Anfrage, sagen wir es – statt dass nichts passiert. */
  const ALLGEMEIN = "Das hat nicht geklappt. Bitte versuch es gleich noch einmal.";

  function netzfehlerZeigen(text) {
    const platz = document.getElementById("netzfehler");
    if (!platz) return;
    platz.querySelector("p").textContent = text;
    platz.hidden = false;
  }

  function netzfehlerText(status) {
    const platz = document.getElementById("netzfehler");
    if (status === 413) {
      const grenze = platz && platz.dataset.maxMb;
      return (
        "Die Datei ist zu groß" +
        (grenze ? ` – höchstens ${grenze.replace(".", ",")} MB.` : ".") +
        " Lege große Dateien bitte in die Nextcloud und verknüpfe sie."
      );
    }
    if (status === 403) {
      return (
        "Das darfst du hier nicht – oder du bist nicht mehr angemeldet. " +
        "Lade die Seite bitte neu und versuch es noch einmal."
      );
    }
    return ALLGEMEIN;
  }

  document.addEventListener("htmx:responseError", (e) => {
    netzfehlerZeigen(netzfehlerText(e.detail.xhr ? e.detail.xhr.status : 0));
  });
  document.addEventListener("htmx:sendError", () => netzfehlerZeigen(ALLGEMEIN));
  document.addEventListener("htmx:afterRequest", (e) => {
    const platz = document.getElementById("netzfehler");
    if (platz && e.detail.successful) platz.hidden = true;
  });
  document.addEventListener("click", (e) => {
    if (e.target.closest && e.target.closest("[data-netzfehler-zu]")) {
      document.getElementById("netzfehler").hidden = true;
    }
  });

  // Vorschaufenster: Ein normaler Klick auf einen Link mit data-vorschau lädt
  // die Vorschau in das <dialog id="vorschau">. Strg/⌘/Umschalt/Alt-Klick,
  // Mittelklick und Seiten ohne JavaScript nutzen weiter das href des Links.
  let vorschauAusloeser = null;
  let vorschauNummer = 0;

  function vorschauFuellen(inhalt, titelText, text, link) {
    const titel = document.createElement("h2");
    titel.className = "vorschau__titel";
    titel.id = "vorschau-titel";
    titel.textContent = titelText;
    const absatz = document.createElement("p");
    absatz.className = "leise";
    absatz.textContent = text;
    inhalt.replaceChildren(titel, absatz);
    if (link) {
      const weiter = document.createElement("a");
      weiter.className = "knopf-zweit";
      weiter.href = link.href;
      if (link.target) {
        weiter.target = link.target;
        weiter.rel = "noopener";
      }
      weiter.textContent = "Datei so öffnen";
      const zeile = document.createElement("p");
      zeile.className = "vorschau__knoepfe";
      zeile.appendChild(weiter);
      inhalt.appendChild(zeile);
    }
  }

  function vorschauOeffnen(link) {
    const fenster = document.getElementById("vorschau");
    const inhalt = fenster && fenster.querySelector("[data-vorschau-inhalt]");
    if (!inhalt || typeof fenster.showModal !== "function") return false;
    const nummer = ++vorschauNummer;
    vorschauAusloeser = link;
    vorschauFuellen(inhalt, "Vorschau", "Die Vorschau wird geladen …");
    if (!fenster.open) fenster.showModal();
    fenster.querySelector("[data-vorschau-zu]").focus();
    fetch(link.dataset.vorschau, { credentials: "same-origin" })
      .then((r) => {
        // Umgeleitet (z. B. zur Anmeldung) zählt als Fehler.
        if (!r.ok || r.redirected) throw new Error(String(r.status));
        return r.text();
      })
      .then((html) => {
        if (nummer === vorschauNummer && fenster.open) inhalt.innerHTML = html;
      })
      .catch(() => {
        if (nummer !== vorschauNummer || !fenster.open) return;
        vorschauFuellen(
          inhalt,
          "Vorschau",
          "Die Vorschau konnte nicht geladen werden. Du kannst die Datei trotzdem öffnen.",
          link
        );
      });
    return true;
  }

  document.addEventListener("click", (e) => {
    const link = e.target.closest && e.target.closest("a[data-vorschau]");
    if (!link || e.defaultPrevented) return;
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    if (vorschauOeffnen(link)) e.preventDefault();
  });

  document.addEventListener("click", (e) => {
    const fenster = document.getElementById("vorschau");
    if (!fenster || !fenster.open) return;
    if (e.target.closest && e.target.closest("[data-vorschau-zu]")) {
      fenster.close();
      return;
    }
    // Klick auf den abgedunkelten Hintergrund (außerhalb des Fensters).
    if (e.target === fenster) {
      const r = fenster.getBoundingClientRect();
      const drinnen =
        e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
      if (!drinnen) fenster.close();
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    const fenster = document.getElementById("vorschau");
    if (!fenster) return;
    fenster.addEventListener("close", () => {
      // Das close-Ereignis kommt verzögert; ist das Fenster schon wieder offen, nichts tun.
      if (fenster.open) return;
      vorschauNummer++; // laufende Anfrage verwerfen
      fenster.querySelector("[data-vorschau-inhalt]").replaceChildren();
      const link = vorschauAusloeser;
      vorschauAusloeser = null;
      if (link && link.isConnected) link.focus();
    });
  });

  function aufbauen(wurzel) {
    wurzel.querySelectorAll("[data-kopieren]").forEach(kopierknopfAufbauen);
    wurzel.querySelectorAll(".schlagwort-feld").forEach(schlagworteAufbauen);
    wurzel.querySelectorAll("form[data-seitensuche]").forEach(seitenwahlAufbauen);
  }

  /* Steckbrief eines Unterrichtsvorhabens (Alpine-Komponente „steckbrief“):
   * blendet die Ritual-Felder ein und Quartal aus und filtert die Kompetenzauswahl
   * nach Suchtext und den Stufen der angehakten Jahrgänge (wie lehrplan.stufen_fuer).
   * Gewählte Kompetenzen bleiben immer sichtbar. Ohne JavaScript ist alles sichtbar.
   * Diese Datei lädt vor Alpine, damit die Komponente beim Start schon bekannt ist.
   */
  document.addEventListener("alpine:init", () => {
    window.Alpine.data("steckbrief", () => {
      let wurzel = null;
      return {
        ritual: false,
        jahrgaenge: [],
        gewaehlt: {},
        suche: "",
        alle: false,
        init() {
          wurzel = this.$el;
          this.lesen();
          wurzel.addEventListener("change", () => this.lesen());
        },
        lesen() {
          this.ritual = Boolean(wurzel.querySelector('input[name="ritual"]:checked'));
          this.jahrgaenge = Array.from(
            wurzel.querySelectorAll('input[name="jahrgaenge"]:checked'),
            (e) => Number(e.value),
          );
          const wahl = {};
          wurzel.querySelectorAll(".ap-wahl input:checked").forEach((e) => {
            if (e.value) wahl[e.name] = e.value;
          });
          this.gewaehlt = wahl;
        },
        stufen() {
          const jg = this.jahrgaenge;
          if (this.alle || !jg.length) return null;
          if (jg.every((j) => j <= 2)) return ["S", "D"];
          if (jg.every((j) => j >= 3)) return ["K", "D"];
          return null;
        },
        hinweis() {
          return this.stufen() ? "Gezeigt wird, was zu den gewählten Jahrgängen passt." : "";
        },
        sichtbar(el) {
          if (this.gewaehlt["k_" + el.dataset.id]) return true;
          const wort = this.suche.trim().toLowerCase();
          if (wort && !el.dataset.text.includes(wort)) return false;
          const stufen = this.stufen();
          return !stufen || stufen.includes(el.dataset.stufe);
        },
        sichtbarIn(el) {
          return Array.from(el.querySelectorAll("[data-id]")).some((e) => this.sichtbar(e));
        },
      };
    });
  });

  // „Neue Seite“: Nextcloud-Dateien im Dialog auswählen; verknüpft wird beim Anlegen.
  document.addEventListener("click", (e) => {
    const waehlen = e.target.closest("[data-nc-waehlen]");
    if (waehlen) {
      const liste = document.getElementById("nc-auswahl");
      if (!liste) return;
      const wert = waehlen.dataset.ordner + "|" + waehlen.dataset.pfad;
      const da = Array.from(liste.querySelectorAll("input[name=nextcloud]")).some(
        (i) => i.value === wert
      );
      if (!da) {
        const li = document.createElement("li");
        const symbol = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        symbol.setAttribute("class", "symbol");
        symbol.setAttribute("aria-hidden", "true");
        const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
        use.setAttribute("href", "#s-wolke");
        symbol.appendChild(use);
        const name = document.createElement("span");
        name.textContent = waehlen.dataset.name;
        const feld = document.createElement("input");
        feld.type = "hidden";
        feld.name = "nextcloud";
        feld.value = wert;
        const weg = document.createElement("button");
        weg.type = "button";
        weg.className = "knopf-zweit";
        weg.dataset.ncEntfernen = "";
        weg.textContent = "Entfernen";
        weg.setAttribute("aria-label", "„" + waehlen.dataset.name + "“ entfernen");
        li.append(symbol, name, feld, weg);
        liste.appendChild(li);
      }
      waehlen.textContent = "Ausgewählt";
      waehlen.disabled = true;
      return;
    }
    const entfernen = e.target.closest("[data-nc-entfernen]");
    if (!entfernen) return;
    const li = entfernen.closest("li");
    const wert = li.querySelector("input[name=nextcloud]").value;
    document.querySelectorAll("[data-nc-waehlen]").forEach((k) => {
      if (k.dataset.ordner + "|" + k.dataset.pfad === wert) {
        k.disabled = false;
        k.textContent = "Auswählen";
      }
    });
    li.remove();
  });

  // Beim Blättern im Dialog schon Gewähltes als „Ausgewählt“ zeigen.
  document.addEventListener("htmx:afterSwap", (e) => {
    const liste = document.getElementById("nc-auswahl");
    if (!liste || !e.target.querySelectorAll) return;
    const gewaehlt = new Set(
      Array.from(liste.querySelectorAll("input[name=nextcloud]")).map((i) => i.value)
    );
    e.target.querySelectorAll("[data-nc-waehlen]").forEach((k) => {
      if (gewaehlt.has(k.dataset.ordner + "|" + k.dataset.pfad)) {
        k.disabled = true;
        k.textContent = "Ausgewählt";
      }
    });
  });

  document.addEventListener("DOMContentLoaded", () => {
    aufbauen(document);
    // Nach dem Austausch durch HTMX neu aufbauen und weiter tippen können.
    document.body.addEventListener("htmx:afterSettle", (e) => {
      aufbauen(e.target);
      const suche = e.target.querySelector && e.target.querySelector("#verwandt-suche");
      if (suche) suche.focus({ preventScroll: true });
    });
  });
})();
