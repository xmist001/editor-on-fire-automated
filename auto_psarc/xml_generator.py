"""
XML Generator - Creates Rocksmith 2014 arrangement XML files.
"""

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Any, List

# Tuning offsets for each preset
TUNING_OFFSETS = {
    "EStandard": {"string0": 0, "string1": 0, "string2": 0, "string3": 0, "string4": 0, "string5": 0},
    "DropD": {"string0": -2, "string1": 0, "string2": 0, "string3": 0, "string4": 0, "string5": 0},
    "Eb": {"string0": -1, "string1": -1, "string2": -1, "string3": -1, "string4": -1, "string5": -1},
    "EbDropDb": {"string0": -3, "string1": -1, "string2": -1, "string3": -1, "string4": -1, "string5": -1},
    "DStandard": {"string0": -2, "string1": -2, "string2": -2, "string3": -2, "string4": -2, "string5": -2},
    "DropC": {"string0": -4, "string1": -2, "string2": -2, "string3": -2, "string4": -2, "string5": -2},
}

ARRANGEMENT_TYPES = {
    "lead": 0,
    "rhythm": 1,
    "combo": 2,
    "bass": 3,
}


class XMLGenerator:
    def __init__(self, song_key: str, artist: str, title: str,
                 album: str, year: int, arrangement_type: str, tuning: str):
        self.song_key = song_key
        self.artist = artist
        self.title = title
        self.album = album
        self.year = year
        self.arrangement_type = arrangement_type
        self.tuning = tuning

    def write(self, chart_data: Dict[str, Any], audio_info: Dict[str, Any], output_path: Path):
        """Write a Rocksmith 2014 XML arrangement file."""
        root = ET.Element("song")

        # Song metadata
        ET.SubElement(root, "title").text = self.title
        ET.SubElement(root, "arrangement").text = self.arrangement_type.capitalize()
        ET.SubElement(root, "part").text = "1"
        ET.SubElement(root, "offset").text = "0.000"
        ET.SubElement(root, "centOffset").text = "0"
        ET.SubElement(root, "songLength").text = f"{audio_info['duration']:.3f}"
        ET.SubElement(root, "startBeat").text = "0.000"
        ET.SubElement(root, "averageTempo").text = f"{audio_info['bpm']:.3f}"

        # Tuning
        tuning_elem = ET.SubElement(root, "tuning")
        offsets = TUNING_OFFSETS.get(self.tuning, TUNING_OFFSETS["EStandard"])
        for k, v in offsets.items():
            tuning_elem.set(k, str(v))

        # Capo
        ET.SubElement(root, "capo").text = "0"
        ET.SubElement(root, "artistName").text = self.artist
        ET.SubElement(root, "albumName").text = self.album
        ET.SubElement(root, "albumYear").text = str(self.year)

        # Arrangement properties
        arr_props = ET.SubElement(root, "arrangementProperties")
        arr_props.set("represent", "1")
        arr_props.set("standardTuning", "1" if self.tuning == "EStandard" else "0")
        arr_props.set("nonStandardChords", "0")
        arr_props.set("barreChords", "0")
        arr_props.set("powerChords", "0")
        arr_props.set("dropDPower", "0")
        arr_props.set("openChords", "0")
        arr_props.set("fingerPicking", "0")
        arr_props.set("pickDirection", "0")
        arr_props.set("doubleStops", "0")
        arr_props.set("palmMutes", "0")
        arr_props.set("harmonics", "0")
        arr_props.set("pinchHarmonics", "0")
        arr_props.set("hopo", "0")
        arr_props.set("tremolo", "0")
        arr_props.set("slides", "0")
        arr_props.set("unpitchedSlides", "0")
        arr_props.set("bends", "0")
        arr_props.set("tapping", "0")
        arr_props.set("vibrato", "0")
        arr_props.set("fretHandMutes", "0")
        arr_props.set("slapPop", "0")
        arr_props.set("twoFingerPicking", "0")
        arr_props.set("fifthsAndOctaves", "0")
        arr_props.set("syncopation", "0")
        arr_props.set("bassPick", "1" if self.arrangement_type == "bass" else "0")
        arr_props.set("sustain", "0")
        arr_props.set("pathLead", "1" if self.arrangement_type in ["lead", "combo"] else "0")
        arr_props.set("pathRhythm", "1" if self.arrangement_type == "rhythm" else "0")
        arr_props.set("pathBass", "1" if self.arrangement_type == "bass" else "0")
        arr_props.set("routeMask", str(self._get_route_mask()))

        # Phrases
        self._write_phrases(root, chart_data)

        # Phrase iterations
        self._write_phrase_iterations(root, chart_data)

        # Chord templates (empty for now - single notes only)
        ET.SubElement(root, "chordTemplates")

        # Ebeats (metronome)
        self._write_ebeats(root, audio_info)

        # Sections
        self._write_sections(root, chart_data)

        # Events (empty)
        ET.SubElement(root, "events")

        # Levels (contains the actual notes)
        self._write_levels(root, chart_data)

        # Write XML
        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ")
        tree.write(str(output_path), encoding="utf-8", xml_declaration=True)

    def _get_route_mask(self) -> int:
        if self.arrangement_type == "bass":
            return 4
        elif self.arrangement_type == "rhythm":
            return 2
        else:
            return 1

    def _write_phrases(self, root: ET.Element, chart_data: Dict):
        phrases_elem = ET.SubElement(root, "phrases")
        phrases_elem.set("count", str(len(chart_data['phrases'])))
        
        seen_names = set()
        for phrase in chart_data['phrases']:
            if phrase['name'] not in seen_names:
                p = ET.SubElement(phrases_elem, "phrase")
                p.set("disparity", "0")
                p.set("ignore", "0")
                p.set("maxDifficulty", "0")
                p.set("name", phrase['name'])
                p.set("solo", "0")
                seen_names.add(phrase['name'])

    def _write_phrase_iterations(self, root: ET.Element, chart_data: Dict):
        pi_elem = ET.SubElement(root, "phraseIterations")
        pi_elem.set("count", str(len(chart_data['phrases'])))
        
        phrase_names = []
        seen = set()
        for phrase in chart_data['phrases']:
            if phrase['name'] not in seen:
                phrase_names.append(phrase['name'])
                seen.add(phrase['name'])

        for i, phrase in enumerate(chart_data['phrases']):
            pi = ET.SubElement(pi_elem, "phraseIteration")
            pi.set("time", f"{phrase['time']:.3f}")
            # Find phrase index by name
            phrase_idx = phrase_names.index(phrase['name'])
            pi.set("phraseId", str(phrase_idx))
            pi.set("variation", "")

    def _write_ebeats(self, root: ET.Element, audio_info: Dict):
        beats = audio_info['beats']
        ebeats_elem = ET.SubElement(root, "ebeats")
        ebeats_elem.set("count", str(len(beats)))

        bpm = audio_info['bpm']
        beats_per_measure = 4  # Assume 4/4 time

        for i, beat_time in enumerate(beats):
            eb = ET.SubElement(ebeats_elem, "ebeat")
            eb.set("time", f"{beat_time:.3f}")
            if i % beats_per_measure == 0:
                eb.set("measure", str(i // beats_per_measure))
            else:
                eb.set("measure", "-1")

    def _write_sections(self, root: ET.Element, chart_data: Dict):
        sections = chart_data['sections']
        sections_elem = ET.SubElement(root, "sections")
        sections_elem.set("count", str(len(sections)))

        for section in sections:
            s = ET.SubElement(sections_elem, "section")
            s.set("name", section['name'])
            s.set("number", str(section['number']))
            s.set("startTime", f"{section['time']:.3f}")

    def _write_levels(self, root: ET.Element, chart_data: Dict):
        levels_elem = ET.SubElement(root, "levels")
        levels_elem.set("count", "1")

        level = ET.SubElement(levels_elem, "level")
        level.set("difficulty", "0")

        # Notes
        notes = chart_data['notes']
        notes_elem = ET.SubElement(level, "notes")
        notes_elem.set("count", str(len(notes)))

        for note in notes:
            n = ET.SubElement(notes_elem, "note")
            n.set("time", f"{note['time']:.3f}")
            n.set("string", str(note['string']))
            n.set("fret", str(note['fret']))
            n.set("sustain", f"{note['sustain']:.3f}" if note['sustain'] > 0 else "0.000")
            n.set("bend", str(note['bend']))
            n.set("slideTo", str(note['slideTo']))
            n.set("hammerOn", "1" if note['hammerOn'] else "0")
            n.set("pullOff", "1" if note['pullOff'] else "0")
            n.set("mute", "1" if note['mute'] else "0")
            n.set("palmMute", "1" if note['palmMute'] else "0")
            n.set("harmonic", "1" if note['harmonic'] else "0")
            n.set("accent", "1" if note['accent'] else "0")

        # Chords (empty)
        chords_elem = ET.SubElement(level, "chords")
        chords_elem.set("count", "0")

        # Anchors (fret hand positions)
        anchors = chart_data['anchors']
        anchors_elem = ET.SubElement(level, "anchors")
        anchors_elem.set("count", str(len(anchors)))

        for anchor in anchors:
            a = ET.SubElement(anchors_elem, "anchor")
            a.set("time", f"{anchor['time']:.3f}")
            a.set("fret", str(anchor['fret']))
            a.set("width", str(anchor['width']))

        # Hand shapes (empty)
        hs_elem = ET.SubElement(level, "handShapes")
        hs_elem.set("count", "0")
