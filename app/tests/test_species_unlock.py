"""Das Sichtungs-Raster ist eine Frage ans Archiv, keine Sperrklinke.

Zwei Fehler, ein Modul. Der erste: „Wieso werden erkannte Vogelarten
trotz viel Media dazu nicht eingetragen???" — es gab die Art auf zwei
Wegen und nur einer trug ein. Der zweite, und der teurere: eingetragen
wurde für immer. Keine der Stellen, die eine Art nachträglich ÄNDERN —
die Korrektur von Hand, die Neuentscheidung nach der Feinanalyse, das
Löschen eines Clips — hat die Datei je angefasst, also blieb jede
Fehlerkennung freigeschaltet, nachdem der Clip längst etwas anderes
hieß: „Aktuell sind jetzt dann durch die Fehlerkennungen von Videos eben
Dinge freigeschalten, die faktisch nicht freigeschalten sind."

Die Antwort auf beides ist dieselbe: die Kachel zählt, was im Archiv
steht — nicht, was einmal darin stand.

Mit einer Ausnahme seit dem 31.12.2026: ein Clip, der FEHLT, nimmt kein
Abzeichen mehr. Für ihn zählt das Sichtungsbuch — nach dem Medienverlust
stand das Raster auf „0 von 27", obwohl 285 Sichtungen im Buch standen.
"""

from __future__ import annotations

import json

from app.sightings_ledger import record_sighting
from app.species_board import (
    proof_event_ids,
    resync_species_board,
    species_losing_last_proof,
    tally_species,
)
from app.species_unlock import (
    achievement_id_for,
    apply_species_tally,
    sightings_per_day,
    unlock_species,
)


class _Store:
    def __init__(self, events_dir):
        self.events_dir = events_dir


def _event(root, cam, name, **fields):
    d = root / "motion_detection" / cam / "2026-09-06"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps({"event_id": name, **fields}), encoding="utf-8")


def _unlocked(root) -> dict:
    p = root / "achievements.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _store(root) -> _Store:
    return _Store(root / "motion_detection")


# ── Der Live-Weg: eine Art im Moment ihrer Erkennung ────────────────────


def test_eine_neue_art_wird_eingetragen(tmp_path):
    assert unlock_species(tmp_path, "Kohlmeise", camera_id="cam_a") is True
    entry = _unlocked(tmp_path)["kohlmeise"]
    assert entry["species"] == "Kohlmeise"
    assert entry["camera_id"] == "cam_a"
    assert entry["date"]
    # Die untere Schranke, bis der Abgleich die echte Zahl kennt — die
    # Kachel soll nicht „1×" raten müssen.
    assert entry["count"] == 1


def test_die_zweite_sichtung_ueberschreibt_die_erste_nicht(tmp_path):
    unlock_species(tmp_path, "Elster", camera_id="cam_a")
    first = _unlocked(tmp_path)["elster"]
    # Das Abzeichen sagt „seit wann". Dieselbe Art am Dienstag darf den
    # Sonntag nicht überschreiben, an dem sie zuerst da war.
    assert unlock_species(tmp_path, "Elster", camera_id="cam_b") is False
    assert _unlocked(tmp_path)["elster"] == first


def test_eine_unbekannte_art_traegt_nichts_ein(tmp_path):
    assert unlock_species(tmp_path, "Wellensittich") is False
    assert unlock_species(tmp_path, "") is False
    assert _unlocked(tmp_path) == {}


def test_umlaut_und_umschrift_zeigen_auf_dieselbe_id():
    assert achievement_id_for("Grünfink") == achievement_id_for("gruenfink") == "gruenfink"
    assert achievement_id_for("  ELSTER ") == "elster"


def test_eine_kaputte_datei_kostet_die_quests_nicht(tmp_path):
    (tmp_path / "achievements.json").write_text("{kaputt", encoding="utf-8")
    # Bei leer anzufangen wäre der teurere Fehler: das schriebe die
    # Quest-Blöcke weg. Lieber gar nichts eintragen.
    assert unlock_species(tmp_path, "Amsel") is False
    assert (tmp_path / "achievements.json").read_text(encoding="utf-8") == "{kaputt"


# ── Der Lauf über das Archiv: was steht dort JETZT ──────────────────────


def test_der_abgleich_holt_benannte_arten_aus_dem_archiv(tmp_path):
    # DER GEMESSENE ZUSTAND: benannt im Ereignis, gesperrt im Raster.
    for i in range(6):
        _event(tmp_path, "cam_a", f"evt_{i}", bird_species="Kohlmeise")
    _event(tmp_path, "cam_a", "evt_x", bird_species=None)
    _event(tmp_path, "cam_b", "evt_y", bird_species="Blaumeise")

    out = resync_species_board(_store(tmp_path), tmp_path)

    assert out == {"unlocked": 2, "revoked": 0, "species": 2}
    assert sorted(_unlocked(tmp_path)) == ["blaumeise", "kohlmeise"]


def test_die_kachel_zaehlt_die_clips_und_nicht_bis_eins(tmp_path):
    # Der Zähler stand nie auf der Platte — jede freigeschaltete Kachel
    # zeigte den Notnagel „1× gesehen" der Oberfläche, egal wie viele
    # Aufnahmen es gab.
    for i in range(6):
        _event(tmp_path, "cam_a", f"evt_{i}", bird_species="Kohlmeise")

    resync_species_board(_store(tmp_path), tmp_path)

    assert _unlocked(tmp_path)["kohlmeise"]["count"] == 6


def test_eine_art_die_aus_dem_archiv_verschwindet_verliert_ihr_abzeichen(tmp_path):
    # GENAU DER FEHLER: der Clip trug „Amsel", die Kachel ging auf.
    _event(tmp_path, "cam_a", "evt_0", bird_species="Graureiher")
    _event(tmp_path, "cam_a", "evt_1", bird_species="Amsel")
    resync_species_board(_store(tmp_path), tmp_path)
    assert "amsel" in _unlocked(tmp_path)

    # Die Feinanalyse entscheidet denselben Clip neu — ab hier hat die
    # Amsel keinen einzigen Beleg mehr im Archiv.
    _event(tmp_path, "cam_a", "evt_1", bird_species="Elster")
    out = resync_species_board(_store(tmp_path), tmp_path)

    assert out["revoked"] == 1
    assert "amsel" not in _unlocked(tmp_path)
    # „Graureiher" steht im Katalog gar nicht — nichts freizuschalten,
    # also auch nichts zurückzunehmen.
    assert sorted(_unlocked(tmp_path)) == ["elster"]


def test_das_erstsichtungsdatum_ueberlebt_jeden_abgleich(tmp_path):
    _event(tmp_path, "cam_a", "evt_0", bird_species="Elster", time="2026-09-06T08:00:00")
    resync_species_board(_store(tmp_path), tmp_path)
    first = _unlocked(tmp_path)["elster"]["date"]

    _event(tmp_path, "cam_b", "evt_1", bird_species="Elster", time="2026-09-07T09:00:00")
    resync_species_board(_store(tmp_path), tmp_path)

    entry = _unlocked(tmp_path)["elster"]
    assert entry["date"] == first == "2026-09-06T08:00:00"
    assert entry["count"] == 2


def test_der_abgleich_ruehrt_die_quests_nicht_an(tmp_path):
    # In derselben Datei wohnen die Quest-Blöcke. Ein Abgleich, der über
    # sie hinwegräumt, kostet den Fortschritt, den niemand beanstandet
    # hat.
    (tmp_path / "achievements.json").write_text(
        json.dumps({"quests": {"woche": 3}, "quests_archive": {"a": 1}, "amsel": {"count": 9}}),
        encoding="utf-8",
    )
    _event(tmp_path, "cam_a", "evt_0", bird_species="Elster")

    resync_species_board(_store(tmp_path), tmp_path)

    data = _unlocked(tmp_path)
    assert data["quests"] == {"woche": 3}
    assert data["quests_archive"] == {"a": 1}
    assert "amsel" not in data


def test_der_abgleich_laeuft_zweimal_ohne_etwas_zu_aendern(tmp_path):
    _event(tmp_path, "cam_a", "evt_0", bird_species="Rotkehlchen")
    resync_species_board(_store(tmp_path), tmp_path)
    before = _unlocked(tmp_path)

    assert resync_species_board(_store(tmp_path), tmp_path) == {
        "unlocked": 0,
        "revoked": 0,
        "species": 1,
    }
    assert _unlocked(tmp_path) == before


def test_zwei_schreibweisen_derselben_art_zaehlen_zusammen(tmp_path):
    # „Grünfink" und „gruenfink" zeigen auf dieselbe Abzeichen-ID. Ohne
    # Addition entschiede die Reihenfolge des Verzeichnisdurchlaufs, wie
    # oft ein Grünfink gesehen wurde.
    _event(tmp_path, "cam_a", "evt_0", bird_species="Grünfink")
    _event(tmp_path, "cam_a", "evt_1", bird_species="gruenfink")

    resync_species_board(_store(tmp_path), tmp_path)

    assert _unlocked(tmp_path)["gruenfink"]["count"] == 2


def test_der_abgleich_stolpert_nicht_ueber_spuren_sidecars(tmp_path):
    _event(tmp_path, "cam_a", "evt_0", bird_species="Amsel")
    d = tmp_path / "motion_detection" / "cam_a" / "2026-09-06"
    (d / "evt_0.tracks.json").write_text('{"tracks": []}', encoding="utf-8")
    (d / "kaputt.json").write_text("nicht json", encoding="utf-8")

    assert resync_species_board(_store(tmp_path), tmp_path) == {
        "unlocked": 1,
        "revoked": 0,
        "species": 1,
    }


def test_eine_kaputte_datei_bricht_den_abgleich_ab_statt_sie_zu_ueberschreiben(tmp_path):
    (tmp_path / "achievements.json").write_text("{kaputt", encoding="utf-8")
    _event(tmp_path, "cam_a", "evt_0", bird_species="Amsel")

    assert resync_species_board(_store(tmp_path), tmp_path) == {
        "unlocked": 0,
        "revoked": 0,
        "species": 0,
    }
    assert (tmp_path / "achievements.json").read_text(encoding="utf-8") == "{kaputt"


def test_ohne_archiv_wird_nichts_zurueckgenommen(tmp_path):
    # DER GEFÄHRLICHSTE FALL. „Kein Archiv gefunden" und „Archiv gefunden,
    # keine Art darin" sehen als Zählung identisch aus — und der zweite
    # nimmt zu Recht jedes Abzeichen zurück. Würde der erste genauso
    # behandelt, räumte ein beim Start noch nicht eingehängter
    # Datenträger das ganze Raster ab, aus einem Grund, der mit Arten
    # nichts zu tun hat.
    unlock_species(tmp_path, "Amsel", camera_id="cam_a")
    before = _unlocked(tmp_path)

    assert tally_species(tmp_path / "gibtsnicht") == {}
    assert tally_species(None) == {}
    for store in (_Store(tmp_path / "gibtsnicht"), _Store(None)):
        assert resync_species_board(store, tmp_path) == {
            "unlocked": 0,
            "revoked": 0,
            "species": 0,
        }
    assert apply_species_tally(None, {}) == {"unlocked": 0, "revoked": 0, "species": 0}
    assert _unlocked(tmp_path) == before


def test_ein_leergeraeumtes_archiv_nimmt_sehr_wohl_zurueck(tmp_path):
    # Die Gegenprobe zum Test darüber: das Verzeichnis IST da und enthält
    # keine Art mehr, und auch das Sichtungsbuch kennt sie nicht — kein
    # Beleg irgendwo, also auch kein Abzeichen.
    _event(tmp_path, "cam_a", "evt_0", bird_species="Elster")
    resync_species_board(_store(tmp_path), tmp_path)
    (tmp_path / "motion_detection" / "cam_a" / "2026-09-06" / "evt_0.json").unlink()

    assert resync_species_board(_store(tmp_path), tmp_path)["revoked"] == 1
    assert _unlocked(tmp_path) == {}


# ── Das Sichtungsbuch trägt, was das Archiv verloren hat ────────────────
#
# 31.12.2026: die Clips von vier Monaten waren weg, das Raster zählte nur
# die Platte und stand auf „0 von 27". Im Buch standen 285 Sichtungen.


def _sighting(root, event_id, species, time="2026-09-06T08:00:00", cam="cam_a"):
    record_sighting(
        root,
        {"event_id": event_id, "camera_id": cam, "time": time, "bird_species": species},
    )


def test_ein_geloeschter_clip_behaelt_sein_abzeichen(tmp_path):
    _event(tmp_path, "cam_a", "evt_0", bird_species="Amsel", time="2026-09-06T08:00:00")
    _sighting(tmp_path, "evt_0", "Amsel")
    resync_species_board(_store(tmp_path), tmp_path)

    (tmp_path / "motion_detection" / "cam_a" / "2026-09-06" / "evt_0.json").unlink()
    out = resync_species_board(_store(tmp_path), tmp_path)

    assert out["revoked"] == 0
    assert _unlocked(tmp_path)["amsel"]["count"] == 1


def test_eine_art_nur_im_buch_zaehlt_mit_erstem_datum(tmp_path):
    (tmp_path / "motion_detection").mkdir()
    for i, day in enumerate(("03", "01", "02")):
        _sighting(tmp_path, f"k_{i}", "Kohlmeise", time=f"2026-09-{day}T08:00:00", cam="cam_b")

    assert resync_species_board(_store(tmp_path), tmp_path)["unlocked"] == 1

    entry = _unlocked(tmp_path)["kohlmeise"]
    assert entry["count"] == 3
    assert entry["date"] == "2026-09-01T08:00:00"
    assert entry["camera_id"] == "cam_b"


def test_eine_ruecknahme_im_buch_gibt_kein_abzeichen(tmp_path):
    # Eine Artkorrektur schreibt die Rücknahme ins Buch. Ist der Clip
    # danach weg, darf die alte Art nicht aus dem Buch zurückkommen.
    (tmp_path / "motion_detection").mkdir()
    _sighting(tmp_path, "evt_0", "Amsel")
    _sighting(tmp_path, "evt_0", None)

    resync_species_board(_store(tmp_path), tmp_path)

    assert "amsel" not in _unlocked(tmp_path)


def test_fuer_einen_vorhandenen_clip_gilt_das_archiv(tmp_path):
    # Das Buch sagt noch „Amsel", die Feinanalyse hat den Clip schon
    # neu entschieden — der nächtliche Nachtrag kommt erst später.
    _event(tmp_path, "cam_a", "evt_0", bird_species="Elster")
    _sighting(tmp_path, "evt_0", "Amsel")

    resync_species_board(_store(tmp_path), tmp_path)

    assert sorted(_unlocked(tmp_path)) == ["elster"]
    assert _unlocked(tmp_path)["elster"]["count"] == 1


# ── Die letzten Videos einer Art ────────────────────────────────────────
#
# Das Abzeichen überlebt die Löschung (siehe oben), das Video nicht.
# „kein spezies unlock ohne beweisvideo!" — darum bleiben je Art die
# neuesten Aufnahmen stehen, und eine Sammellöschung fragt nach.


def _clips(root, species, n, cam="cam_a", day="2026-09-06", first=0):
    for i in range(n):
        _event(
            root,
            cam,
            f"{species.lower()}_{first + i}",
            bird_species=species,
            time=f"2026-09-{6 + (first + i) % 20:02d}T08:00:00",
        )


def test_die_zehn_neuesten_aufnahmen_je_art_sind_unantastbar(tmp_path):
    _clips(tmp_path, "Elster", 25)
    _clips(tmp_path, "Amsel", 3)

    proof = proof_event_ids(tmp_path / "motion_detection")

    # 10 von 25 Elstern, und alle drei Amseln — eine Art mit weniger als
    # zehn Aufnahmen behält schlicht alle.
    assert sum(1 for i in proof if i.startswith("elster_")) == 10
    assert sum(1 for i in proof if i.startswith("amsel_")) == 3


def test_die_neuesten_bleiben_nicht_die_aeltesten(tmp_path):
    for i, day in enumerate(("06", "07", "08")):
        _event(tmp_path, "cam_a", f"e{i}", bird_species="Elster", time=f"2026-09-{day}T08:00:00")

    assert proof_event_ids(tmp_path / "motion_detection", keep=1) == {"e2"}


def test_videos_gehen_vor_standbildern(tmp_path):
    """Ein Standbild belegt die Art schlechter als ein Clip — darum füllen
    Standbilder erst auf, wenn es zu wenige Videos gibt."""
    video = {"video_relpath": "cam_a/alt_video.mp4"}
    _event(tmp_path, "cam_a", "alt_video", bird_species="Amsel", time="2026-09-06T08:00", **video)
    _event(tmp_path, "cam_a", "neu_bild", bird_species="Amsel", time="2026-09-08T08:00")

    root = tmp_path / "motion_detection"
    assert proof_event_ids(root, keep=1) == {"alt_video"}
    assert proof_event_ids(root, keep=2) == {"alt_video", "neu_bild"}


def test_je_woche_bleibt_eine_aufnahme(tmp_path):
    """„eins pro woche bleibt … vögel aus allen jahreszeiten" — über die
    neuesten hinaus bleibt je Woche (Mo–So) die beste Aufnahme stehen."""
    # Drei Wochen, je zwei Amseln; nur in der mittleren Woche ein Video.
    for name, day, video in (
        ("w1_a", "01", False),
        ("w1_b", "02", False),
        ("w2_a", "08", True),
        ("w2_b", "09", False),
        ("w3_a", "15", False),
        ("w3_b", "16", False),
    ):
        extra = {"video_relpath": f"cam_a/{name}.mp4"} if video else {}
        _event(tmp_path, "cam_a", name, bird_species="Amsel", time=f"2026-09-{day}T08:00", **extra)

    root = tmp_path / "motion_detection"
    assert proof_event_ids(root, keep=1) == {"w2_a"}
    # In Woche 2 bleibt das Video, nicht die neuere Aufnahme ohne.
    assert proof_event_ids(root, keep=1, every_days=7) == {"w1_b", "w2_a", "w3_b"}
    assert proof_event_ids(root, keep=1, every_days=0) == {"w2_a"}


def test_eine_loeschung_die_eine_art_restlos_traefe_wird_gemeldet(tmp_path):
    _clips(tmp_path, "Elster", 12)
    _clips(tmp_path, "Amsel", 2)
    events_dir = tmp_path / "motion_detection"

    # Beide Amseln weg, eine einzelne Elster weg.
    losing = species_losing_last_proof(events_dir, ["amsel_0", "amsel_1", "elster_0"])

    assert losing == {"Amsel": 2}, "nur die Art, die JEDEN Beleg verliert"


def test_ohne_treffer_wird_nicht_gefragt(tmp_path):
    _clips(tmp_path, "Elster", 12)
    events_dir = tmp_path / "motion_detection"
    assert species_losing_last_proof(events_dir, []) == {}
    assert species_losing_last_proof(events_dir, ["elster_0", "elster_1"]) == {}
    # Eine ID, die es gar nicht gibt, betrifft niemanden.
    assert species_losing_last_proof(events_dir, ["gibtsnicht"]) == {}


# ── Steckbrief-Kennzahlen ───────────────────────────────────────────────
#
# „trage je Dossier: wie oft gesehen, wann das erste Mal und wie oft je
# Tag ca?!" — aus demselben Lauf über das Archiv, der das Abzeichen
# entscheidet, damit Kachel und Kennzahl nicht auseinanderlaufen können.


def test_die_rate_zaehlt_ueber_die_spanne_einschliesslich_beider_tage():
    # Drei Aufnahmen an EINEM Tag sind drei je Tag, nicht drei je Jahr.
    assert sightings_per_day(3, "2026-09-11T08:00:00", "2026-09-11T18:00:00") == 3.0
    # Zehn über zehn Tage: eine je Tag.
    assert sightings_per_day(10, "2026-09-01T08:00:00", "2026-09-10T08:00:00") == 1.0
    assert sightings_per_day(3, "2026-09-01T08:00:00", "2026-09-10T08:00:00") == 0.3


def test_ohne_lesbares_datum_gibt_es_keine_rate():
    assert sightings_per_day(5, "", "2026-09-10T08:00:00") == 0.0
    assert sightings_per_day(5, "irgendwann", "auch irgendwann") == 0.0
    assert sightings_per_day(0, "2026-09-01T08:00:00", "2026-09-10T08:00:00") == 0.0


def test_die_kennzahlen_stehen_am_abzeichen(tmp_path):
    for day in ("06", "06", "07", "09"):
        _event(
            tmp_path,
            "cam_a",
            f"e_{day}_{len(day)}_{day}",
            bird_species="Elster",
            time=f"2026-09-{day}T08:00:00",
        )
    # Vier Ereignisse, aber zwei am selben Tag → drei verschiedene Tage.
    _event(tmp_path, "cam_a", "e_extra", bird_species="Elster", time="2026-09-06T09:00:00")

    resync_species_board(_store(tmp_path), tmp_path)

    entry = _unlocked(tmp_path)["elster"]
    assert entry["date"].startswith("2026-09-06")
    assert entry["last"].startswith("2026-09-09")
    assert entry["days"] == 3, "drei Kalendertage, nicht vier Aufnahmen"
    # 4 Aufnahmen über den 06.–09. = vier Tage → 1,0 je Tag.
    assert entry["per_day"] == 1.0
