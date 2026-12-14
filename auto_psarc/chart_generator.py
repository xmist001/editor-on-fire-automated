"""
Chart generator - creates note patterns from audio analysis.
Generates rhythmically-aware guitar notes for Rocksmith.
"""

import random
from typing import Dict, Any, List, Tuple

import numpy as np


# Tuning offsets (semitones from standard E tuning per string)
TUNINGS = {
    "EStandard": [0, 0, 0, 0, 0, 0],
    "DropD": [-2, 0, 0, 0, 0, 0],
    "Eb": [-1, -1, -1, -1, -1, -1],
    "EbDropDb": [-3, -1, -1, -1, -1, -1],
    "DStandard": [-2, -2, -2, -2, -2, -2],
    "DropC": [-4, -2, -2, -2, -2, -2],
}

# Standard tuning MIDI notes for open strings (low to high)
STANDARD_OPEN = [40, 45, 50, 55, 59, 64]  # E2, A2, D3, G3, B3, E4

# Scale patterns (frets relative to root on a given string)
PENTATONIC_MINOR = [0, 3, 5, 7, 10, 12]
PENTATONIC_MAJOR = [0, 2, 4, 7, 9, 12]


class ChartGenerator:
    def __init__(self, bpm: float, duration: float, beats: List[float],
                 onsets: List[float], density: float = 0.5,
                 arrangement_type: str = "lead", tuning: str = "EStandard"):
        self.bpm = bpm
        self.duration = duration
        self.beats = beats
        self.onsets = onsets
        self.density = max(0.1, min(1.0, density))
        self.arrangement_type = arrangement_type
        self.tuning = tuning
        self.tuning_offsets = TUNINGS.get(tuning, TUNINGS["EStandard"])

    def generate(self) -> Dict[str, Any]:
        """Generate a complete chart with notes, sections, and phrases."""
        # Generate notes based on onset positions and density
        notes = self._generate_notes()

        # Generate sections (intro, verse, chorus, etc.)
        sections = self._generate_sections()

        # Generate phrases (for Rocksmith's scoring system)
        phrases = self._generate_phrases(sections)

        # Generate anchors (fret hand positions)
        anchors = self._generate_anchors(notes)

        return {
            'notes': notes,
            'sections': sections,
            'phrases': phrases,
            'anchors': anchors,
            'note_count': len(notes),
            'bpm': self.bpm,
        }

    def _generate_notes(self) -> List[Dict[str, Any]]:
        """Generate notes at onset positions, filtered by density."""
        notes = []
        
        # Combine beats and onsets, weight by density
        if self.density < 0.3:
            # Low density: only use strong beats
            candidate_times = self.beats[::2] if len(self.beats) > 4 else self.beats
        elif self.density < 0.6:
            # Medium density: use all beats
            candidate_times = self.beats
        else:
            # High density: use onsets (more notes)
            candidate_times = self._merge_times(self.beats, self.onsets)

        # Filter by density (randomly skip some notes)
        random.seed(42)  # Deterministic generation
        filtered_times = []
        for t in candidate_times:
            if t < 0.5 or t > self.duration - 1.0:
                continue
            if random.random() < self.density:
                filtered_times.append(t)

        # Ensure minimum note count
        if len(filtered_times) < 10:
            # Fall back to beats
            filtered_times = [b for b in self.beats if 0.5 < b < self.duration - 1.0]

        # Assign frets and strings using musical patterns
        notes = self._assign_notes(filtered_times)
        return notes

    def _assign_notes(self, times: List[float]) -> List[Dict[str, Any]]:
        """Assign fret and string positions to note times."""
        notes = []
        
        # Use a simple pattern-based approach
        # Pick a root fret (common rock positions)
        root_frets = [0, 3, 5, 7, 9, 12]
        
        if self.arrangement_type == "bass":
            # Bass: strings 0-3 (low E, A, D, G), lower frets
            available_strings = [0, 1, 2, 3]
            max_fret = 12
            pattern = PENTATONIC_MINOR[:4]
        else:
            # Guitar: all 6 strings
            available_strings = [0, 1, 2, 3, 4, 5]
            max_fret = 17
            pattern = PENTATONIC_MINOR

        # Generate note sequence with musical movement
        prev_string = 2
        prev_fret = 5
        phrase_root = 5

        for i, t in enumerate(times):
            # Every 8-16 notes, maybe shift position
            if i % 12 == 0:
                phrase_root = random.choice(root_frets)

            # Choose string (prefer movement by 1 string)
            string = self._choose_string(prev_string, available_strings)
            
            # Choose fret from pattern
            fret_offset = random.choice(pattern)
            fret = phrase_root + fret_offset
            fret = max(0, min(fret, max_fret))

            # Determine sustain (note length)
            sustain = self._calculate_sustain(t, times, i)

            note = {
                'time': t,
                'string': string,
                'fret': fret,
                'sustain': sustain,
                'bend': 0,
                'slideTo': -1,
                'hammerOn': False,
                'pullOff': False,
                'mute': False,
                'palmMute': False,
                'harmonic': False,
                'accent': random.random() < 0.2,
            }

            # Occasionally add techniques
            if i > 0 and random.random() < 0.15 and self.density > 0.4:
                if abs(fret - prev_fret) <= 2 and string == prev_string:
                    note['hammerOn'] = True
                elif abs(fret - prev_fret) <= 3 and fret < prev_fret:
                    note['pullOff'] = True

            notes.append(note)
            prev_string = string
            prev_fret = fret

        return notes

    def _choose_string(self, prev_string: int, available: List[int]) -> int:
        """Choose next string with preference for small movements."""
        weights = []
        for s in available:
            dist = abs(s - prev_string)
            if dist == 0:
                weights.append(3)
            elif dist == 1:
                weights.append(5)
            elif dist == 2:
                weights.append(2)
            else:
                weights.append(1)
        
        total = sum(weights)
        r = random.random() * total
        cumulative = 0
        for s, w in zip(available, weights):
            cumulative += w
            if r <= cumulative:
                return s
        return available[0]

    def _calculate_sustain(self, time: float, times: List[float], idx: int) -> float:
        """Calculate note sustain duration."""
        if idx < len(times) - 1:
            gap = times[idx + 1] - time
            # Sustain is at most 80% of gap to next note
            sustain = min(gap * 0.8, 2.0)
            return max(0.0, sustain)
        return 0.5

    def _merge_times(self, beats: List[float], onsets: List[float]) -> List[float]:
        """Merge beat and onset times, removing duplicates within tolerance."""
        merged = sorted(set(beats + onsets))
        # Remove times too close together (< 0.05s)
        filtered = [merged[0]] if merged else []
        for t in merged[1:]:
            if t - filtered[-1] >= 0.05:
                filtered.append(t)
        return filtered

    def _generate_sections(self) -> List[Dict[str, Any]]:
        """Generate song sections based on duration."""
        sections = []
        section_types = ["intro", "verse", "chorus", "verse", "chorus", "bridge", "chorus", "outro"]
        
        # Divide song into roughly equal sections
        num_sections = min(len(section_types), max(3, int(self.duration / 30)))
        section_duration = self.duration / num_sections

        for i in range(num_sections):
            start_time = i * section_duration
            # Snap to nearest beat
            if self.beats:
                start_time = min(self.beats, key=lambda b: abs(b - start_time))
            
            name = section_types[i % len(section_types)]
            sections.append({
                'name': name,
                'time': start_time,
                'number': i + 1,
            })

        # Ensure first section starts at or near 0
        if sections and sections[0]['time'] > 1.0:
            sections[0]['time'] = self.beats[0] if self.beats else 0.0

        return sections

    def _generate_phrases(self, sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Generate Rocksmith phrases aligned with sections."""
        phrases = []
        phrase_defs = []

        # Count section name occurrences for unique phrase names
        for i, section in enumerate(sections):
            phrase_name = f"{section['name']}{section['number']}"
            phrases.append({
                'time': section['time'],
                'name': phrase_name,
                'variation': 0,
            })
            phrase_defs.append({
                'name': phrase_name,
                'maxDifficulty': 0,
                'solo': 0,
            })

        return phrases

    def _generate_anchors(self, notes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Generate fret hand position anchors."""
        anchors = []
        if not notes:
            return anchors

        # Create anchors at position changes
        current_fret = -1
        for note in notes:
            # Anchor fret is typically 1 below the lowest fret in the current region
            anchor_fret = max(1, note['fret'] - 1) if note['fret'] > 0 else 1
            if anchor_fret != current_fret:
                anchors.append({
                    'time': note['time'],
                    'fret': anchor_fret,
                    'width': 4,  # Standard 4-fret span
                })
                current_fret = anchor_fret

        return anchors
