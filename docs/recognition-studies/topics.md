# Erkennungsstudien: Themen und Protokoll

Auftrag: `brief.md`. Vorlage für den Bericht: `template.html`.

## Protokoll

| Datum      | Thema                                         | Ergebnis                                                           | Stand                 |
| ---------- | --------------------------------------------- | ------------------------------------------------------------------ | --------------------- |
| 01.01.2027 | Gute Zeitraffer-Bilder als kaputt aussortiert | Fehlalarme 46 → 2 von 138, kaputte Bilder weiter 10 von 10 erkannt | auf `main` (03cac611) |

## Vorrat

Reihenfolge ist ein Vorschlag. Fällt in den Daten der Woche etwas auf, geht
das vor.

1. **Kein Ereignis seit dem Neustart am 31.12.2026.** Alle drei Kameras
   laufen, aber keine hat seitdem eine Bewegung, einen Vogel oder eine
   Person aufgezeichnet (Stand 01.01.2027, 18 Uhr). Liegt es am Winter oder
   an der Bewegungserkennung?
2. **Vögel ohne Art.** An der Nut Bar haben 6 von 69 Vogel-Clips keine Art.
   Was fehlt dort: Größe, Schärfe, Blickwinkel, Schwelle?
3. **Verwechslungen zwischen Arten.** Stimmen die Arten in den bestätigten
   Clips, Bild für Bild nachgesehen?
4. **Bewegung ohne Ergebnis.** Was steckt in den Clips, die nur „Bewegung"
   heißen: Wind, Schatten oder ein übersehenes Tier?
5. **Kleine und ferne Tiere.** Ab welcher Größe im Bild findet die Erkennung
   sie nicht mehr, und hilft der Bildausschnitt um die Bewegung?
6. **Fuchs und Igel melden nie** (F-5 in `docs/CONTROL_FLOW.md`): Es fehlen
   ihre Schwellen.
7. **Nacht und Dämmerung.** Wie viel schlechter ist die Erkennung im
   Infrarotbild?
8. **Ein Tier, mehrere Spuren.** Wie oft zerfällt ein Besuch in mehrere
   Spuren oder Clips?
9. **Zeitraffer nach der Korrektur.** Wie viele Bilder werden über eine
   ganze Woche noch verworfen, und zu Recht?
