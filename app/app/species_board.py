"""Das Sichtungs-Raster aus Archiv und Sichtungsbuch ableiten statt es zu merken.

WARUM. Die Kacheln im Sichtungs-Tab waren eine Sperrklinke: `species_
unlock.unlock_species` trug eine Art ein und NICHTS nahm je etwas zurück.
Kein einziger Weg, auf dem eine Art nachträglich ihren Namen ändert, hat
die Datei je angefasst — nicht die Korrektur von Hand
(`routes/events.py`), nicht die Neuentscheidung nach der Feinanalyse
(`bird_species_backfill.resettle_headline_species`), nicht das Löschen
eines Clips. Einmal freigeschaltet hieß freigeschaltet, auch wenn der
Clip, der es ausgelöst hat, längst als etwas anderes im Archiv steht:
„Aktuell sind jetzt dann durch die Fehlerkennungen von Videos eben Dinge
freigeschalten, die faktisch nicht freigeschalten sind."

Deshalb ist die Zahl auf der Kachel ab hier keine gespeicherte Zahl mehr,
sondern eine Frage ans Archiv — dieselbe Kehrtwende, die die Artfilter in
der Mediathek schon hinter sich haben (`media_index/_visible.py::
camera_stats` zählt `species_counts` aus genau den Ereignissen, die das
Raster auch anzeigt; siehe den Kopf von `mediathek/_species-filter.js`
für den Fehler, den das dort behoben hat). Wer zählt, was er anzeigt,
kann nicht auseinanderlaufen.

SEIT DEM 31.12.2026 zählt das Sichtungsbuch (`sightings_ledger.py`) mit:
ein Clip, der fehlt, nimmt seiner Art das Abzeichen nicht mehr — die
Sichtung steht im Buch, auch wenn das Video weg ist. Siehe
:func:`board_rows`.

WAS DIESES MODUL IST UND WAS NICHT. Hier steht der Lauf über das Archiv.
Das Schreiben gehört `species_unlock.py`, das die Datei und ihr Schloss
besitzt — dieses Modul stellt die Frage, jenes gibt die Antwort zu
Protokoll.

WANN ES LÄUFT. Beim Start, jede Nacht, und nach jeder Änderung am Archiv,
die eine Art betreffen kann (Umbenennung, Artkorrektur, Löschung). Ein
Lauf ist ein Dateidurchlauf ohne Video-Dekodierung, dieselbe
Größenordnung wie der Steckbrief-Abgleich daneben.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from .settings._consts import BIRD_SPECIES_KEEP_CLIPS_DEFAULT
from .species_unlock import _day, apply_species_tally, sightings_per_day
from .species_video_count import period_index

log = logging.getLogger("app.sichtungen")


def species_rows(events_dir) -> dict[str, list[dict]]:
    """Jede Art im Archiv mit ALLEN ihren Clips.

    ``{Artname: [{"event_id": …, "camera_id": …, "time": iso}, …]}``,
    je Art nach Zeit sortiert, neueste zuerst.

    EIN Durchlauf, zwei Fragen. Das Sichtungs-Raster will wissen, WIE
    OFT und SEIT WANN (`tally_species`); die Aufbewahrung will wissen,
    WELCHE Aufnahmen die letzten Belege einer Art sind
    (`proof_event_ids`). Beide aus derselben Liste zu beantworten ist
    nicht nur billiger, es ist die Bedingung dafür, dass sie sich nicht
    widersprechen können: eine Art, deren Abzeichen das Raster vergibt,
    hat dann garantiert auch die Clips, die es begründen.

    Gelesen wird `bird_species` — dasselbe Feld, aus dem JEDER Weg zur
    Freischaltung liest (der Live-Weg über `_publish_achievement`, der
    Nachlauf über `bird_species_backfill`), und das trotz seines Namens
    auch die Säugetiere trägt. Das ist die Bedingung dafür, dass ein
    Abzeichen hier auch wieder ENTZOGEN werden darf: der Lauf sieht
    genau die Menge, aus der die Abzeichen entstanden sind, also ist
    „steht nicht mehr drin" hier eine belastbare Aussage und kein
    blinder Fleck.

    Der Papierkorb liegt unter ``storage/.trash/`` und damit außerhalb
    dieses Verzeichnisses — ein weggeworfener Clip zählt also nicht mehr
    mit, was genau richtig ist.
    """
    rows: dict[str, list[dict]] = {}
    if events_dir is None or not Path(events_dir).exists():
        return rows
    for cam_dir in (d for d in Path(events_dir).iterdir() if d.is_dir()):
        for jf in cam_dir.rglob("*.json"):
            if jf.name.endswith(".tracks.json"):
                continue
            try:
                event = json.loads(jf.read_text(encoding="utf-8")) or {}
            except Exception:
                continue
            species = (event.get("bird_species") or "").strip()
            if not species:
                continue
            rows.setdefault(species, []).append(
                {
                    "event_id": str(event.get("event_id") or jf.stem),
                    "camera_id": str(event.get("camera_id") or cam_dir.name),
                    "time": str(event.get("time") or ""),
                    # Ein echter Clip, kein Standbild: eine Sichtung über
                    # der Video-Obergrenze trägt nur ein Foto.
                    "video": bool(event.get("video_relpath") or event.get("video_url")),
                }
            )
    # ISO-Zeitstempel sind als Zeichenketten in derselben Reihenfolge wie
    # als Zeitpunkte. Ein Ereignis ohne Zeit sortiert nach hinten — es ist
    # der schlechtere Beleg, nicht der neuere.
    for lst in rows.values():
        lst.sort(key=lambda r: r["time"] or "", reverse=True)
    return rows


def _tally(rows: dict[str, list[dict]]) -> dict[str, dict]:
    """PUR: Kennzahlen je Art aus absteigend sortierten Belegzeilen.

    ``{Artname: {"count", "date", "camera_id", "last", "days", "per_day"}}``.

    `count` / `date` sind, was das Abzeichen selbst braucht. Die drei
    daneben sind, was der Steckbrief beantworten soll: „wie oft gesehen,
    wann das erste Mal und wie oft je Tag ca?!" Sie werden hier
    berechnet, weil der Lauf ohnehin stattfindet und die Alternative —
    sie beim Anzeigen auszurechnen — hieße, dieselbe Frage zweimal zu
    beantworten und ab dem ersten Rundungsfehler verschieden.
    """
    tally: dict[str, dict] = {}
    for species, lst in rows.items():
        if not lst:
            continue
        # Das Abzeichen sagt „seit wann" — also zählt der ÄLTESTE Beleg,
        # und der steht bei absteigender Sortierung am Ende.
        first, last = lst[-1], lst[0]
        days = {_day(r["time"]) for r in lst}
        days.discard("")
        tally[species] = {
            "count": len(lst),
            "date": first["time"],
            "camera_id": first["camera_id"],
            "last": last["time"],
            # An wie vielen VERSCHIEDENEN Tagen sie da war — die ehrlichere
            # Antwort auf „wie oft", wenn zwölf Aufnahmen aus einem einzigen
            # Vormittag stammen.
            "days": len(days),
            "per_day": sightings_per_day(len(lst), first["time"], last["time"]),
        }
    return tally


def tally_species(events_dir) -> dict[str, dict]:
    """Jede Art im Archiv mit ihren Kennzahlen — siehe :func:`_tally`."""
    return _tally(species_rows(events_dir))


def board_rows(events_dir, storage_root) -> dict[str, list[dict]]:
    """Die Belege des Rasters: Archiv UND Sichtungsbuch, je Ereignis einmal.

    Gleiche Form wie :func:`species_rows`. Für jede Ereignis-ID, die im
    Archiv noch liegt, gilt das Archiv — dort landet jede Korrektur
    zuerst, auch die Neuentscheidung der Feinanalyse, die das Buch erst
    beim nächtlichen Nachtrag erreicht. Für jede, die NICHT mehr dort
    liegt, gilt das Buch: der Clip ist weg, die Sichtung bleibt.

    Das ist die Antwort auf den 31.12.2026. Die Clips von vier Monaten
    verschwanden außerhalb der App, das Raster zählte nur noch, was auf
    der Platte lag, und stand auf „0 von 27" — obwohl im Buch 285
    Sichtungen von fünf Arten standen. „Beim löschen der elemente bitte
    nicht die statistik leeren": eine Löschung nimmt kein Abzeichen
    mehr, nur eine Artkorrektur tut es noch (sie schreibt die Rücknahme
    ins Buch, `routes/events.py::_ledger_sighting`).
    """
    from .sightings_ledger import sightings

    rows = species_rows(events_dir)
    seen = {r["event_id"] for lst in rows.values() for r in lst}
    for row in sightings(storage_root) if storage_root is not None else ():
        event_id = str(row.get("event_id") or "")
        if not event_id or event_id in seen:
            continue
        seen.add(event_id)
        rows.setdefault(str(row["species"]).strip(), []).append(
            {
                "event_id": event_id,
                "camera_id": str(row.get("cam_id") or ""),
                "time": str(row.get("time") or ""),
                "video": False,
            }
        )
    for lst in rows.values():
        lst.sort(key=lambda r: r["time"] or "", reverse=True)
    return rows


def resync_species_board(store, storage_root) -> dict:
    """Das Raster auf Archiv und Sichtungsbuch einnorden (:func:`board_rows`).

    Gibt `{"unlocked": n, "revoked": n, "species": n}` zurück. Idempotent
    — ein zweiter Lauf über unverändertes Archiv schreibt dieselbe Datei
    noch einmal und ändert nichts.

    KEIN ARCHIV IST NICHT DASSELBE WIE EIN LEERES ARCHIV. Ein Lauf, der
    das Verzeichnis nicht findet, weiß nichts und darf deshalb auch nichts
    zurücknehmen — sonst räumt ein noch nicht eingehängter Datenträger
    beim Start das ganze Raster ab, und der Betreiber verliert jedes
    Abzeichen an einen Fehler, der mit Arten nichts zu tun hat. Ein
    Verzeichnis, das da ist, zählt zusammen mit dem Buch: eine Art, die
    in BEIDEN nicht mehr steht, verliert ihr Abzeichen.
    """
    events_dir = getattr(store, "events_dir", None)
    if events_dir is None or not Path(events_dir).exists():
        log.debug("[sichtungen] Kein Archivverzeichnis — Raster unverändert")
        return {"unlocked": 0, "revoked": 0, "species": 0}
    return apply_species_tally(storage_root, _tally(board_rows(events_dir, storage_root)))


#: Die Untergrenze, die die Aufbewahrung je Art nie unterschreitet,
#: steht in `settings/_consts.py` (`bird_species_keep_clips`,
#: `bird_species_keep_every_days`) und ist im Wartungspanel einstellbar.
#:
#: „Sorge dafür auch in den lösch timern dass mindestens die letzten 10
#: erkennungen der spezies als video erhalten bleiben […] kein spezies
#: unlock ohne beweisvideo!" — und später: „wenn eine amsel 100 mal
#: kommt dann will ich keine videos mehr nur noch einfach die infos …
#: eins pro woche bleibt … vögel aus allen jahreszeiten".
#:
#: Das Abzeichen hängt nicht mehr an diesen Clips (das Sichtungsbuch
#: trägt es, siehe :func:`board_rows`, und zählt auch, was gelöscht ist)
#: — aber der Steckbrief zeigt sie.


def _one_per_period(ranked: list[dict], every_days: int) -> set[str]:
    """Je Zeitraum von `every_days` Tagen die erste Aufnahme aus `ranked`.

    `ranked` steht schon in der Wunschreihenfolge (Video vor Standbild,
    dann neueste zuerst), also ist die erste je Zeitraum die beste.
    """
    picked: dict[int, str] = {}
    for row in ranked:
        period = period_index(row["time"], every_days)
        if period is not None and row["event_id"] and period not in picked:
            picked[period] = row["event_id"]
    return set(picked.values())


def proof_event_ids(
    events_dir,
    keep: int = BIRD_SPECIES_KEEP_CLIPS_DEFAULT,
    every_days: int = 0,
) -> set[str]:
    """Die Ereignis-IDs, die als Beleg ihrer Art nicht wegdürfen.

    Je Art die `keep` neuesten Aufnahmen MIT Video — erst wenn es davon
    zu wenige gibt, füllen die neuesten Standbilder auf. Neueste, nicht
    älteste: der Steckbrief soll zeigen, wie das Tier HEUTE aussieht.
    Ist `every_days` > 0, bleibt dazu je Zeitraum von `every_days` Tagen
    eine Aufnahme — so liegen nach einem Jahr Vögel aus allen
    Jahreszeiten im Archiv, statt nur der letzten zehn Wochen.
    """
    n = max(1, int(keep or 1))
    span = max(0, int(every_days or 0))
    out: set[str] = set()
    for lst in species_rows(events_dir).values():
        # Stabil sortiert: innerhalb „Video" und „kein Video" bleibt
        # die Reihenfolge neueste-zuerst aus species_rows erhalten.
        ranked = sorted(lst, key=lambda r: not r["video"])
        out.update(r["event_id"] for r in ranked[:n] if r["event_id"])
        if span:
            out |= _one_per_period(ranked, span)
    return out


def species_losing_last_proof(events_dir, doomed_ids) -> dict[str, int]:
    """Arten, die durch das Löschen von `doomed_ids` JEDEN Beleg verlören.

    ``{Artname: Anzahl betroffener Aufnahmen}`` — leer, wenn keine Art
    dabei komplett verschwindet.

    Das ist die Frage vor einer Sammellöschung: „lasse es nicht zu bzw
    frage nach wenn alle videos einer spezies gelöscht werden sollen".
    Das Abzeichen bleibt seit dem Sichtungsbuch stehen, die Videos der
    Art sind danach aber alle weg. Nicht verbieten — aber der Betreiber
    muss wissen, dass er es gerade tut.
    """
    doomed = {str(i) for i in (doomed_ids or []) if i}
    if not doomed:
        return {}
    out: dict[str, int] = {}
    for species, lst in species_rows(events_dir).items():
        ids = {r["event_id"] for r in lst if r["event_id"]}
        if ids and ids <= doomed:
            out[species] = len(ids)
    return out
