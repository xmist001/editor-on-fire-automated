# Auto PSARC - Automated Rocksmith 2014 CDLC Generator

Generates a playable `.psarc` file from just an MP3.  
No manual charting required - notes are auto-generated from audio analysis.

## Quick Start

```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Make sure ffmpeg is in your PATH
# Download from: https://ffmpeg.org/download.html

# 3. Run it
python main.py "path/to/song.mp3" --artist "Band Name" --title "Song Title"
```

Or on Windows, just drag an MP3 onto `run.bat`.

## What It Does

1. **Audio Analysis** - Detects BPM, beats, and note onsets using librosa
2. **Chart Generation** - Creates rhythmically-aware guitar notes from the audio
3. **XML Generation** - Produces valid Rocksmith 2014 arrangement XML
4. **SNG Compilation** - Compiles to Rocksmith's binary format
5. **PSARC Packaging** - Packs everything into a ready-to-play archive

## Options

```
python main.py input.mp3 [options]

Required:
  input_mp3              Path to MP3 file

Options:
  --artist ARTIST        Artist name (default: Unknown Artist)
  --title TITLE          Song title (default: filename)
  --output, -o PATH      Output .psarc path (default: <title>_p.psarc)
  --arrangement TYPE     lead, rhythm, combo, or bass (default: lead)
  --difficulty FLOAT     Note density 0.0-1.0 (default: 0.5)
  --tuning TUNING        EStandard, DropD, Eb, EbDropDb, DStandard, DropC
  --album ALBUM          Album name
  --year YEAR            Song year
  --keep-temp            Keep intermediate files for debugging
```

## Examples

```bash
# Simple - just provide the MP3
python main.py mysong.mp3

# Full metadata
python main.py mysong.mp3 --artist "Metallica" --title "Enter Sandman" --album "Black Album" --year 1991

# Bass arrangement with high note density
python main.py mysong.mp3 --arrangement bass --difficulty 0.8

# Drop D tuning, rhythm arrangement
python main.py mysong.mp3 --tuning DropD --arrangement rhythm
```

## Installation

### Requirements
- Python 3.9+
- ffmpeg (for audio conversion)

### Install Steps

```bash
# Install ffmpeg (Windows - using winget)
winget install ffmpeg

# Or download manually from https://ffmpeg.org/download.html
# and add to PATH

# Install Python packages
pip install -r requirements.txt
```

## Output

The generated `.psarc` file goes into:
```
<Steam>\steamapps\common\Rocksmith2014\dlc\
```

Launch Rocksmith 2014 and the song will appear in your song list.

## How It Works

### Audio Analysis (librosa)
- Beat tracking for rhythmic alignment
- Onset detection for note placement
- Tempo estimation for BPM

### Chart Generation
- Notes are placed at musically relevant times (beat positions, onsets)
- Fret positions follow pentatonic patterns for playability
- String selection uses proximity-based movement
- Density parameter controls how many notes are generated
- Techniques (hammer-ons, pull-offs) are added where musically appropriate

### Limitations
- Generated charts are **auto-generated** - they won't match the actual song notes
- The charts are designed to be **playable and rhythmically fun** rather than accurate
- For accurate transcriptions, use EOF with manual charting
- Audio quality affects BPM/onset detection accuracy

## Architecture

```
main.py              - Entry point & pipeline orchestrator
audio_processor.py   - MP3→WAV→OGG→WEM, audio analysis
chart_generator.py   - Auto-generates notes from audio features
xml_generator.py     - Creates Rocksmith 2014 XML arrangement
sng_compiler.py      - Compiles XML to SNG binary format
manifest_generator.py - Creates manifest JSON, HSAN, metadata
psarc_packer.py      - Packs everything into PSARC archive
```

## Troubleshooting

**"ffmpeg not found"** - Install ffmpeg and add it to your system PATH.

**"No module named librosa"** - Run `pip install -r requirements.txt`

**Song doesn't appear in Rocksmith** - Make sure the .psarc file is in the `dlc/` folder and the filename ends with `_p.psarc`.

**Rocksmith crashes on song** - Try `--keep-temp` and check the generated XML is valid. Open an issue with the temp files.
