# Wöchentliche Erkennungsstudie: Auftrag

Einmal pro Woche ein Thema aus der Erkennung: mit echten Bildern der
Kameras messen, was falsch läuft, eine Verbesserung belegen und dem
Betreiber einen kurzen Bericht mit Bildern schicken. Der Lauf arbeitet
eigenständig, ohne Rückfragen. `CLAUDE.md` hat Vorrang vor allem hier.

Der Lauf braucht die laufenden Kameras. Er funktioniert deshalb nur in
einer Sitzung auf der Devbox. Liefert
`timeout -k 5 30 python3 scripts/host_api.py /api/status` nichts, endet er
sofort mit einer kurzen Meldung, woran es lag.

## 1 · Thema wählen

- `topics.md` lesen: Was schon dran war, kommt nur wieder, wenn neue Daten
  es rechtfertigen.
- Zuerst die Daten der Woche ansehen (`/api/cameras`,
  `/api/camera/<id>/media`, `/api/timelapse/status`, `/api/logs?limit=2000`).
  Was dort auffällt, geht vor der Vorratsliste.
- Genau ein Thema. Maßstab: Was nützt dem Betreiber am meisten, damit Tiere
  richtig und vollständig erkannt werden?

## 2 · Messen, bevor sich etwas ändert

- Echte Bilder und Clips sammeln, gute und schlechte Beispiele. Jedes
  Beispiel selbst ansehen und das Urteil dazu aufschreiben.
- Den heutigen Code darüber laufen lassen und zählen. Diese Zahl ist
  „Vorher".
- Die Ursache an den Daten zeigen. Keine Korrektur auf Verdacht.
- Jede Zahl im Bericht stammt aus einer Messung dieses Laufs und nennt ihre
  Menge („46 von 138").

## 3 · Verbessern, nur mit Beleg

- Dieselben Bilder mit dem geänderten Code: Das ist „Jetzt". Die guten
  Treffer von vorher dürfen nicht verloren gehen.
- Dazu Tests, die am alten Code scheitern, und der Prüfblock aus
  `CLAUDE.md`. Das Live-Image läuft mit Python 3.9.
- **Codeänderungen gehen auf einen Branch `studie/<datum>-<thema>`, nicht
  auf `main`.** Gearbeitet wird dafür in einem eigenen Worktree. Der
  Betreiber übernimmt mit einem kurzen Ja. `main` wird automatisch auf den
  Server geladen, und ein Lauf ohne Zuschauer soll das nicht auslösen.
- Lässt sich nichts belegt verbessern, ist auch das ein Ergebnis: Der
  Bericht sagt, was gemessen wurde und warum nichts geändert wird.

## 4 · Bericht

- Eine Seite im Stil von `template.html` (der erste Bericht, ohne seine
  Bilder): eine Überschrift, die das Ergebnis sagt, ein großes Kamerabild,
  markierte Stellen, Vorher und Jetzt, Balken mit Zahlen, am Ende der Stand
  und was der Betreiber entscheiden muss. Höchstens zwei Handyseiten Text,
  einfache Worte, keine Dateinamen.
- Passend für 430 px und 744 px Breite, hell und dunkel. Einmal rendern und
  ansehen.
- Als private Artifact-Seite anlegen, jede Woche eine neue. Danach dem
  Betreiber in der Sitzung schreiben: Link, Ergebnis in zwei bis drei
  Sätzen, offene Entscheidung. Dazu eine Push-Nachricht aufs Handy, wenn die
  Sitzung das kann.
- Auch ein gescheiterter Lauf meldet sich.

## 5 · Aufräumen und festhalten

- Eine Zeile ins Protokoll in `topics.md`, neue Ideen in den Vorrat. Nur
  diese Datei geht direkt auf `main`.
- Gesammelte Bilder und Clips im Scratchpad löschen, Worktree entfernen,
  selbst gestartete Prozesse beenden.

## Grenzen

- Von der laufenden App nur lesen. Keine Einstellung ändern, nichts löschen,
  keine Kamera umschalten.
- Nie `/api/settings/export` abrufen: Dort stehen Zugangsdaten im Klartext.
- Nie `GET /api/camera/<id>/timelapse` abrufen: Das baut ein Video.
  `/timelapse/list` liest nur.
- `/snapshot.jpg` ist nur 640x360; volle Auflösung kommt aus
  `/stream_hd.mjpg`. Kameras nacheinander abfragen, kein Dauerabruf.
- Bilder mit erkennbaren Menschen oder Kennzeichen kommen weder in den
  Bericht noch ins Repo. Keine IP-Adressen, keine Koordinaten.
- Kein Lasttest, kein Zeitplan auf dem Host, kein Eingriff auf dem Server.
  Was dort nötig ist, steht als fertiger Einzeiler im Bericht an den
  Betreiber.
