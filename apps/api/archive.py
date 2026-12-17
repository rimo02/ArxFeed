"""Resume all-category harvesting without a Celery broker."""

import asyncio, time, shutil, argparse
from db import init
from ingestion import harvest, previous
from filelock import FileLock


def sync(start="", pages=0):
    init()
    with FileLock(".arxiv-harvester", timeout=0):
        failures = 0
        count = 0
        while not previous("oai:" + start).get("done") and (not pages or count < pages):
            if shutil.disk_usage(".").free < 12 * 1024**3:
                raise RuntimeError("Low free space, stopping import")
            try:
                asyncio.run(harvest(start))
                print(
                    "Metadata records processed:",
                    previous("oai:" + start)["total"],
                    flush=True,
                )
                count += 1
                failures = 0
            except Exception as exc:
                print(type(exc).__name__, str(exc)[:180], flush=True)
                failures += 1
                if failures >= 5:
                    raise
                time.sleep(30 * 2**failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="")
    parser.add_argument("--pages", type=int, default=0)
    args = parser.parse_args()
    sync(args.start, args.pages)
