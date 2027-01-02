# TASKS

Laufende Aufgabenverfolgung. Ergänzt das Tuning-Board (Artifact) um die
arbeitsfähige Liste. Board = wo wir stehen, diese Datei = was zu tun ist.

## Ziel

**Alle Board-Kategorien auf > 80.** Nicht eine Kategorie perfekt, sondern
alle über die Linie — der schwächste Wert bestimmt, wie zuverlässig sich
das System anfühlt. Nach jeder erledigten Aufgabe den Reifegrad im Board
nachziehen und begründen, warum er gestiegen ist.

Board: https://claude.ai/code/artifact/0825e233-df25-4703-9101-1e43213e530b

Stand 2026-08-26 früh (Ausgangswerte): Tracking 62 · TPU 60 · Hybrid 45 ·
Kleine Objekte 45 · Einstufung 40 · Code-Hygiene 40 · Messbarkeit 45 ·
Datenhaltbarkeit 25 · User-Einstufungen 18 · Schwellen-Dynamik 15 ·
Rückfragen 15 · Lernen 14.

Die vier untersten (Lernen, Rückfragen, Schwellen-Dynamik,
User-Einstufungen) hängen alle am selben Fundament: **C4, der
Feedback-Ledger.** Ohne ihn ist dort kein Fortschritt möglich, mit ihm
werden alle vier gleichzeitig beweglich. Deshalb hat C4 Vorrang vor allem
anderen im unteren Feld.

Reihenfolge-Prinzip: erst messen (V2, M1), dann bauen. Eine Verbesserung,
die sich nicht am Replay oder an einer Log-Zahl zeigen lässt, zählt nicht.

## Backlog

`BACKLOG.md` (Architekt, `b25a6af`) hält 33 Arbeitspakete über alle zwölf
Kategorien — jedes mit verifizierter `file:line`-Begründung, **disjunktem
Dateibereich** für parallele Bearbeitung, Abhängigkeiten und Abnahme.
Diese Datei hier bleibt die Kurzliste; das Backlog ist die Arbeitsvorlage.

Kritischer Pfad laut Architekt: `HYG-2 → CORP-1 → {THR-2 → THR-3 |
ASK-1 → ASK-2 | CORP-3}`.

**Vom Architekten widerlegte Annahmen aus dieser Datei:**
- **T1 war falsch begründet.** `predicted_bbox` hatte bereits ein
  Bewegungsmodell. Die echten Defekte waren das Bootstrap-Loch
  (eine Spur mit einem Sample wurde rein positionsbasiert zugeordnet)
  und eine Begrenzung, die die Reichweite statt des Rauschens deckelte.
  Behoben in `ccc103a` + `9822511`, mit Messungen.
- **`_log_decision` ist nicht tot** — es hat einen Aufrufer, der auf einer
  `cam_id` hängt, die niemand übergibt. Das sind genau die fehlenden
  „warum hat es nicht ausgelöst"-Begründungen. Verdrahten, nicht löschen.
  (`safe_cam_id` und `CatRegistry` sind dagegen wirklich tot.)
- **A4 ist schlimmer als notiert** — vier unabhängige Defekte im
  Identitäts-Crop, und es ist ein 64-Bit-dHash, kein Histogramm, wie
  CLAUDE.md behauptet.

**Der größte Hebel steht nicht im Backlog:** S1. Die Live-Push-Schwellen
stehen weiter auf den Auslieferungswerten, während die Erkennung bei 0.45
bestätigt. Eine Minute in der Oberfläche wiegt schwerer als die Hälfte
der 33 Pakete.

## Arbeitsrhythmus

**Board nach jeweils 2–3 erledigten Aufgaben aktualisieren** — nicht nach
jedem Commit (Rauschen) und nicht erst am Schluss (dann ist der Stand
tagelang falsch). Aktualisiert wird nur, wenn sich fachlich etwas bewegt
hat: neuer Reifegrad mit Begründung, Protokolleintrag, geänderte
Reihenfolge. Reine Doku-Commits lösen keine Aktualisierung aus.

Das Board ist dieselbe Datei und dieselbe URL wie bisher — im Scratchpad
neu schreiben und mit demselben Pfad erneut veröffentlichen, damit der
Link stabil bleibt. Liegt der Scratchpad-Pfad nach einem Reset nicht mehr
vor: Inhalt per `action: "read"` von der URL holen, bearbeiten, mit `url`
zurückschreiben.

Status: `[ ]` offen · `[~]` in Arbeit · `[x]` erledigt · `[!]` blockiert
· `[-]` verworfen

Reihenfolge = Wirkung ÷ Risiko. IDs bleiben stabil, auch nach Erledigung.

---

## Sofort · reine Einstellungen, kein Code

Bestätigt am 2026-08-26 gegen die Live-`settings.json`.

- [ ] **S1 · Push-Schwellen senken** — der bewiesene Hauptblocker.
      Live steht exakt der Auslieferungsstand: `person 0.85`, `squirrel 0.80`.
      Die Erkennung bestätigt aber schon ab `0.45`, und eine klar sichtbare
      Person misst real `0.28–0.84` (Projektkommentar `settings/defaults.py:68`).
      Ergebnis: Clip wird gespeichert, Nachricht nie gesendet.
      → `person` und `squirrel` auf `0.45`.
- [ ] **S2 · `push` für `bird` und `cat` entscheiden** — beide stehen auf
      `false`, senden also nie, unabhängig vom Score. Für ein Projekt, das
      Vögel am Futterplatz zählt, vermutlich ungewollt — aber es ist eine
      Geschmacksfrage (Spam-Schutz), deshalb deine Entscheidung.
- [ ] **S3 · `roi_mode` auf Squirrel Town einschalten** — steht auf allen
      drei Kameras auf `off`/`None`, die Kachelung ist damit komplett inert.
      `roi` (Motion-Crop) ist der richtige Modus, nicht `2x2`/`3x3`
      (siehe N3).
- [x] **S4 · `wildlife.enabled`** — steht bereits auf `True`. Erledigt.
- [x] **S5 · `squirrel` im `object_filter` von Squirrel Town** — bereits
      enthalten. Erledigt.

## Code · hoher Wert, überschaubares Risiko

- [x] **C1 · Crop vor der Wildlife-Klassifikation** — `21932c5`.
      Der Klassifikator bekam das **volle 4-MP-Bild** auf 224×224 gequetscht.
      Jetzt: gepaddeter Crop um die Bewegungsbox (30 % Rand, min. 96 px),
      Rückfall auf das Vollbild nur ohne Bewegungsbox. Bei typischer
      Motivgröße sieht das Modell jetzt <5 % der Bildfläche statt 100 %.
      Enthielt zugleich den R1-Teilschritt: Block als eigenes
      `_wildlife_stage.py`-Mixin extrahiert, `_main_loop.py` 885→807 Zeilen.
      19 neue Tests.
- [x] **C2 · Klassifikatoren auf die CPU** — `6427515`. Bird- und
      Wildlife-Klassifikator haben jetzt `prefer_cpu=True` als Default, der
      Detektor behält die TPU. Damit hält die TPU EIN Modell statt drei, und
      das Neuschreiben des 8-MB-Parameter-Caches über USB (bisher mehrfach pro
      Wildtier-Frame) entfällt. Per `prefer_cpu: false` je Stufe umkehrbar.
      4 Tests, 2 schlagen gegen den alten Stand fehl.
- [ ] **C3 · Kachel-Pass dauerhaft auf der CPU** — `detection_tiling.py` ist
      bereits detektor-agnostisch (`tiled_detect(detector, …)`), lässt sich
      also ohne Umbau mit einem CPU-Detektor bestücken. Heute feuert die
      Kachelung nur, wenn der Vollbild-Pass **null** Treffer hatte — eine
      schwache Fehlerkennung („Katze" 0.30) verhindert die Rettung komplett.
      Liefert nebenbei das Uneinigkeits-Signal für A2.
- [~] **C4 · Feedback-Ledger** — Modul fertig (`0cd6a5c`,
      `app/app/detection_feedback.py`), **Verdrahtung offen**.
      Append-only JSONL unter `storage/_diag/`, zwei Satzarten (`alert` mit
      Kamera/Label/Score/Schwelle, `verdict` mit richtig-falsch und
      Korrektur-Label), verbunden über `event_id`. Robust gegen abgerissene
      Zeilen und nebenläufige Schreiber, größenbegrenzt mit einer
      Vorgängergeneration. 19 Tests.
      OFFEN: `record_alert` im Sendepfad und `record_verdict` im
      Telegram-Callback aufrufen — beides in `telegram_bot/`, wartet auf den
      Merge der Telegram-Härtung (C6/C8/C9).
      BEFUND: es gibt bereits `runtime.event_feedback[<eid>]` in
      `settings.json` (`telegram_bot/_inbound.py:328`) — speichert aber nur
      `{verdict, by, ts}`, ohne Kamera, Label oder Score, und lässt
      `settings.json` unbegrenzt wachsen. Der Ledger ersetzt das.
- [x] **C5 · Bestätigte Events vor `cleanup_old` geschützt** — `1e5ec8e`.
      Marker ist `confirmed`/`confirmed_at`, geschrieben ausschließlich vom
      Confirm-Endpunkt. Schutz greift über die Event-ID, nicht über die
      Datei — **wichtige Falle**: das Bestätigen schreibt das JSON neu, es
      bekam dadurch eine frische mtime und überlebte von selbst, während
      `.jpg`/`.mp4` mit alter mtime gelöscht wurden. Ein Schutz nur des JSON
      hätte Urteile ohne Bild hinterlassen. Abschaltbar über
      `storage.keep_judged_events`. Unlesbares JSON gilt als *nicht* beurteilt
      (sonst wären kaputte Dateien unsterblich). 10 Tests.
      OFFEN daraus: Telegram-Verdikte landen in `settings.json`, nicht im
      Event-JSON — solche Events sind noch NICHT geschützt. Schließt sich mit
      der C4-Verdrahtung.
- [x] **C6 · Telegram-Sendepfad härten** — `7a412aa`.
      429-Retry mit `retry_after` (gedeckelt auf 15 s) und je ein Retry bei
      Netzfehlern. `BadRequest` erbt in PTB 22 von `NetworkError` — wird gezielt
      NICHT wiederholt, sonst liefe „Chat nicht gefunden" endlos.
- [ ] **C7 · Conflict-Quarantäne mit Backoff statt Dauer-Aus**
      `_conflict_quarantine` (`telegram_bot/_lifecycle.py:406`) wird
      **nirgends** wieder auf `false` gesetzt. Kein Auto-Recovery, entgegen
      der eigenen Log-Meldung. Gedeckelter exponentieller Backoff + sichtbarer
      Zustand in `/api/telegram/status`.
      *Risiko: mittel — fasst die Lebenszyklus-Zustandsmaschine an. Erst mit
      einem Test, der drei schnelle Konflikte simuliert.*
- [x] **C8 · Send-Loop-Gesundheit sichtbar machen** — `4f847aa`.
      `send_loop_alive` in `get_polling_status()` und im HTTP-Status. Ein toter
      Sende-Thread meldete bisher weiter „active", während jede Meldung ins
      Leere lief.
- [x] **C9 · `routes/telegram.py:161`** — `b76eb8a`.
      `connected` matcht jetzt die real zurückgegebenen Zustände
      (`active`/`starting`/`conflict`); `polling`/`running` gab es nie.

## Verifikation

- [x] **V1 · Replay-Werkzeug** — `1a8976b`,
      `app/scripts/replay_tracking.py`. Spielt vorhandene Clips offline durch
      denselben `tracker_core`, rendert annotierte Standbilder und gibt
      Kennzahlen aus (Spuren, Frames mit Treffern, Spuren mit Label-Wechsel).
      Erzwingt `prefer_cpu`, nimmt der Live-Instanz also nie die TPU weg;
      schreibt ausschließlich nach `storage/_replay/`.
      → Aufruf siehe unten unter „Nächster Lauf".
- [ ] **V2 · Vorher/Nachher-Vergleich fahren** — Replay gegen dieselben
      Clips vor und nach `833cf74`/`21932c5`, Kennzahlen diffen. Belegt
      oder widerlegt die behaupteten Verbesserungen an echten Daten.

## Messbarkeit — Voraussetzung für alles Weitere

- [x] **M1 · Inferenz-Timing aufgesplittet** — `e2ca294`. pre / lock-wait /
      invoke / post getrennt, im Status und im Heartbeat sichtbar
      (`det[pre=8 wait=1 inv=21 post=2]ms`). Trennt jetzt "TPU langsam" von
      "Kamera-Threads streiten um den Lock" von "Letterboxing teuer" — drei
      Ursachen mit gegensätzlichen Gegenmaßnahmen. 6 Tests.
- [x] **M2 · Zähler für den D2-Rettungspfad** — `a8d8e83`. Versuche UND
      Treffer, im Status und als `roi_rescue=<hits>/<attempts>` im Heartbeat.
      Vorher wurde nur der Erfolg geloggt, womit "feuert nie" und "feuert und
      findet nichts" ununterscheidbar waren. 6 Tests, alle schlagen gegen den
      alten Stand fehl.
- [x] **M3 · Tests für `detection_tiling.py`** — `63c6630`. 20 Tests über
      Kachel-Geometrie, Koordinaten-Rücktransformation und Naht-Duplikate.
      Absicherungs-Tests, keine Regressionstests — sie machen C3 gefahrlos.
      Halten fest, warum `roi` dem Raster vorzuziehen ist: 2×2 bringt auf
      2560×1440 nur ~1,7× lineare Vergrößerung.

## Struktur — vor dem nächsten Feature in diesen Dateien

- [ ] **R1 · `_main_loop.py` zerlegen** — 885 Zeilen mit **einer Methode von
      ~826 Zeilen**; CLAUDE.md-Budget ist 500 pro Datei und 80 pro Funktion.
      Naht entlang: Grab/Validate · Motion+D1 · Detect+D2 · Tracker+Confirmer
      · Klassifikatoren · Recording/Alert. **Muss vor C1/C3 passieren**,
      sonst landet neuer Code in einer 826-Zeilen-Methode.
- [ ] **R2 · `tracker_core` (1114) und `tracking_worker` (1203)** — ebenfalls
      über Budget. Niedrigere Dringlichkeit als R1.

## Lernen — gestaffelt, nach Datenlage

- [ ] **A1 · Schwellen-Kalibrierung, beratend** — erst ein Skript, das sagt,
      ob überhaupt genug Urteile für Statistik existieren. Nicht bauen, bevor
      gemessen ist. Hängt an C4.
- [ ] **A2 · Gezielte Rückfragen (Active Learning)** — nur zu schweren
      Fällen fragen. Bestes Signal: **Uneinigkeit zwischen CPU- und
      TPU-Modell** (fällt bei C3 nebenbei ab), besser als Score-Nähe.
      Telegram-Buttons existieren bereits. Hängt an C3 + C4.
- [ ] **A3 · Label-Veto pro Kamera** — „Hund ist an der Werkstatt nie echt".
      Braucht kein Modell, wirkt sofort, ab wenigen Korrekturen.
- [ ] **A4 · Saubere Crops für die Wiedererkennung** — die Katzen-/
      Personen-Registry schneidet aus dem falschen Frame in falscher
      Skalierung (`routes/sichtungen.py:64`) und nutzt einen 64-Bit-Bildhash
      statt Embeddings. Voraussetzung für jede spätere Lernstufe.
- [ ] **A5 · Zweitklassifikator auf Merkmalsvektoren** — nächster Nachbar
      auf Embeddings, trainiert aus deinen Korrekturen. Ab ~10 Korrekturen je
      Klasse nützlich. Hängt an A4.

## Tracking

- [ ] **T1 · Bewegungsmodell** — die Zuordnung ist rein positional
      (IoU-Überlappung), ohne Geschwindigkeits-Vorhersage. Bei 350 ms Takt
      verliert ein schnelles Eichhörnchen die Überlappung mit sich selbst.
      Konstant-Geschwindigkeits-Prädiktor.
- [ ] **T2 · Wildlife-Treffer laufen am Tracker vorbei**
      (`_main_loop.py:344` vs `:461`) — sie bekommen nie eine Spur.

## Pflegelauf 31.12. — offene Punkte (PF-01 … PF-71)

Aus der Mappe vom 31.12.2026: Funde, die im Lauf bewusst nicht behoben
wurden — zu groß, ohne Messung am Live-System zu riskant, oder eine
Entscheidung. `[?]` wartet auf Roman, `[-]` ist bewusst geparkt. Geprüft
wird die Oberfläche auf **iPhone 15 Pro Max (430 px)** und **iPad mini 6
(744 px hochkant)**; kleinere iPhones werden nicht mehr optimiert
(Roman, 31.12.).

### Hoch

- [x] **PF-01 · Clip-Höchstlänge greift nicht, solange Bewegung anhält** [Datenfluss] — `app/app/camera_runtime/_recording_step.py:53-79` · `app/app/camera_runtime/_recording/_ffmpeg_clip.py:~180-195` · `app/app/detection_confirmer.py`
      → Ein Helfer `_close_clip` schließt den Clip auch bei laufender Bewegung, sobald `clip_max` erreicht ist; Absicherung `-t clip_max+15` im Recorder-ffmpeg; Stub-Test mit Dauerbewegung. **Roman 31.12.: „Folge-Clip sofort“** — erledigt: Schnitt bei `clip_max`, Folge-Clip im selben Takt ohne Cooldown, `continues_event_id` verweist auf den Vorgänger, Recorder endet spätestens `clip_max+15` s.

### Mittel

- [ ] **PF-02 · Bewegungs-Blur und -Differenz auf voller Auflösung** [Erfassung] — `app/app/camera_runtime/_motion.py`
      → Mit aufgezeichneten Clips die Trefferquote auf 1280×720 gegen volle Auflösung vergleichen; erst danach umstellen und die Flächen skalieren.
- [ ] **PF-03 · Glitch-Prüfung (MAD) läuft erst nach der Objekterkennung** [Erfassung] — `app/app/camera_runtime/_main_loop.py`
      → _loop zuerst in Stufen-Methoden zerlegen, dann die MAD-Prüfung vor die Inferenz ziehen.
- [ ] **PF-04 · Ringpuffer-ffmpeg wird bei Absturz oder Hänger nicht neu gestartet** [Aufnahme] — `app/app/camera_runtime/_recording/_ring_buffer.py`
      → Im Aufräum-Thread proc.poll() und das Alter des neuesten Segments prüfen. Bei Tod oder Stillstand (> ca. 10 s) einmal loggen und mit exponentiellem Backoff (10 s bis 300 s) neu starten, unter demselben Lock wie _stop_ring_buffer. Zusätzlich -rw_timeout bzw.
- [ ] **PF-05 · Vorlauf-Standbilder: JPEG-Encode in voller Auflösung bei jedem Takt** [Aufnahme] — `app/app/camera_runtime/_recording_step.py` · `_recording/_preroll.py`
      → Nur dann pushen, wenn der Ringpuffer ungesund ist (Prozess tot oder neuestes Segment älter als ca. 3 s). Alternativ während einer laufenden Aufnahme nicht pushen und den Snapshot zeitlich filtern. Den Ring-Gesundheitscheck aus dem Watchdog (nächster Punkt) wiederverwenden.
- [ ] **PF-06 · Zeitraffer-Fenster löscht die Einzelbilder auch nach fehlgeschlagenem Encode** [Aufnahme] — `app/app/camera_runtime/_timelapse_encode.py` · `app/app/timelapse.py`
      → Bei Encode-Fehlschlag die Frames behalten und einen Retry-Marker schreiben. Ein Retry beim nächsten Fenster-Abschluss (höchstens 1-2 Versuche) räumt danach auf jeden Fall auf. Den Timeout an die Frame-Anzahl koppeln.
- [ ] **PF-07 · Medien-API parst pro Anfrage alle Events einer Kamera** [Speicher] — `app/app/routes/media.py:59`
      → Begrenzte Abfragen über list_events mit start/end laufen lassen, das jetzt Tagesordner ausdünnt. Oder einen Cache pro Kamera nach Ordner-mtime einführen, der tiefe Kopien zurückgibt.
- [ ] **PF-08 · Ungefilterte Event-Liste liest weiterhin das ganze Archiv** [Speicher] — `app/app/storage.py`
      → Tagesordner absteigend durchgehen und nach offset+limit Treffern aufhören. Die Ordner-Reihenfolge entspricht der Zeit-Reihenfolge. Wurzel- und Nicht-Datums-Dateien kommen vorab dazu.
- [ ] **PF-09 · Kacheln fragen hinter Vollbild-Fenstern weiter Bilder ab** [Live-Ansicht] — `app/web/static/js/dashboard/preview-refresh.js` · `chrome/live-view.js`
      → Ein gemeinsames Flag, etwa body.classList 'overlay-open', das alle Overlays setzen; _previewTick überspringt dann alle Kacheln.
- [ ] **PF-10 · Neustart-Animation startet pro Kamera mehrere parallele Abfragen** [Live-Ansicht] — `app/web/static/js/dashboard.js`
      → Laufenden Poller je Kamera in einer Map merken und vor dem Start beenden oder wiederverwenden; Test mit zwei schnellen Aufrufen, die nur einen Poller ergeben dürfen.
- [ ] **PF-11 · Frisch aufgenommener Clip: 404 auf tracks.json bleibt für die ganze Sitzung gespeichert** [Mediathek] — `app/web/static/js/mediathek/bbox-overlay/fetcher.js`
      → Den 404 nur zeitlich begrenzt speichern (z. B. 60 s mit Zeitstempel in _tracksCache) oder bei Clips jünger als ein paar Minuten gar nicht. Ein weiterer 404 beim Öffnen kostet nur eine kleine Anfrage.
- [ ] **PF-12 · Rund 250 Hover-Regeln ohne (hover: hover)-Schutz** [Design] — app/web/static/css/ (quer durch fast alle Teil-Dateien)
      → Datei für Datei in eigenen Commits hinter @media (hover: hover) setzen, beginnend bei Dock, Kamerakacheln und Mediathek, jeweils mit Sichtprüfung.
- [x] **PF-13 · Statusleisten-Farbe ist cremefarben, die App ist dunkel** [Design] — `app/web/templates/index.html`
      → **Roman 31.12.:** auf dem iPhone ist die Leiste schon dunkel (Seite scheint durch, `black-translucent`). `theme-color` und Manifest-`theme_color` stehen jetzt passend auf #111111, das Startbild (`background_color`) bleibt creme.
- [ ] **PF-14 · Viele Tippflächen noch unter 44 px** [Design] — z. B. .small-btn (34 px), Einstellungszeilen (36-41 px hoch), diverse Symbolknöpfe
      → Tippflächen per unsichtbarer Vergrößerung (::after mit inset -Xpx) erweitern statt die Knöpfe sichtbar zu vergrößern; pro Bereich ein Commit.
- [ ] **PF-15 · Frame-Reader wandelt jedes empfangene Bild in BGR um, auch wenn es niemand abholt** [Datenfluss] — `app/app/camera_runtime/_frame_reader.py:~240-265`
      → In _frame_reader.py retrieve nach Bedarf: grab() läuft weiter in jedem Durchlauf (damit der Puffer leer bleibt), retrieve() nur, wenn seit der letzten Abholung ein Abnehmer wartet (Event-Flag, das read() setzt). So bleibt das gelieferte Bild immer das neueste gegrabbte.
- [ ] **PF-16 · Mit jedem Neustart der Hauptschleife kommt ein weiterer Watchdog-Thread dazu** [Datenfluss] — `app/app/camera_runtime/_main_loop.py:~93-111` · `app/app/camera_runtime/_lifecycle.py`
      → In _main_loop.py den Watchdog nur starten, wenn noch keiner lebt: self._watchdog_thread speichern und mit is_alive() prüfen. Oder den Start nach _lifecycle.py start() verlegen, wo er genau einmal pro Runtime läuft.
- [ ] **PF-17 · Ring-Vorlauf wird erst nach dem x264-Encode angefügt: Kopier-Concat mischt Codecs, und die Prüfung erkennt kaputte Ergebnisse nicht** [Datenfluss] — `app/app/camera_runtime/_recording/_finalize.py:169-200` · `app/app/camera_runtime/_recording/_ring_splice.py:~40-83` · `app/app/camera_runtime/_recording/_preroll.py:420-431`
      → In _finalize.py/_ring_splice.py die Ring-Segmente VOR dem einzigen Transcode mit raw.mp4 per Kopie zusammenfügen (beide im Kamera-Codec, Überlappung per Zeitstempel kürzen). Danach genau einmal _transcode_raw_to_mp4 auf die zusammengefügte Datei.
- [ ] **PF-18 · HD-Stream startet pro Betrachter ein eigenes ffmpeg mit Voll-Dekodierung und ohne Lese-Timeout (teilweise erledigt)** [Datenfluss] — `app/app/routes/streams.py:102-186` · `app/web/static/js/dashboard.js:334` · `live-view.js:271`
      → Neues Modul app/app/mjpeg_broadcaster.py nach dem Vorbild von hls_streamer.py: ein gemeinsamer ffmpeg pro Kamera mit Referenzzähler, das letzte JPEG plus threading.Condition, Abbau nach Leerlauf. streams.py liefert dann nur noch aus diesem Puffer.
- [ ] **PF-19 · stop() lässt den laufenden Clip-Recorder als Waise weiterlaufen (bei jedem Speichern der Einstellungen)** [Datenfluss] — `app/app/camera_runtime/_lifecycle.py:280-297` · `app/app/server.py:474` · `server.py:530`
      → In _lifecycle.py stop(): ist _ffmpeg_proc gesetzt, die vorhandene Methode _stop_ffmpeg_and_queue_reencode() aufrufen (Recorder sauber beenden und den Clip in die Encode-Warteschlange geben), bevor Capture und Ring freigegeben werden.

### Niedrig

- [ ] **PF-20 · Feste sleep(interval) in der Hauptschleife** [Erfassung] — `app/app/camera_runtime/_main_loop.py`
      → Auf eine Deadline schlafen: max(0, next_tick − now).
- [ ] **PF-21 · HD-Stream im OpenCV-Fallback kodiert pro Client in q90** [Erfassung] — `app/app/routes/streams.py`
      → snapshot_jpeg(90) des Runtimes verwenden; dann wird das Bild pro neuem Frame nur einmal kodiert.
- [ ] **PF-22 · Masken- und Zonenbild werden jedes Bild neu skaliert** [Erfassung] — `app/app/camera_runtime/_motion.py` · `_zones.py`
      → Ein Cache der skalierten Bilder, Schlüssel Signatur plus Zielgröße, in _zones.py (z. B. _mask_for_shape(h, w)), aufgerufen aus _motion_detect.
- [ ] **PF-23 · Rosa-Prüfung in _grab_frame und _store_preview_frame mit gestrideten numpy-Mittelwerten** [Erfassung] — `app/app/camera_runtime/_capture.py` · `_preview.py`
      → Auf cv2.mean umstellen, nachdem die Schwellen am vollen Bild gegen Fixtures geprüft sind.
- [ ] **PF-24 · Substream kommt erst beim nächsten Reconnect des Hauptstreams zurück** [Erfassung] — `app/app/camera_runtime/_preview.py` · `_capture.py`
      → Das Neuöffnen unter dem bestehenden Capture-Open-Lock mit langem Backoff (z. B. 60 s) versuchen.
- [ ] **PF-25 · contourArea mehrfach pro Kontur, Helligkeitsabgleich in float32** [Erfassung] — `app/app/camera_runtime/_motion.py`
      → Beim Aufteilen von _motion.py die Flächen einmal berechnen und für den Abgleich eine LUT pro Skalierung verwenden (cv2.LUT, bitgleich zum Abschneiden).
- [ ] **PF-26 · Dateien über dem 500-Zeilen-Budget** [Erkennung] — `app/app/detectors/wildlife.py` · `app/app/tracker_core/__init__.py`
      → LiveTracker und Track in eigene Module unter tracker_core/ auslagern, Re-Exporte in __init__.py beibehalten.
- [ ] **PF-27 · Debug-Anzeige zeigt bei Live-Spuren jetzt eine gekürzte Messpunktzahl** [Erkennung] — `app/app/routes/_debug_snapshot/_blocks.py:127` · `_machine.py:228` · `routes/_sim_debug.py:205`
      → `len(samples) + dropped_observed` anzeigen, damit die Zahl wieder die echte Messpunktzahl ist.
- [ ] **PF-28 · Tensor-Details werden bei jedem CPU-Aufruf neu abgefragt** [Erkennung] — `app/app/detectors/bird_species.py:272-273` · `app/app/detectors/coral_object.py`
      → Einmal nach dem Laden des Interpreters zwischenspeichern.
- [ ] **PF-29 · Vogel-Klassifizierer rechnet Farben vor dem Verkleinern um** [Erkennung] — `app/app/detectors/bird_species.py:242`
      → Erst cv2.resize auf die Modellgröße, dann cv2.cvtColor auf das kleine Bild; Bitgleichheits-Test wie in test_detector_preprocess.py.
- [ ] **PF-30 · Zusammenführen nach Kürzung zählt minimal ungenau** [Erkennung] — `app/app/tracker_core/_merge.py`
      → In `_absorb` die gekürzten Messpunkte mitzählen, damit `track_quality_score` nach dem Zusammenführen dieselbe Basis hat wie vorher.
- [ ] **PF-31 · Fertiger Clip wird beim Finalisieren zweimal per ffprobe geprüft** [Aufnahme] — `app/app/camera_runtime/_recording/_finalize.py`
      → Das Ergebnis des ersten Probes weiterreichen.
- [ ] **PF-32 · OpenCV-Ersatzweg hält bis zu 300 Rohbilder im Vorpuffer** [Aufnahme] — `app/app/camera_runtime/runtime.py`
      → maxlen aus Vorlaufdauer und fps ableiten (z. B. ceil(3 s × fps) + Reserve).
- [ ] **PF-33 · Re-Encodes laufen ohne nice und ohne -threads-Begrenzung** [Aufnahme] — `app/app/media_encode.py` · `_recording/_finalize.py`
      → Encodes mit os.nice(10) bzw. preexec_fn starten und -threads auf ca. die Hälfte der Kerne begrenzen. Vorher auf dem Server messen.
- [ ] **PF-34 · Zeitraffer Pass 1 dekodiert jedes Bild in voller Auflösung** [Aufnahme] — `app/app/timelapse.py`
      → Für die Gültigkeitsprüfung mit IMREAD_REDUCED_COLOR_4 dekodieren.
- [ ] **PF-35 · Fix-Thumbnails liest tracks.json mit und schreibt nicht atomar** [Speicher] — `app/app/routes/media.py:202`
      → `.tracks.json` überspringen und über store.update_event bzw. _atomic_write_text schreiben.
- [ ] **PF-36 · Kein immutable-Caching für /media** [Speicher] — `app/app/routes/bootstrap/_shell.py`
      → Erst Medien-URLs mit Versionsanteil (?v=mtime) bauen, dann eine lange max-age setzen.
- [ ] **PF-37 · delete_event sucht Sidecars mit drei Baumsuchen** [Speicher] — `app/app/storage.py`
      → Erst im Ordner des Videos bzw. im Tagesordner nachsehen und nur bei einem Fehlschlag den Baum durchsuchen, wie bei find_event_json.
- [ ] **PF-38 · gzip auch auf 206-Teilantworten** [Speicher] — `app/app/http_compression.py:110`
      → Status 206 und Antworten mit Content-Range-Header von der Kompression ausnehmen; dazu ein Test in test_http_compression.
- [ ] **PF-39 · Jede Laufzeit-Änderung schreibt die ganze settings.json mit Backup-Rotation** [Dienste] — `app/app/settings/store.py`
      → Laufzeitzustand in eine eigene runtime_state.json ohne Backup-Rotation auslagern, mit einer additiven Migration beim Boot.
- [-] **PF-40 · MQTTService.close kann einen Speichervorgang bis ~5 s aufhalten** [Dienste] — `app/app/mqtt_service.py`
      → Geparkt: `close` bei Bedarf in einen Daemon-Thread. Derzeit nicht nötig, kein Fall im Log.
- [ ] **PF-41 · Quest-Neuauswertung pro Bewegungsereignis wird nicht gebündelt** [Dienste] — `app/app/camera_runtime/_recording/_publish.py:193`
      → Dirty-Flag mit einem einzigen Worker: Läuft bereits eine Auswertung, nur das Flag setzen. Der Worker wiederholt danach genau einmal.
- [ ] **PF-42 · Wetterdienst speichert settings.json bei jedem Poll** [Dienste] — `app/app/weather_service/_lifecycle.py:455`
      → Zeitstempel nur im Speicher halten oder seltener persistieren, etwa nur bei Statuswechsel oder höchstens stündlich.
- [ ] **PF-43 · atexit-Abschlusslog erzeugt „Logging error“-Rauschen am Ende von pytest** [Dienste] — `app/app/lifecycle.py:547`
      → Den Hook nur aus install_shutdown_hooks (Server-Boot) registrieren statt beim Import, oder in Tests per Fixture atexit.unregister aufrufen.
- [ ] **PF-44 · ruff format --check app/ meldet 3 nicht formatierte Dateien** [Dienste] — `app/scripts/test_coral.py` · `app/web/static/icons/_build_icons.py`
      → `ruff format` auf `app/scripts/cleanup_invalid_timelapse_frames.py`, `app/scripts/test_coral.py`, `app/web/static/icons/_build_icons.py`, eigener Commit.
- [ ] **PF-45 · Dateien über der Grössengrenze** [Live-Ansicht] — `app/web/static/js/dashboard.js`
      → Weitere Teile (Kachel-Rendering, Neustart-Animation, HD-Umschaltung) in dashboard/ auslagern, jeweils mit Re-Export und Import-Probe.
- [ ] **PF-46 · HLS-Strom im Live-Fenster läuft im Hintergrund-Tab weiter** [Live-Ansicht] — `app/web/static/js/chrome/live-view.js`
      → Bei visibilitychange auf hidden hls.stopLoad() bzw. MJPEG-src leeren, bei visible hls.startLoad() bzw. src neu setzen; mit Playwright-Smoke prüfen.
- [ ] **PF-47 · Push-Abhängigkeiten werden auch im Hintergrund alle 30 s abgefragt** [Live-Ansicht] — `app/web/static/js/push.js:105`
      → Am Anfang von hydratePushDeps bei document.hidden zurückkehren, wie in live-update.js.
- [ ] **PF-48 · Timer in Wetter-Einstellungen und Sonnen-Zeitraffer-Test nicht geprüft** [Live-Ansicht] — `app/web/static/js/weather/settings.js`
      → Prüfen, ob die Timer beim Schliessen aufgeräumt werden; sonst eine document.hidden-Prüfung und clearInterval beim Verlassen ergänzen.
- [ ] **PF-49 · Alte Lightbox gibt das Video mit src='' bzw. ohne load() frei** [Mediathek] — `app/web/static/js/lightbox.js:152,343` · `mediaview/panels/lb-helpers.js:74` · `mediaview/weather-mode.js:89-97`
      → Einen gemeinsamen Helfer releaseVideo(el) bauen (pause, removeAttribute('src'), load) und an allen drei Stellen nutzen.
- [ ] **PF-50 · Debug-Snapshot-Vorabladen läuft auch im Hintergrund-Tab** [Mediathek] — `app/web/static/js/mediaview/live-detect-debug/_copy-bar.js`
      → Im Intervall-Callback `if (document.hidden) return;` einfügen.
- [ ] **PF-51 · Live-Bild wird pro Tick zweimal gezeichnet** [Mediathek] — `app/web/static/js/vplayer/index.js`
      → Bei unveränderter Bildgröße nur einen der beiden Wege zeichnen lassen, etwa den Refit-Listener nur bei einer Größenänderung neu zeichnen lassen.
- [ ] **PF-52 · Mediathek-Poll läuft weiter, wenn man in einen anderen Bereich wechselt** [Mediathek] — `app/web/static/js/mediathek/_paging.js` · `mediathek/_processing.js`
      → Wie im Log-Panel (chrome/logs.js) einen IntersectionObserver auf das Mediathek-Raster setzen und den Tick überspringen, solange es nicht sichtbar ist.
- [ ] **PF-53 · Spuren-Ebene wird bei ausgeschalteten Spuren in jedem Frame geleert** [Mediathek] — `app/web/static/js/vplayer/_overlay-paint.js`
      → Wie in paintZones nur leeren, wenn host.firstChild existiert.
- [ ] **PF-54 · Später Ladeabschluss malt in einen bereits geschlossenen Player** [Mediathek] — `app/web/static/js/vplayer/_wire-recorded.js`
      → In wireRecorded im .then prüfen, ob der Player noch lebt, zum Beispiel über stage.video.isConnected oder ein Flag, das stage.teardown setzt. Andernfalls nichts tun.
- [ ] **PF-55 · Vorschaubilder ohne decoding="async"** [Mediathek] — `mediathek/_cards.js` · `mediathek/_overview.js` · `mediathek/trash-modal.js`
      → `decoding="async"` nur für statische Listen (Übersicht, Papierkorb), danach Browser-Smoke bei 430 px und 744 px.
- [ ] **PF-56 · Alarm-Plaketten auf Kamerakacheln werden bei 375 px leicht überdeckt** [Design] — Dashboard, Kamerakachel (Live-Chrome), 05-*.css
      → Bei 430 px (iPhone 15 Pro Max) und 744 px (iPad mini 6) mit echten Daten prüfen; falls bestätigt, alle Live-Chrome-Regeln lesen und in einem Stück bereinigen.
- [ ] **PF-57 · Drehende Ladeanzeigen stehen bei 'Bewegung reduzieren' still** [Design] — `app/web/static/css/01-base.css`
      → Für Lade-Kreisel eine Ausnahme mit langsamer Deckkraft-Pulsanimation definieren.
- [-] **PF-58 · Kein vh-Rückfallwert vor dvh** [Design] — `30g-mediaview-shell.css` · `31-mediaview-telemetry.css`
      → So lassen: das iPhone 15 Pro Max kam mit iOS 17, das iPad mini 6 bekommt aktuelle iPadOS-Versionen, `dvh` gibt es seit 15.4. Ein `vh`-Rückfall wäre toter Code.
- [ ] **PF-59 · Keine color-scheme-Angabe** [Design] — `app/web/static/css/01-base.css` · `index.html`
      → :root { color-scheme: dark; } setzen und alle Formulare einmal durchsehen.
- [ ] **PF-60 · Mediathek-Kacheln wirken im Testaufbau gedrängt** [Design] — Mediathek, 19-/20-mediathek*.css
      → Mit echter Mediathek bei 430 px und 744 px gegenprüfen.
- [ ] **PF-61 · Toter CSS-Block .ws-lb*** [Design] — `app/web/static/css/20-mediathek-2.css`
      → In einem cleanup-Commit löschen, nachdem ein grep über js/ und templates/ es nochmals bestätigt.
- [ ] **PF-62 · Veraltetes Screenshot-Skript** [Design] — `scripts/uishot/render_shell.py`
      → shell_v im Render-Kontext ergänzen.
- [ ] **PF-63 · Wizard-Vorgabe mit privatem Netzbereich** [Design] — `app/web/templates/partials/wizard.html`
      → Den Netzbereich im Wizard als `placeholder` statt `value` setzen oder serverseitig aus dem erkannten Netz füllen; das Repo ist öffentlich.
- [ ] **PF-64 · Fertiger Clip wird danach noch mehrfach getrennt dekodiert** [Datenfluss] — `app/app/camera_runtime/_recording/_finalize.py:97-156` · `app/app/scrub_sprite.py:174` · `app/app/tracking_worker/__init__.py:91`
      → Vorschaubild und Sprite in einem einzigen sequenziellen cv2-Durchlauf erzeugen (gemeinsamer Helfer in scrub_sprite.py, aufgerufen von _finalize.py), oder direkt im ffmpeg-Encode-Lauf als zusätzliche Ausgabe (-vf fps,scale,tile).
- [ ] **PF-65 · Globale Umgebungsvariable für OpenCV-RTSP-Optionen wird ohne Lock gesetzt** [Datenfluss] — `app/app/camera_runtime/_capture.py:155` · `app/app/routes/bootstrap/_probes.py:126-157` · `app/app/rtsp_options.py`
      → In rtsp_options.py einen modulweiten threading.Lock und einen Kontextmanager open_capture_with_options(opts, url, backend) anlegen. Er setzt die Variable, baut cv2.VideoCapture, stellt den alten Wert wieder her und hält dabei den Lock.
- [ ] **PF-66 · Preview-Lock wird während des blockierenden Lesens gehalten** [Datenfluss] — `app/app/camera_runtime/_capture.py:238-250` · `_capture.py:185-214` · `app/app/camera_runtime/_lifecycle.py:280-297`
      → In _capture.py den Handle unter dem Lock nur kopieren (mit Generationszähler), dann außerhalb des Locks lesen. Danach unter dem Lock prüfen, ob die Generation noch stimmt.
- [ ] **PF-67 · Erzwungener Reconnect: Log zeigt immer stale_streak=0, Ringpuffer läuft bis zum Neuaufbau weiter (teilweise erledigt)** [Datenfluss] — `app/app/camera_runtime/_main_loop.py:117-128`
      → In _main_loop.py den Wert vor dem Zurücksetzen in eine lokale Variable sichern und diese loggen. Im selben Zweig _stop_ring_buffer() direkt neben capture.release() aufrufen, damit beide Verbindungen gemeinsam abgebaut werden.
- [ ] **PF-68 · Mehrfache Vollbild-Analysen pro Tick und Zeichnen ohne Betrachter (teilweise erledigt)** [Datenfluss] — `app/app/camera_runtime/_capture.py` · `app/app/detectors/draw.py`
      → Die Plausibilitätsprüfungen in camera_runtime gemeinsam auf einer einmal verkleinerten Kopie rechnen (z. B. 320 px breit, einmal pro Tick erzeugt und weitergereicht).
- [ ] **PF-69 · Tracking-Warteschlange ist unbegrenzt und ohne Duplikatprüfung** [Datenfluss] — `app/app/tracking_worker/__init__.py:91`
      → In tracking_worker/__init__.py eine Menge der wartenden event_ids führen (beim enqueue prüfen, beim Abarbeiten entfernen) und eine maxsize setzen. Bei voller Warteschlange ältere Archiv-Jobs verwerfen statt Live-Jobs blockieren, eventuell mit zwei Prioritäten.
- [ ] **PF-70 · Doku und Skripte nennen noch libedgetpu1-std** [Docker/Doku] — `app/docs/INSTALL_CORAL.md:27` · `app/scripts/test_coral.py:130` · `app/tests/test_py39_compat.py:6`
      → Auf den GitHub-Release edgetpu_runtime_20221024.zip verweisen, wie es docs/coral-tpu-image.md jetzt tut.
- [ ] **PF-71 · Standard-Image versucht weiter das tote apt-Repo** [Docker/Doku] — app/docker/Dockerfile, Zeilen 13–24
      → Den apt-Schritt entfernen oder auf denselben GitHub-Download wie im Coral-Image umstellen.
- [ ] **PF-72 · Beim Öffnen sind Live Feed und Mediathek sekundenlang leer** [Datenfluss/Design] — `app/web/templates/index.html` · `app/web/static/js/` (nachgetragen 31.12., Screenshot Roman 16:30)
      → Gemessen am Live-System (Chromium, 430 px): Kameras nach 3,0–4,3 s, mit Cache kaum schneller als ohne, weil 247 JS-Module einzeln nachgefragt werden. Optionen: Module beim Image-Bau bündeln, oder versionierte URLs mit langem Cache; dazu Platzhalter-Kacheln, solange geladen wird.
- [x] **PF-73 · Aufnahme-ffmpeg überlebt den Kamera-Neustart** [Aufnahme] — `app/app/camera_runtime/_main_loop.py` · `_recording_step.py` · `_recording/_ffmpeg_clip.py` (nachgetragen 31.12., Rohdateien bis 157 GB im Archiv vom 16.11.)
      → Beim Verlassen der Aufnahmeschleife wird der laufende Clip abgeschlossen; ein Wächter beendet jeden Recorder nach echter Uhrzeit (`clip_max` + 30 s), auch wenn die Kamera verstummt.
- [x] **PF-75 · Licht aus: der Clip bleibt offen, bis es wieder hell wird** [Aufnahme] — `app/app/camera_runtime/_main_loop.py` · `_recording_step.py` (nachgetragen 31.12., wahrscheinlichste Ursache der Rohdateien der Werkstatt)
      → Dunkle oder farblose Bilder werden vor dem Aufnahmeschritt verworfen, also schloss nichts den Clip. Die Schleife schließt ihn jetzt 10 s nach `clip_max` auch ohne verwertbares Bild.
- [x] **PF-76 · Aufräumen zerreißt Ereignisse: Video im Papierkorb, Art und Label weg** [Speicher] — `app/app/storage_retention.py` · `app/app/event_files.py` · `app/app/trash.py` (nachgetragen 31.12., 319 von 517 Clips im Archiv betroffen)
      → Jede Datei lief nach eigenem Änderungsdatum ab, ein später geschriebenes JSON blieb liegen und wurde beim nächsten Start gelöscht. Jetzt geht ein Ereignis ganz oder gar nicht, es zählt das Alter der Aufnahme. Der Kontaktbogen überschreibt im Papierkorb nicht mehr das Vorschaubild.
- [x] **PF-74 · App-Start löscht die Ereignisdaten, wenn das Video fehlt** [Speicher] — `app/app/orphan_purge.py` · `app/app/trash_restore.py`
      → Ein Ereignis verschwindet nur noch, wenn keine seiner Dateien mehr da ist. Fehlt das Vorschaubild, kommt es neu aus dem Video; fehlt das Video, bleibt das Ereignis mit Bild. Laufende Umwandlungen bleiben unberührt. Beim Wiederherstellen ersetzt ein Bild aus dem Video den Kontaktbogen (265 Einträge im Archiv).
- [ ] **PF-77 · Clips, von denen nur `<id>.raw.mp4` übrig ist, bleiben unsichtbar** [Speicher] — `app/app/storage_scan.py` `_candidates` (nachgetragen 31.12., 229 Einträge im geretteten Papierkorb)
      → Ohne JSON zeigt die App davon höchstens das Bild, der Scan überspringt Rohdateien. Vor einem Fix klären, ob diese Clips überhaupt zurück sollen (Art unbekannt, Rohdateien groß).
- [x] **PF-78 · Wetter-Bereinigung meldet jede Nacht gelöschte Sichtungen, die liegen bleiben** [Wetter] — `app/app/weather_service/_sighting_files.py` · `_manifests.py` · `_retention.py` (nachgetragen 31.12.)
      → Bei 12 Sonnenvideos vom 30.04. bis 12.05. nennt die ID im JSON einen anderen Namen als die Datei. Die Bereinigung suchte danach, fand nichts und zählte trotzdem „entfernt". Dazu kamen 122 Notizen über Läufe ohne Video. Jetzt zählt der Dateiname, die Notizen bleiben liegen.

### Dazu aus dem Restore (31.12. nachmittags)

- [x] **RT-1 · Vögel ohne erkannte Art** [Speicher] — Roman 31.12.: „die können
      früher weg! - sagen wir 60 tage - ich muss die halt davor einsortieren".
      → Eigene Frist `storage.retention_unnamed_bird_days` (60), Zeile „Vögel
      ohne Art" im Panel; greift wie jede Verkürzung erst nach dem Speichern.
      Probelauf: `GET /api/media/cleanup/preview?unnamed_bird_days=60`.

## Nächster Lauf — Startbefehle

Replay auf echten Clips (läuft im Container, nimmt der Live-Instanz nie
die TPU weg, schreibt nur nach `storage/_replay/`):

```bash
docker exec squirreling-sightings python3 /app/scripts/replay_tracking.py \
    --cam reolink_rlc811a_squirreltownnutbar_183 --latest 5 --stills 6
```

Die annotierten JPEGs liegen danach unter
`/mnt/cache-ssd/appdata/squirreling-sightings/storage/_replay/`.

## Blockiert / wartet

- [!] **B1 · Browser-Smoke MediaView** — 430 px und 744 px, Tab-Wechsel,
      Scroll-Memory, Vollbild, Mode-Chips, STREAM-Toggle. Nur am Gerät
      prüfbar, nicht headless.
- [!] **B2 · Container-Boot gegen die heutigen Commits** — noch nicht
      verifiziert. `docker compose pull && up -d`, dann Logs auf Traceback.

---

## Nicht möglich — mit dem, was stattdessen geht

- [-] **N1 · „Im Hintergrund nachtrainieren"** (neuronales Netz lernt aus
      Umklassifizierung). EdgeTPU-Modelle sind eingefroren und quantisiert;
      Corals On-Device-Lernen betrifft nur die letzte Schicht, gilt nur für
      Klassifikation und braucht `pycoral` — für Python 3.11 gibt es kein
      Wheel. → **Stattdessen A3 + A5.**
- [-] **N2 · Schwellen sofort automatisch nachziehen.** Technisch möglich,
      aber die Datengrundlage fehlt (siehe C4), und Statistik auf drei
      Beispielen schwingt nur. → **Erst C4, dann A1.**
      Für die Sicherheitskameras zusätzlich: Schwellen dürfen **sinken,
      nicht steigen** — ein verpasster Einbrecher wiegt schwerer als ein
      Fehlalarm.
- [-] **N3 · 2×2/3×3-Kachelung als Lösung für kleine Objekte.** Auf
      2560×1440 vergrößert 2×2 nur um **1,74×**, 3×3 um **2,61×** —
      dimensional zu wenig. → **Stattdessen `roi` (S3), Motion-Crop.**

---

## Erledigt

- [x] **D1 · Tracker gab die falschen Detections zurück** — `833cf74`.
      Nach der NMS-Entduplizierung indizierten die Aufrufer die alte,
      nach Label umsortierte Liste. Bei zwei Labels im Bild reicht das
      schon, ganz ohne unterdrückte Box. Folge: falsche Crops für die
      Klassifikatoren, falsche Labels, falsche Track-Nummern, und
      unterdrückte Boxen kamen zurück. 5 neue Tests.
- [x] **D2 · Boot meldete `coral tpu: not found` am laufenden Stick** —
      `e0b9f6b`. Die Prüfung verlangte „Google" **und** die Unichip-USB-ID
      gleichzeitig; der Stick wechselt die ID nach der Initialisierung.
- [x] **D3 · `prefer_cpu`, Tracking-Worker zurück auf CPU** — `cbfb174`.
      Eigene Regression aus `ad7a601`: der Delegate nimmt ohne Device-Option
      das Standardgerät, `device=None` genügte nicht mehr.
- [x] **D4 · `.trash` wird wieder geleert** — `8aa9f43`. Die Funktion war
      fertig, nur der im Docstring versprochene Aufrufer kam nie.
- [x] **D5 · `settings.json` konnte sich selbst zerstören** — `95c990d`.
      Speichern ohne Lock über gemeinsamen Temp-Pfad; bei kaputtem JSON
      überschrieb der Boot mit Defaults und verbrauchte beide Backups.
- [x] **D6 · Telegram-Doppelinstanz (T61)** — `ac9dc7e`. Zwölf Stellen
      importierten `server.py` namentlich; unter `python -m app.server`
      führt das die Boot-Datei ein zweites Mal aus. Vier davon in den
      Bot-Modulen — der Bot brachte sich beim Öffnen seines Menüs um.
- [x] **D7 · Pfad-Traversal über `cam_id`** — `e90cc9e`. Zentral als
      `before_request`.
- [x] **D8 · Coral-TPU ohne pycoral** — `ad7a601`. Über den
      tflite-EdgeTPU-Delegate; kein Python-3.9-Image nötig.
- [x] **D9 · T61-Diagnose entfristet** — `876efc8`. Das 120-s-Fenster
      verfehlte den Vorfall, der ~4 min nach Boot feuerte.
