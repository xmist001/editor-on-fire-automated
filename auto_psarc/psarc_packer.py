"""
PSARC Packer - Creates PlayStation Archive (.psarc) files for Rocksmith 2014.

The PSARC format:
  - Header (32 bytes)
  - Table of Contents (TOC entries)
  - Block size table
  - File data (zlib compressed blocks)
"""

import struct
import zlib
import hashlib
from pathlib import Path
from typing import Dict, List, Tuple, BinaryIO
from io import BytesIO


# PSARC constants
PSARC_MAGIC = b'PSAR'
PSARC_VERSION_MAJOR = 1
PSARC_VERSION_MINOR = 4
PSARC_COMPRESSION_ZLIB = b'zlib'
PSARC_BLOCK_SIZE = 65536  # 64KB blocks


class PSARCPacker:
    def __init__(self, song_key: str, arrangement_type: str):
        self.song_key = song_key
        self.arrangement_type = arrangement_type

    def pack(self, output_path: Path, sng_path: Path, audio_wem_path: Path,
             preview_wem_path: Path, manifest_files: Dict[str, Path],
             xml_path: Path, temp_dir: Path):
        """Pack all files into a PSARC archive."""
        # Collect all files with their internal paths
        entries = self._collect_entries(
            sng_path, audio_wem_path, preview_wem_path,
            manifest_files, xml_path, temp_dir
        )

        # Create the PSARC
        self._write_psarc(output_path, entries)

    def _collect_entries(self, sng_path: Path, audio_wem_path: Path,
                         preview_wem_path: Path, manifest_files: Dict[str, Path],
                         xml_path: Path, temp_dir: Path) -> List[Tuple[str, bytes]]:
        """Collect all file entries for the archive."""
        entries = []

        # SNG file (compiled arrangement)
        sng_internal = f"songs/bin/generic/{self.song_key}_{self.arrangement_type}.sng"
        entries.append((sng_internal, sng_path.read_bytes()))

        # Audio WEM
        audio_internal = f"audio/windows/{self.song_key}.wem"
        entries.append((audio_internal, audio_wem_path.read_bytes()))

        # Preview WEM
        preview_internal = f"audio/windows/{self.song_key}_preview.wem"
        entries.append((preview_internal, preview_wem_path.read_bytes()))

        # XML arrangement (for toolkit compatibility)
        xml_internal = f"songs/arr/{self.song_key}_{self.arrangement_type}.xml"
        entries.append((xml_internal, xml_path.read_bytes()))

        # Manifest files (JSON, HSAN, appid, toolkit.version, showlights, flat)
        for internal_path, file_path in manifest_files.items():
            data = file_path.read_bytes()
            entries.append((internal_path, data))

        # Create a minimal album art DDS (256x256 placeholder)
        dds_data = self._create_placeholder_dds(256)
        entries.append((f"gfxassets/album_art/album_{self.song_key}_256.dds", dds_data))
        dds_data_128 = self._create_placeholder_dds(128)
        entries.append((f"gfxassets/album_art/album_{self.song_key}_128.dds", dds_data_128))
        dds_data_64 = self._create_placeholder_dds(64)
        entries.append((f"gfxassets/album_art/album_{self.song_key}_64.dds", dds_data_64))

        return entries

    def _write_psarc(self, output_path: Path, entries: List[Tuple[str, bytes]]):
        """Write the PSARC archive file."""
        # The first entry in a PSARC is always the manifest (list of file paths)
        # It has an empty path name
        manifest_text = "\n".join(path for path, _ in entries) + "\n"
        manifest_data = manifest_text.encode('utf-8')

        # Prepend manifest as entry 0
        all_entries = [("", manifest_data)] + entries

        # Compress all file data into blocks
        compressed_blocks = []  # List of (entry_idx, blocks_for_entry)
        block_sizes = []  # All block sizes in order

        for entry_idx, (path, data) in enumerate(all_entries):
            entry_blocks = self._compress_data(data)
            compressed_blocks.append(entry_blocks)
            for block in entry_blocks:
                block_sizes.append(len(block))

        # Calculate TOC
        num_entries = len(all_entries)
        toc_entry_size = 30  # Each TOC entry is 30 bytes

        # Calculate total block sizes table length
        # Block size entries: 2 bytes each if block_size <= 65535, else 3 or 4
        # For 64KB blocks, compressed sizes fit in 2 bytes
        block_size_entry_len = 2  # For 64KB block size, 2 bytes suffices

        total_blocks = sum(len(blocks) for blocks in compressed_blocks)
        block_table_size = total_blocks * block_size_entry_len

        # Header: 32 bytes
        # TOC: num_entries * 30 bytes
        # Block sizes: total_blocks * 2 bytes
        header_size = 32
        toc_size = num_entries * toc_entry_size
        data_offset = header_size + toc_size + block_table_size

        # Build output
        with open(str(output_path), 'wb') as f:
            # Write header
            self._write_header(f, num_entries, toc_size, block_table_size, data_offset)

            # Calculate file data offsets
            current_data_offset = data_offset
            block_index = 0

            # Write TOC entries
            for entry_idx, (path, data) in enumerate(all_entries):
                entry_blocks = compressed_blocks[entry_idx]
                num_blocks_for_entry = len(entry_blocks)

                # MD5 of the path (used for lookup)
                if path:
                    path_md5 = hashlib.md5(path.encode('utf-8')).digest()
                else:
                    path_md5 = b'\x00' * 16

                # Write TOC entry
                # Format: 16 bytes MD5, 4 bytes zIndex (block index),
                #          5 bytes uncompressed size (40-bit), 5 bytes offset (40-bit)
                f.write(path_md5)
                f.write(struct.pack('>I', block_index))
                # 40-bit (5 byte) uncompressed length
                uncompressed_size = len(data)
                f.write(self._pack_40bit(uncompressed_size))
                # 40-bit (5 byte) offset to first block of this entry's data
                f.write(self._pack_40bit(current_data_offset))

                # Advance
                for block in entry_blocks:
                    current_data_offset += len(block)
                block_index += num_blocks_for_entry

            # Write block size table
            for entry_blocks in compressed_blocks:
                for block in entry_blocks:
                    # If block is same size as original (stored uncompressed), write 0
                    # Otherwise write the compressed size
                    f.write(struct.pack('>H', len(block)))

            # Write file data (compressed blocks)
            for entry_blocks in compressed_blocks:
                for block in entry_blocks:
                    f.write(block)

    def _write_header(self, f: BinaryIO, num_entries: int, toc_size: int,
                      block_table_size: int, archive_flags: int):
        """Write the 32-byte PSARC header."""
        f.write(PSARC_MAGIC)  # 4 bytes: magic
        f.write(struct.pack('>H', PSARC_VERSION_MAJOR))  # 2 bytes: version major
        f.write(struct.pack('>H', PSARC_VERSION_MINOR))  # 2 bytes: version minor
        f.write(PSARC_COMPRESSION_ZLIB)  # 4 bytes: compression type
        # Total TOC size (header + entries + block table)
        total_toc_size = 32 + num_entries * 30 + block_table_size
        f.write(struct.pack('>I', total_toc_size))  # 4 bytes: total header size
        f.write(struct.pack('>I', num_entries))  # 4 bytes: TOC entry count
        f.write(struct.pack('>I', PSARC_BLOCK_SIZE))  # 4 bytes: block size
        f.write(struct.pack('>I', 4))  # 4 bytes: archive flags (4 = relative paths)
        f.write(b'\x00' * 4)  # 4 bytes: padding

    def _compress_data(self, data: bytes) -> List[bytes]:
        """Compress data into blocks."""
        blocks = []
        offset = 0

        while offset < len(data):
            block_data = data[offset:offset + PSARC_BLOCK_SIZE]
            compressed = zlib.compress(block_data, 9)

            # Only use compressed version if it's actually smaller
            if len(compressed) < len(block_data):
                blocks.append(compressed)
            else:
                blocks.append(block_data)

            offset += PSARC_BLOCK_SIZE

        # Handle empty files
        if not blocks:
            blocks.append(b'')

        return blocks

    def _pack_40bit(self, value: int) -> bytes:
        """Pack an integer as a 40-bit (5 byte) big-endian value."""
        return struct.pack('>Q', value)[3:]  # Take last 5 bytes of 8-byte big-endian

    def _create_placeholder_dds(self, size: int) -> bytes:
        """Create a minimal DDS texture file (solid dark color)."""
        # DDS header
        header = bytearray(128)

        # Magic
        header[0:4] = b'DDS '

        # DDS_HEADER size
        struct.pack_into('<I', header, 4, 124)

        # Flags: CAPS | HEIGHT | WIDTH | PIXELFORMAT | MIPMAPCOUNT | LINEARSIZE
        struct.pack_into('<I', header, 8, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000)

        # Height
        struct.pack_into('<I', header, 12, size)
        # Width
        struct.pack_into('<I', header, 16, size)
        # Pitch/linear size
        struct.pack_into('<I', header, 20, size * size)  # Approximate

        # Mipmap count
        struct.pack_into('<I', header, 28, 1)

        # Pixel format (offset 76)
        # Size of pixel format structure
        struct.pack_into('<I', header, 76, 32)
        # Flags: FOURCC
        struct.pack_into('<I', header, 80, 0x4)
        # FourCC: DXT1
        header[84:88] = b'DXT1'

        # Caps
        struct.pack_into('<I', header, 108, 0x1000)  # TEXTURE

        # DXT1 data: 8 bytes per 4x4 block
        num_blocks = (size // 4) * (size // 4)
        # Each block is 8 bytes: 2 bytes color0, 2 bytes color1, 4 bytes lookup
        # Use a dark blue color
        block = struct.pack('<HH', 0x0011, 0x0011) + b'\x00\x00\x00\x00'
        pixel_data = block * num_blocks

        return bytes(header) + pixel_data
