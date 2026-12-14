"""
Audio processing module - handles MP3 → WAV → WEM conversion and audio analysis.
"""

import subprocess
import struct
import os
from pathlib import Path
from typing import Dict, Any

import numpy as np
import librosa


class AudioProcessor:
    def __init__(self, temp_dir: Path):
        self.temp_dir = temp_dir

    def process(self, input_path: Path, song_key: str) -> Dict[str, Any]:
        """Process input MP3: convert, analyze, and prepare for Rocksmith."""
        wav_path = self.temp_dir / f"{song_key}.wav"
        ogg_path = self.temp_dir / f"{song_key}.ogg"
        wem_path = self.temp_dir / f"{song_key}.wem"
        preview_wem_path = self.temp_dir / f"{song_key}_preview.wem"

        # Convert MP3 to WAV (44100 Hz, 16-bit, stereo)
        self._convert_to_wav(input_path, wav_path)

        # Analyze audio
        analysis = self._analyze_audio(wav_path)

        # Convert to OGG (Rocksmith uses Vorbis in WEM container)
        self._convert_to_ogg(wav_path, ogg_path)

        # Create WEM (Wwise-wrapped OGG)
        self._create_wem(ogg_path, wem_path)

        # Create preview WEM (30 seconds from a good section)
        preview_start = self._find_preview_start(analysis['duration'], analysis['beats'])
        preview_ogg = self.temp_dir / f"{song_key}_preview.ogg"
        self._create_preview(wav_path, preview_ogg, preview_start)
        self._create_wem(preview_ogg, preview_wem_path)

        analysis['wem_path'] = wem_path
        analysis['preview_wem_path'] = preview_wem_path
        analysis['preview_start'] = preview_start
        return analysis

    def _convert_to_wav(self, input_path: Path, output_path: Path):
        """Convert any audio format to 44100Hz 16-bit stereo WAV."""
        cmd = [
            "ffmpeg", "-y", "-i", str(input_path),
            "-ar", "44100", "-ac", "2", "-sample_fmt", "s16",
            str(output_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg conversion failed: {result.stderr}")

    def _convert_to_ogg(self, wav_path: Path, ogg_path: Path):
        """Convert WAV to OGG Vorbis."""
        cmd = [
            "ffmpeg", "-y", "-i", str(wav_path),
            "-c:a", "libvorbis", "-q:a", "5",
            str(ogg_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"OGG encoding failed: {result.stderr}")

    def _create_preview(self, wav_path: Path, ogg_path: Path, start_time: float):
        """Create a 28-second preview starting at the given time."""
        cmd = [
            "ffmpeg", "-y", "-i", str(wav_path),
            "-ss", str(start_time), "-t", "28",
            "-af", "afade=t=in:st=0:d=2,afade=t=out:st=26:d=2",
            "-c:a", "libvorbis", "-q:a", "5",
            str(ogg_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"Preview creation failed: {result.stderr}")

    def _create_wem(self, ogg_path: Path, wem_path: Path):
        """
        Create a WEM file from OGG.
        Rocksmith uses Wwise-style wrapped Vorbis (WEM).
        For compatibility, we create a minimal WEM wrapper around the OGG data.
        This uses the "packed codebooks" approach that Rocksmith accepts.
        """
        # Read the OGG file
        ogg_data = ogg_path.read_bytes()

        # For Rocksmith 2014 on PC, WEM files are essentially OGG Vorbis
        # with a RIFF-like header. We'll create a compatible WEM.
        # The simplest approach: Rocksmith 2014 PC actually accepts raw OGG
        # in many community tools' implementations.
        wem_data = self._wrap_ogg_as_wem(ogg_data)
        wem_path.write_bytes(wem_data)

    def _wrap_ogg_as_wem(self, ogg_data: bytes) -> bytes:
        """
        Wrap OGG Vorbis data in a WEM container.
        WEM format for PC Rocksmith is a RIFF container with Vorbis data.
        """
        # Rocksmith 2014 PC uses WEM files that are RIFF-wrapped Vorbis
        # The format is: RIFF header + fmt chunk + data chunk
        # For compatibility, we use the approach from ww2ogg/revorb community tools

        data_size = len(ogg_data)
        # RIFF header
        riff_size = data_size + 36  # total - 8 bytes for RIFF header
        
        header = bytearray()
        # RIFF chunk
        header.extend(b'RIFF')
        header.extend(struct.pack('<I', riff_size))
        header.extend(b'WAVE')
        
        # fmt chunk (minimal for Vorbis)
        header.extend(b'fmt ')
        header.extend(struct.pack('<I', 24))  # chunk size
        header.extend(struct.pack('<H', 0xFFFF))  # format tag (Vorbis/custom)
        header.extend(struct.pack('<H', 2))  # channels
        header.extend(struct.pack('<I', 44100))  # sample rate
        header.extend(struct.pack('<I', 0))  # avg bytes/sec (not used)
        header.extend(struct.pack('<H', 0))  # block align
        header.extend(struct.pack('<H', 16))  # bits per sample
        header.extend(struct.pack('<H', 6))  # extra size
        header.extend(struct.pack('<H', 0))  # extra data
        header.extend(struct.pack('<I', 0))  # extra data
        
        # data chunk  
        header.extend(b'data')
        header.extend(struct.pack('<I', data_size))
        
        return bytes(header) + ogg_data

    def _analyze_audio(self, wav_path: Path) -> Dict[str, Any]:
        """Analyze audio for BPM, beats, onsets, and duration."""
        # Load audio
        y, sr = librosa.load(str(wav_path), sr=44100, mono=True)
        duration = librosa.get_duration(y=y, sr=sr)

        # BPM and beat detection
        tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
        # Handle librosa returning array for tempo
        if hasattr(tempo, '__len__'):
            bpm = float(tempo[0]) if len(tempo) > 0 else 120.0
        else:
            bpm = float(tempo)
        beat_times = librosa.frames_to_time(beat_frames, sr=sr).tolist()

        # Onset detection (note attack points)
        onset_frames = librosa.onset.onset_detect(y=y, sr=sr, units='frames')
        onset_times = librosa.frames_to_time(onset_frames, sr=sr).tolist()

        # Spectral analysis for note estimation
        # Use chroma features for pitch content
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
        
        # Get onset strength for dynamics
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)

        return {
            'duration': duration,
            'bpm': bpm,
            'beats': beat_times,
            'onsets': onset_times,
            'chroma': chroma,
            'onset_envelope': onset_env,
            'sample_rate': sr,
        }

    def _find_preview_start(self, duration: float, beats: list) -> float:
        """Find a good starting point for the preview (usually ~30% into the song)."""
        target = duration * 0.3
        if beats:
            # Snap to nearest beat
            closest = min(beats, key=lambda b: abs(b - target))
            return max(0.0, closest)
        return max(0.0, target)
