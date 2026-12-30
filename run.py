"""Command line of the Resume Intelligence System."""
import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    extract = commands.add_parser("extract", help="write one JSON file per resume")
    extract.add_argument("--input", required=True, type=Path, help="folder with PDF, JPG or PNG resumes")
    extract.add_argument("--output", required=True, type=Path, help="folder for the JSON files")
    index = commands.add_parser("index", help="build the search index")
    index.add_argument("--input", required=True, type=Path, help="folder with resumes, extracted JSON files, or both")
    args = parser.parse_args()

    if not args.input.is_dir():
        parser.error(f"--input is not a folder: {args.input}")
    if args.command == "extract":
        from ris.extract import run

        return run(args.input, args.output)
    from ris.index import build

    return build(args.input)


if __name__ == "__main__":
    sys.exit(main())
