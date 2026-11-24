"""Build the owner's portrait from the whole chat history, 40 messages at a time.

Normal use learns after every reply; run this once to catch up on older history.
It sends conversation text to the configured models (the same ones the app uses).
Back up first:  python scripts/backup_db.py
Usage:          python scripts/build_portrait.py [--max-batches 40] [--import FILE ...]
                --import merges documents about your life (e.g. a ChatGPT memory recap) after the history.
"""
import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def main(max_batches, documents):
    from app.memory.memory_manager import MemoryManager  # also applies schema migrations
    from app.memory import portrait
    db_path = MemoryManager().db_path
    for batch in range(1, max_batches + 1):
        if not await portrait.learn(db_path, 12345):
            print(f"History done after {batch - 1} batch(es): nothing new left, or a batch failed (see log).")
            break
        print(f"Batch {batch} learned.")
    else:
        print("Stopped at --max-batches; run again to continue the history.")
    for path in documents:
        text = Path(path).read_text(encoding="utf-8")
        result = await portrait.import_document(db_path, 12345, text, source=Path(path).name)
        print(f"Imported {path}: {sum(len(items) for items in result.values())} portrait entries now.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-batches", type=int, default=40)
    parser.add_argument("--import", dest="documents", nargs="*", default=[])
    args = parser.parse_args()
    asyncio.run(main(args.max_batches, args.documents))
