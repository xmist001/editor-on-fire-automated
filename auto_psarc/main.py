"""
Auto PSARC - Automated Rocksmith 2014 .psarc file generator
Takes an MP3 file and generates a playable .psarc for Rocksmith 2014.

Pipeline:
  MP3 → Audio Analysis → XML Generation → SNG Compilation → PSARC Packaging

Requirements:
  - Python 3.9+
  - ffmpeg (must be in PATH)
  - pip install -r requirements.txt

Usage:
  python main.py input.mp3 --artist "Artist Name" --title "Song Title"
"""

import argparse
import os
import sys
import tempfile
import shutil
from pathlib import Path

from audio_processor import AudioProcessor
from chart_generator import ChartGenerator
from xml_generator import XMLGenerator
from sng_compiler import SNGCompiler
from manifest_generator import ManifestGenerator
from psarc_packer import PSARCPacker


def main():
    parser = argparse.ArgumentParser(
        description="Generate a Rocksmith 2014 .psarc from an MP3 file"
    )
    parser.add_argument("input_mp3", help="Path to the input MP3 file")
    parser.add_argument("--artist", default="Unknown Artist", help="Artist name")
    parser.add_argument("--title", default=None, help="Song title (defaults to filename)")
    parser.add_argument("--output", "-o", default=None, help="Output .psarc path")
    parser.add_argument("--arrangement", choices=["lead", "rhythm", "combo", "bass"],
                        default="lead", help="Arrangement type")
    parser.add_argument("--difficulty", type=float, default=0.5,
                        help="Note density 0.0-1.0 (default: 0.5)")
    parser.add_argument("--tuning", default="EStandard",
                        choices=["EStandard", "DropD", "Eb", "EbDropDb", "DStandard", "DropC"],
                        help="Guitar tuning")
    parser.add_argument("--album", default="", help="Album name")
    parser.add_argument("--year", type=int, default=2024, help="Song year")
    parser.add_argument("--keep-temp", action="store_true", help="Keep intermediate files")

    args = parser.parse_args()

    input_path = Path(args.input_mp3).resolve()
    if not input_path.exists():
        print(f"Error: File not found: {input_path}")
        sys.exit(1)

    if args.title is None:
        args.title = input_path.stem

    # Sanitize song key (internal identifier)
    song_key = sanitize_key(args.title)

    if args.output is None:
        args.output = str(input_path.parent / f"{song_key}_p.psarc")

    print(f"=== Auto PSARC Generator ===")
    print(f"Input:  {input_path}")
    print(f"Output: {args.output}")
    print(f"Artist: {args.artist}")
    print(f"Title:  {args.title}")
    print(f"Key:    {song_key}")
    print()

    # Create temp working directory
    temp_dir = Path(tempfile.mkdtemp(prefix="autopsarc_"))
    try:
        run_pipeline(input_path, args, song_key, temp_dir)
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        if not args.keep_temp:
            shutil.rmtree(temp_dir, ignore_errors=True)
        else:
            print(f"\nTemp files kept at: {temp_dir}")


def run_pipeline(input_path: Path, args, song_key: str, temp_dir: Path):
    # Step 1: Audio processing
    print("[1/6] Processing audio...")
    audio_proc = AudioProcessor(temp_dir)
    audio_info = audio_proc.process(input_path, song_key)
    print(f"       Duration: {audio_info['duration']:.1f}s, BPM: {audio_info['bpm']:.1f}")

    # Step 2: Generate chart from audio analysis
    print("[2/6] Generating chart...")
    chart_gen = ChartGenerator(
        bpm=audio_info['bpm'],
        duration=audio_info['duration'],
        beats=audio_info['beats'],
        onsets=audio_info['onsets'],
        density=args.difficulty,
        arrangement_type=args.arrangement,
        tuning=args.tuning,
    )
    chart_data = chart_gen.generate()
    print(f"       Generated {chart_data['note_count']} notes, "
          f"{len(chart_data['sections'])} sections")

    # Step 3: Generate Rocksmith XML
    print("[3/6] Generating Rocksmith XML...")
    xml_gen = XMLGenerator(
        song_key=song_key,
        artist=args.artist,
        title=args.title,
        album=args.album,
        year=args.year,
        arrangement_type=args.arrangement,
        tuning=args.tuning,
    )
    xml_path = temp_dir / f"{song_key}_{args.arrangement}.xml"
    xml_gen.write(chart_data, audio_info, xml_path)
    print(f"       Written: {xml_path.name}")

    # Step 4: Compile XML to SNG
    print("[4/6] Compiling SNG...")
    sng_compiler = SNGCompiler()
    sng_path = temp_dir / f"{song_key}_{args.arrangement}.sng"
    sng_compiler.compile(xml_path, sng_path, audio_info)
    print(f"       Written: {sng_path.name}")

    # Step 5: Generate manifests
    print("[5/6] Generating manifests...")
    manifest_gen = ManifestGenerator(
        song_key=song_key,
        artist=args.artist,
        title=args.title,
        album=args.album,
        year=args.year,
        arrangement_type=args.arrangement,
        tuning=args.tuning,
    )
    manifest_files = manifest_gen.generate(temp_dir, audio_info, chart_data)
    print(f"       Generated {len(manifest_files)} manifest files")

    # Step 6: Pack into PSARC
    print("[6/6] Packing PSARC...")
    packer = PSARCPacker(song_key=song_key, arrangement_type=args.arrangement)
    packer.pack(
        output_path=Path(args.output),
        sng_path=sng_path,
        audio_wem_path=audio_info['wem_path'],
        preview_wem_path=audio_info['preview_wem_path'],
        manifest_files=manifest_files,
        xml_path=xml_path,
        temp_dir=temp_dir,
    )
    print(f"\n=== Done! ===")
    print(f"Output: {args.output}")
    print(f"\nCopy this file to your Rocksmith 2014 dlc folder:")
    print(f"  (Steam)\\steamapps\\common\\Rocksmith2014\\dlc\\")


def sanitize_key(name: str) -> str:
    """Create a valid internal song key from a name."""
    key = "".join(c for c in name if c.isalnum())
    if not key:
        key = "autosong"
    # Ensure it starts with a letter
    if key[0].isdigit():
        key = "s" + key
    return key.lower()


if __name__ == "__main__":
    main()
