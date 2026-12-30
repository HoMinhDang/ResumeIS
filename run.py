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
    ask = commands.add_parser("ask", help="answer questions about the indexed resumes")
    ask.add_argument("--questions", required=True, type=Path, help="JSON Lines file with an id and a question per line")
    ask.add_argument("--output", required=True, type=Path, help="JSON Lines file for the answers")
    evaluate = commands.add_parser("eval", help="compute every metric from the labels")
    evaluate.add_argument("--labels", required=True, type=Path, help="folder with ie_gold.json and qa_gold.jsonl")
    evaluate.add_argument("--output", required=True, type=Path, help="JSON file for the metrics")
    evaluate.add_argument("--split", choices=["dev", "test"], help="score only this part of the labels (default: both)")
    args = parser.parse_args()

    if args.command == "ask":
        if not args.questions.is_file():
            parser.error(f"--questions is not a file: {args.questions}")
        from ris.ask import run

        return run(args.questions, args.output)
    if args.command == "eval":
        if not args.labels.is_dir():
            parser.error(f"--labels is not a folder: {args.labels}")
        from ris.evaluate import run

        return run(args.labels, args.output, args.split)
    if not args.input.is_dir():
        parser.error(f"--input is not a folder: {args.input}")
    if args.command == "extract":
        from ris.extract import run

        return run(args.input, args.output)
    from ris.index import build

    return build(args.input)


if __name__ == "__main__":
    sys.exit(main())
