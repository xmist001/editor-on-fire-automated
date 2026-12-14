"""
SNG Compiler - Compiles Rocksmith 2014 XML to SNG binary format.

The SNG format is Rocksmith's compiled arrangement format.
This implements the RS2014 SNG specification.
"""

import struct
import hashlib
from pathlib import Path
from typing import Dict, Any, List, BinaryIO
import xml.etree.ElementTree as ET

# SNG encryption key for PC (Rocksmith 2014)
# This is the well-known community-discovered key
SNG_KEY_PC = bytes([
    0xCB, 0x64, 0x8D, 0xF3, 0xD1, 0x2A, 0x16, 0xBF,
    0x71, 0x70, 0x14, 0x14, 0xE6, 0x9E, 0x19, 0xFD,
    0x4A, 0x19, 0xFB, 0xD9, 0xDA, 0x3B, 0x23, 0x36,
    0x6D, 0x5F, 0x83, 0x21, 0x87, 0x14, 0x28, 0x6B
])


class SNGCompiler:
    """Compiles Rocksmith 2014 XML arrangement to SNG binary format."""

    def compile(self, xml_path: Path, sng_path: Path, audio_info: Dict[str, Any]):
        """Compile XML arrangement to SNG format."""
        tree = ET.parse(str(xml_path))
        root = tree.getroot()

        # Parse XML into structured data
        sng_data = self._parse_xml(root, audio_info)

        # Write binary SNG
        raw_sng = self._write_binary(sng_data)

        # For PSARC packaging, we write the unencrypted SNG
        # (encryption happens at PSARC level for custom DLC)
        sng_path.write_bytes(raw_sng)

    def _parse_xml(self, root: ET.Element, audio_info: Dict) -> Dict:
        """Parse XML into SNG data structure."""
        data = {}

        # BPM data (ebeats)
        data['beats'] = []
        ebeats = root.find('ebeats')
        if ebeats is not None:
            for eb in ebeats.findall('ebeat'):
                data['beats'].append({
                    'time': float(eb.get('time', '0')),
                    'measure': int(eb.get('measure', '-1')),
                    'beat': 0,
                    'phraseIteration': 0,
                    'mask': 1 if int(eb.get('measure', '-1')) >= 0 else 0,
                })

        # Phrases
        data['phrases'] = []
        phrases = root.find('phrases')
        if phrases is not None:
            for p in phrases.findall('phrase'):
                data['phrases'].append({
                    'solo': int(p.get('solo', '0')),
                    'disparity': int(p.get('disparity', '0')),
                    'ignore': int(p.get('ignore', '0')),
                    'maxDifficulty': int(p.get('maxDifficulty', '0')),
                    'phraseIterationLinks': 0,
                    'name': p.get('name', ''),
                })

        # Phrase iterations
        data['phraseIterations'] = []
        pi_elem = root.find('phraseIterations')
        if pi_elem is not None:
            for pi in pi_elem.findall('phraseIteration'):
                data['phraseIterations'].append({
                    'phraseId': int(pi.get('phraseId', '0')),
                    'time': float(pi.get('time', '0')),
                    'endTime': audio_info['duration'],
                    'difficulty': [0, 0, 0],
                })
        # Fix end times
        for i in range(len(data['phraseIterations']) - 1):
            data['phraseIterations'][i]['endTime'] = data['phraseIterations'][i + 1]['time']

        # Chord templates
        data['chordTemplates'] = []

        # Sections
        data['sections'] = []
        sections = root.find('sections')
        if sections is not None:
            for s in sections.findall('section'):
                data['sections'].append({
                    'name': s.get('name', ''),
                    'number': int(s.get('number', '1')),
                    'startTime': float(s.get('startTime', '0')),
                    'endTime': audio_info['duration'],
                    'startPhraseIterationId': 0,
                    'endPhraseIterationId': 0,
                    'stringMask': [0] * 36,
                })
        # Fix section end times
        for i in range(len(data['sections']) - 1):
            data['sections'][i]['endTime'] = data['sections'][i + 1]['startTime']

        # Events
        data['events'] = []

        # Levels (arrangements/notes)
        data['levels'] = []
        levels = root.find('levels')
        if levels is not None:
            for level_elem in levels.findall('level'):
                level_data = self._parse_level(level_elem)
                data['levels'].append(level_data)

        # Metadata
        data['metadata'] = {
            'maxScore': 100000.0,
            'maxNotesAndChords': sum(len(l.get('notes', [])) + len(l.get('chords', [])) for l in data['levels']),
            'maxNotesAndChordsReal': sum(len(l.get('notes', [])) + len(l.get('chords', [])) for l in data['levels']),
            'pointsPerNote': 0.0,
            'firstBeatLength': data['beats'][1]['time'] - data['beats'][0]['time'] if len(data['beats']) > 1 else 0.5,
            'startTime': data['beats'][0]['time'] if data['beats'] else 0.0,
            'capo': 0,
            'lastConversionDateTime': "0",
            'part': 1,
            'songLength': audio_info['duration'],
            'tuning': [0, 0, 0, 0, 0, 0],
            'firstNoteTime': 0.0,
            'firstNoteTime2': 0.0,
            'maxDifficulty': 0,
        }

        # Set first note time
        if data['levels'] and data['levels'][0].get('notes'):
            data['metadata']['firstNoteTime'] = data['levels'][0]['notes'][0]['time']
            data['metadata']['firstNoteTime2'] = data['levels'][0]['notes'][0]['time']

        # Points per note
        total_notes = data['metadata']['maxNotesAndChords']
        if total_notes > 0:
            data['metadata']['pointsPerNote'] = 100000.0 / total_notes

        # Parse tuning
        tuning_elem = root.find('tuning')
        if tuning_elem is not None:
            for i in range(6):
                data['metadata']['tuning'][i] = int(tuning_elem.get(f'string{i}', '0'))

        return data

    def _parse_level(self, level_elem: ET.Element) -> Dict:
        """Parse a single difficulty level."""
        level = {'difficulty': int(level_elem.get('difficulty', '0'))}

        # Notes
        level['notes'] = []
        notes_elem = level_elem.find('notes')
        if notes_elem is not None:
            for n in notes_elem.findall('note'):
                note = {
                    'time': float(n.get('time', '0')),
                    'string': int(n.get('string', '0')),
                    'fret': int(n.get('fret', '0')),
                    'sustain': float(n.get('sustain', '0')),
                    'bend': int(n.get('bend', '0')),
                    'slideTo': int(n.get('slideTo', '-1')),
                    'hammerOn': int(n.get('hammerOn', '0')),
                    'pullOff': int(n.get('pullOff', '0')),
                    'mute': int(n.get('mute', '0')),
                    'palmMute': int(n.get('palmMute', '0')),
                    'harmonic': int(n.get('harmonic', '0')),
                    'accent': int(n.get('accent', '0')),
                    'anchorFret': 0,
                    'anchorWidth': 4,
                    'fingerprint': -1,
                }
                level['notes'].append(note)

        # Chords
        level['chords'] = []

        # Anchors
        level['anchors'] = []
        anchors_elem = level_elem.find('anchors')
        if anchors_elem is not None:
            for a in anchors_elem.findall('anchor'):
                level['anchors'].append({
                    'time': float(a.get('time', '0')),
                    'endTime': 0.0,  # Computed later
                    'fret': int(a.get('fret', '1')),
                    'width': int(a.get('width', '4')),
                    'phraseIterationId': 0,
                })
        # Fix anchor end times
        for i in range(len(level['anchors']) - 1):
            level['anchors'][i]['endTime'] = level['anchors'][i + 1]['time']
        if level['anchors']:
            level['anchors'][-1]['endTime'] = level['anchors'][-1]['time'] + 10.0

        # Hand shapes
        level['handShapes'] = []

        return level

    def _write_binary(self, data: Dict) -> bytes:
        """Write SNG data to binary format."""
        buf = bytearray()

        # SNG header
        buf.extend(struct.pack('<I', len(data['beats'])))
        for beat in data['beats']:
            buf.extend(struct.pack('<f', beat['time']))
            buf.extend(struct.pack('<h', beat['measure']))
            buf.extend(struct.pack('<h', beat['beat']))
            buf.extend(struct.pack('<I', beat['phraseIteration']))
            buf.extend(struct.pack('<I', beat['mask']))

        # Phrases
        buf.extend(struct.pack('<I', len(data['phrases'])))
        for phrase in data['phrases']:
            buf.extend(struct.pack('<B', phrase['solo']))
            buf.extend(struct.pack('<B', phrase['disparity']))
            buf.extend(struct.pack('<B', phrase['ignore']))
            buf.extend(struct.pack('<B', 0))  # padding
            buf.extend(struct.pack('<I', phrase['maxDifficulty']))
            buf.extend(struct.pack('<I', phrase['phraseIterationLinks']))
            # Name: 32 bytes, null-padded
            name_bytes = phrase['name'].encode('utf-8')[:31]
            buf.extend(name_bytes.ljust(32, b'\x00'))

        # Chord templates
        buf.extend(struct.pack('<I', len(data['chordTemplates'])))

        # Chord notes (empty)
        buf.extend(struct.pack('<I', 0))

        # Vocals (empty for guitar arrangements)
        buf.extend(struct.pack('<I', 0))

        # Symbols header (empty)
        if len(data.get('vocals', [])) == 0:
            buf.extend(struct.pack('<I', 0))  # symbolsHeader count

        # Phrase iterations
        buf.extend(struct.pack('<I', len(data['phraseIterations'])))
        for pi in data['phraseIterations']:
            buf.extend(struct.pack('<I', pi['phraseId']))
            buf.extend(struct.pack('<f', pi['time']))
            buf.extend(struct.pack('<f', pi['endTime']))
            for d in pi['difficulty']:
                buf.extend(struct.pack('<I', d))

        # Phrase extra info (empty)
        buf.extend(struct.pack('<I', 0))

        # New linked difficulties (empty)
        buf.extend(struct.pack('<I', 0))

        # Actions (empty)
        buf.extend(struct.pack('<I', 0))

        # Events
        buf.extend(struct.pack('<I', len(data['events'])))

        # Tone changes (empty)
        buf.extend(struct.pack('<I', 0))

        # DNAs (empty)
        buf.extend(struct.pack('<I', 0))

        # Sections
        buf.extend(struct.pack('<I', len(data['sections'])))
        for section in data['sections']:
            name_bytes = section['name'].encode('utf-8')[:31]
            buf.extend(name_bytes.ljust(32, b'\x00'))
            buf.extend(struct.pack('<I', section['number']))
            buf.extend(struct.pack('<f', section['startTime']))
            buf.extend(struct.pack('<f', section['endTime']))
            buf.extend(struct.pack('<I', section['startPhraseIterationId']))
            buf.extend(struct.pack('<I', section['endPhraseIterationId']))
            for mask in section['stringMask']:
                buf.extend(struct.pack('<B', mask))

        # Levels (arrangements)
        buf.extend(struct.pack('<I', len(data['levels'])))
        for level in data['levels']:
            buf.extend(self._write_level(level))

        # Metadata
        meta = data['metadata']
        buf.extend(struct.pack('<d', meta['maxScore']))
        buf.extend(struct.pack('<d', meta['maxNotesAndChords']))
        buf.extend(struct.pack('<d', meta['maxNotesAndChordsReal']))
        buf.extend(struct.pack('<d', meta['pointsPerNote']))
        buf.extend(struct.pack('<f', meta['firstBeatLength']))
        buf.extend(struct.pack('<f', meta['startTime']))
        buf.extend(struct.pack('<b', meta['capo']))
        # lastConversionDateTime: 32 bytes
        lcd = meta['lastConversionDateTime'].encode('utf-8')[:31]
        buf.extend(lcd.ljust(32, b'\x00'))
        buf.extend(struct.pack('<h', meta['part']))
        buf.extend(struct.pack('<f', meta['songLength']))
        # Tuning: 6 shorts
        for t in meta['tuning']:
            buf.extend(struct.pack('<h', t))
        buf.extend(struct.pack('<f', meta['firstNoteTime']))
        buf.extend(struct.pack('<f', meta['firstNoteTime2']))
        buf.extend(struct.pack('<i', meta['maxDifficulty']))

        return bytes(buf)

    def _write_level(self, level: Dict) -> bytes:
        """Write a single arrangement level to binary."""
        buf = bytearray()

        buf.extend(struct.pack('<I', level['difficulty']))

        # Anchors
        buf.extend(struct.pack('<I', len(level['anchors'])))
        for anchor in level['anchors']:
            buf.extend(struct.pack('<f', anchor['time']))
            buf.extend(struct.pack('<f', anchor['endTime']))
            buf.extend(struct.pack('<f', float(anchor['fret'])))
            buf.extend(struct.pack('<f', float(anchor['width'])))
            buf.extend(struct.pack('<I', anchor['phraseIterationId']))

        # Anchor extensions (empty)
        buf.extend(struct.pack('<I', 0))

        # Fingerprints1 (empty)
        buf.extend(struct.pack('<I', 0))

        # Fingerprints2 (empty)
        buf.extend(struct.pack('<I', 0))

        # Notes
        buf.extend(struct.pack('<I', len(level['notes'])))
        for note in level['notes']:
            buf.extend(self._write_note(note))

        # Average notes per iteration (simplified)
        num_phrase_iters = 1
        buf.extend(struct.pack('<I', num_phrase_iters))
        count = len(level['notes'])
        buf.extend(struct.pack('<I', count))

        # Notes in iterations (simplified)
        buf.extend(struct.pack('<I', 1))
        buf.extend(struct.pack('<I', count))  # total notes
        buf.extend(struct.pack('<I', count))  # notes in iter

        return bytes(buf)

    def _write_note(self, note: Dict) -> bytes:
        """Write a single note to binary SNG format."""
        buf = bytearray()

        # Build note mask
        mask = 0
        if note['sustain'] > 0:
            mask |= 0x08  # sustain
        if note['hammerOn']:
            mask |= 0x02
        if note['pullOff']:
            mask |= 0x04
        if note['mute']:
            mask |= 0x20
        if note['palmMute']:
            mask |= 0x40
        if note['harmonic']:
            mask |= 0x80
        if note['accent']:
            mask |= 0x2000
        if note['slideTo'] >= 0:
            mask |= 0x10

        buf.extend(struct.pack('<I', mask))
        buf.extend(struct.pack('<I', 0))  # flags
        buf.extend(struct.pack('<I', 0))  # hash
        buf.extend(struct.pack('<f', note['time']))
        buf.extend(struct.pack('<b', note['string']))
        buf.extend(struct.pack('<b', note['fret']))
        buf.extend(struct.pack('<b', note['anchorFret']))
        buf.extend(struct.pack('<b', note['anchorWidth']))
        buf.extend(struct.pack('<I', -1 & 0xFFFFFFFF))  # chordId (-1)
        buf.extend(struct.pack('<I', 0))  # chordNotesId
        buf.extend(struct.pack('<I', 0))  # phraseId
        buf.extend(struct.pack('<I', 0))  # phraseIterationId
        buf.extend(struct.pack('<H', note['fingerprint'] & 0xFFFF))  # fingerPrintId[0]
        buf.extend(struct.pack('<H', 0xFFFF))  # fingerPrintId[1]
        # Next/prev iteration info (simplified)
        buf.extend(struct.pack('<H', 0xFFFF))  # nextIterNote
        buf.extend(struct.pack('<H', 0xFFFF))  # prevIterNote
        buf.extend(struct.pack('<H', 0xFFFF))  # parentPrevNote
        buf.extend(struct.pack('<b', note['slideTo']))
        buf.extend(struct.pack('<b', -1))  # slideUnpitchTo
        buf.extend(struct.pack('<h', 0))  # vibrato
        buf.extend(struct.pack('<f', note['sustain']))
        buf.extend(struct.pack('<f', 0.0))  # maxBend

        # Bend data (empty)
        buf.extend(struct.pack('<I', 0))  # bend count

        return bytes(buf)
