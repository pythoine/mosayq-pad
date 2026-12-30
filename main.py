#!/usr/bin/env python3
"""Canonical portable and freezer entry point."""
import argparse
from pathlib import Path
from mosayq_pad import APP_NAME, VERSION

def main():
    parser = argparse.ArgumentParser(description="Mosayq Pad — offline colour-organised notes")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    parser.add_argument("--data-dir", type=Path, default=None)
    operations=parser.add_mutually_exclusive_group()
    operations.add_argument("--convert-schema6", type=Path, metavar="SOURCE",
                            help="Convert a complete all-unprotected schema-6 source into a new --data-dir.")
    operations.add_argument("--recover-backup", type=Path, metavar="JSON",
                        help="Recover a validated backup to a new --data-dir, without altering existing data.")
    args = parser.parse_args()
    from mosayq_pad.storage import default_data_dir, recover_to_new_dir
    if args.convert_schema6:
        if args.data_dir is None:
            parser.error("--convert-schema6 requires an unused --data-dir")
        from mosayq_pad.legacy_conversion import convert, ConversionError
        try:
            count=convert(args.convert_schema6,args.data_dir)
        except ConversionError as exc:
            parser.exit(1,f"{exc}\n")
        print(f"Validated and converted {count} notes to {args.data_dir}. Original retained.")
        return 0
    if args.recover_backup:
        if args.data_dir is None:
            parser.error("--recover-backup requires an unused --data-dir")
        try:
            count = recover_to_new_dir(args.recover_backup, args.data_dir)
        except Exception as exc:
            parser.exit(1, f"Recovery refused: {exc}\n")
        print(f"Recovered {count} notes to {args.data_dir}")
        return 0
    try:
        from mosayq_pad.app import run
    except ImportError as exc:
        parser.exit(1, f"Cannot load the GUI: {exc}\nInstall PyQt6 (preferred) or PyQt5.\n")
    return run(args.data_dir or default_data_dir(), migrate_default=args.data_dir is None)

if __name__ == "__main__":
    raise SystemExit(main())
