"""Build the owner's portrait from the whole chat history, 40 messages at a time.

Normal use learns after every reply; run this once to catch up on older history.
It sends conversation text to the configured models (the same ones the app uses).
Back up first:  python scripts/backup_db.py
Usage:          python scripts/build_portrait.py [--max-batches 40]
"""
import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def main(max_batches):
    from app.memory.memory_manager import MemoryManager  # also applies schema migrations
    from app.memory import portrait
    db_path = MemoryManager().db_path
    for batch in range(1, max_batches + 1):
        if not await portrait.learn(db_path, 12345):
            print(f"Done after {batch - 1} batch(es): nothing new left, or a batch failed (see log).")
            return
        print(f"Batch {batch} learned.")
    print("Stopped at --max-batches; run again to continue.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-batches", type=int, default=40)
    asyncio.run(main(parser.parse_args().max_batches))
