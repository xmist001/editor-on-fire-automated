"""
Manifest Generator - Creates Rocksmith 2014 manifest JSON and HSAN files.
"""

import json
import hashlib
import uuid
from pathlib import Path
from typing import Dict, Any, List


TUNING_KEYS = {
    "EStandard": {"String0": 0, "String1": 0, "String2": 0, "String3": 0, "String4": 0, "String5": 0},
    "DropD": {"String0": -2, "String1": 0, "String2": 0, "String3": 0, "String4": 0, "String5": 0},
    "Eb": {"String0": -1, "String1": -1, "String2": -1, "String3": -1, "String4": -1, "String5": -1},
    "EbDropDb": {"String0": -3, "String1": -1, "String2": -1, "String3": -1, "String4": -1, "String5": -1},
    "DStandard": {"String0": -2, "String1": -2, "String2": -2, "String3": -2, "String4": -2, "String5": -2},
    "DropC": {"String0": -4, "String1": -2, "String2": -2, "String3": -2, "String4": -2, "String5": -2},
}


class ManifestGenerator:
    def __init__(self, song_key: str, artist: str, title: str,
                 album: str, year: int, arrangement_type: str, tuning: str):
        self.song_key = song_key
        self.artist = artist
        self.title = title
        self.album = album
        self.year = year
        self.arrangement_type = arrangement_type
        self.tuning = tuning
        # Generate deterministic IDs based on song content
        self.persistent_id = self._generate_id(f"{song_key}_{arrangement_type}")
        self.dlc_key = f"Song{song_key.capitalize()}"

    def _generate_id(self, seed: str) -> str:
        """Generate a deterministic UUID-like ID from a seed."""
        h = hashlib.md5(seed.encode()).hexdigest()
        return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}".upper()

    def generate(self, temp_dir: Path, audio_info: Dict, chart_data: Dict) -> Dict[str, Path]:
        """Generate all manifest files. Returns dict of internal_path -> file_path."""
        files = {}

        # Arrangement manifest JSON
        manifest_json = self._create_arrangement_manifest(audio_info, chart_data)
        json_filename = f"{self.song_key}_{self.arrangement_type}.json"
        json_path = temp_dir / json_filename
        json_path.write_text(json.dumps(manifest_json, indent=2), encoding='utf-8')
        
        internal_manifest_dir = f"manifests/songs_dlc_{self.song_key}"
        files[f"{internal_manifest_dir}/{json_filename}"] = json_path

        # HSAN (aggregated manifest)
        hsan = self._create_hsan(audio_info, chart_data)
        hsan_filename = f"songs_dlc_{self.song_key}.hsan"
        hsan_path = temp_dir / hsan_filename
        hsan_path.write_text(json.dumps(hsan, indent=2), encoding='utf-8')
        files[f"{internal_manifest_dir}/{hsan_filename}"] = hsan_path

        # App ID file
        appid_path = temp_dir / "appid.appid"
        appid_path.write_text("248750", encoding='utf-8')  # RS2014 Remastered App ID
        files["appid.appid"] = appid_path

        # Toolkit version file
        toolkit_path = temp_dir / "toolkit.version"
        toolkit_path.write_text(
            "Package Author: AutoPSARC\n"
            "Package Version: 1.0\n"
            "Package Comment: Auto-generated\n"
            "Toolkit Version: AutoPSARC 1.0\n",
            encoding='utf-8'
        )
        files["toolkit.version"] = toolkit_path

        # Showlights XML (minimal)
        showlights = self._create_showlights(audio_info, chart_data)
        showlights_path = temp_dir / f"{self.song_key}_showlights.xml"
        showlights_path.write_text(showlights, encoding='utf-8')
        files[f"songs/arr/{self.song_key}_showlights.xml"] = showlights_path

        # Flat model (empty placeholder)
        flat_path = temp_dir / "rsenumerable_song.flat"
        flat_path.write_bytes(b'')
        files[f"flatmodels/rs/rsenumerable_song.flat"] = flat_path

        return files

    def _create_arrangement_manifest(self, audio_info: Dict, chart_data: Dict) -> Dict:
        """Create the arrangement manifest JSON."""
        arrangement_name = self.arrangement_type.capitalize()
        
        manifest = {
            "ModelName": "RSEnumerable_Song",
            "IterationVersion": 2,
            "InsertRoot": f"Static.Songs.Headers.Default_DLC_{self.dlc_key}",
            "Entries": {
                self.persistent_id: {
                    "Attributes": self._create_attributes(audio_info, chart_data)
                }
            }
        }
        return manifest

    def _create_attributes(self, audio_info: Dict, chart_data: Dict) -> Dict:
        """Create manifest attributes."""
        arrangement_name = self.arrangement_type.capitalize()
        
        attrs = {
            "AlbumArt": f"urn:image:dds:album_{self.song_key}",
            "AlbumName": self.album if self.album else "Unknown Album",
            "AlbumNameSort": self.album if self.album else "Unknown Album",
            "ArrangementName": arrangement_name,
            "ArrangementSort": 0 if self.arrangement_type == "lead" else 1,
            "ArrangementType": self._get_arrangement_type_id(),
            "ArtistName": self.artist,
            "ArtistNameSort": self.artist,
            "BlockAsset": f"urn:emergent-world:{self.song_key}",
            "CentOffset": 0.0,
            "DLC": True,
            "DLCKey": self.dlc_key,
            "DNA_Chords": 0.0,
            "DNA_Riffs": 1.0,
            "DNA_Solo": 0.0,
            "DynamicVisualDensity": [2.0] * 20,
            "FullName": f"{self.dlc_key}_{arrangement_name}",
            "MasterID_RDV": abs(hash(self.persistent_id)) % 1000000,
            "MaxPhraseDifficulty": 0,
            "NotesEasy": chart_data['note_count'],
            "NotesMedium": chart_data['note_count'],
            "NotesHard": chart_data['note_count'],
            "PersistentID": self.persistent_id,
            "PhraseIterations": len(chart_data['sections']),
            "PreviewBankPath": f"song_{self.song_key}_preview.bnk",
            "RelativeDifficulty": 0,
            "Representative": 1,
            "RouteMask": self._get_route_mask(),
            "Score_MaxNotes": chart_data['note_count'],
            "Score_PNV": 100000.0 / max(1, chart_data['note_count']),
            "Sections": len(chart_data['sections']),
            "Shipping": True,
            "ShowlightsXML": f"urn:application:xml:song_{self.song_key}_showlights",
            "SKU": "RS2",
            "SongAsset": f"urn:application:musicgame-song:{self.song_key}_{self.arrangement_type}",
            "SongBank": f"song_{self.song_key}.bnk",
            "SongDiffEasy": 0,
            "SongDiffHard": 0,
            "SongDiffMed": 0,
            "SongDifficulty": 0.5,
            "SongEvent": f"Play_{self.song_key}",
            "SongKey": self.dlc_key,
            "SongLength": audio_info['duration'],
            "SongName": self.title,
            "SongNameSort": self.title,
            "SongPartition": 1,
            "SongXml": f"urn:application:xml:song_{self.song_key}_{self.arrangement_type}",
            "SongYear": self.year,
            "TargetScore": 100000,
            "Tone_A": "",
            "Tone_B": "",
            "Tone_Base": f"$[35720]Auto_{arrangement_name}",
            "Tone_C": "",
            "Tone_D": "",
            "Tone_Multiplayer": "",
            "Tuning": TUNING_KEYS.get(self.tuning, TUNING_KEYS["EStandard"]),
        }
        return attrs

    def _create_hsan(self, audio_info: Dict, chart_data: Dict) -> Dict:
        """Create HSAN (aggregated manifest) file."""
        return {
            "ModelName": "RSEnumerable_Song",
            "IterationVersion": 2,
            "InsertRoot": f"Static.Songs.Headers.Default_DLC_{self.dlc_key}",
            "Entries": {
                self.persistent_id: {
                    "Attributes": {
                        "AlbumName": self.album if self.album else "Unknown Album",
                        "ArtistName": self.artist,
                        "ArrangementName": self.arrangement_type.capitalize(),
                        "DLCKey": self.dlc_key,
                        "LeaderboardChallengeRating": 0,
                        "ManifestUrn": f"urn:database:json-db:songs_dlc_{self.song_key}",
                        "PersistentID": self.persistent_id,
                        "SKU": "RS2",
                        "SongKey": self.dlc_key,
                        "SongName": self.title,
                        "SongNameSort": self.title,
                    }
                }
            }
        }

    def _create_showlights(self, audio_info: Dict, chart_data: Dict) -> str:
        """Create minimal showlights XML."""
        lines = ['<?xml version="1.0" encoding="utf-8"?>']
        lines.append('<showlights count="{0}">'.format(len(chart_data['sections'])))
        
        # Generate showlight entries at section boundaries
        colors = [24, 36, 48, 60, 72, 84]  # Different beam colors
        for i, section in enumerate(chart_data['sections']):
            color = colors[i % len(colors)]
            lines.append(f'  <showlight time="{section["time"]:.3f}" note="{color}" />')

        lines.append('</showlights>')
        return '\n'.join(lines)

    def _get_arrangement_type_id(self) -> int:
        """Get numeric arrangement type."""
        types = {"lead": 0, "rhythm": 1, "combo": 2, "bass": 3}
        return types.get(self.arrangement_type, 0)

    def _get_route_mask(self) -> int:
        """Get route mask for arrangement."""
        if self.arrangement_type == "bass":
            return 4
        elif self.arrangement_type == "rhythm":
            return 2
        return 1
