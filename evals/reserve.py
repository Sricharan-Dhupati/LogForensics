"""Select fixed BGL windows without reading labels for sampling."""

from pathlib import Path
from zipfile import ZipFile

ROOT = Path("outputs")
FIRST = [50000 + i * 200000 for i in range(24)]


STARTS = [20000 + i * 100000 for i in range(47)]


def reserve(starts):
    seen = {line.partition(b" ")[2] for line in (ROOT / "loghub/BGL.log").read_bytes().splitlines()}
    for start in FIRST if starts == STARTS else []:
        seen.update(
            line.partition(b" ")[2]
            for line in (ROOT / f"window{start}.log").read_bytes().splitlines()
        )
    with ZipFile(ROOT / "BGL.zip") as archive:
        (name,) = [n for n in archive.namelist() if n.endswith("BGL.log")]
        with archive.open(name) as stream:
            records = enumerate(stream)
            for start in starts:
                batch = []
                for i, line in records:
                    if i < start:
                        continue
                    line = line.rstrip(b"\r\n")
                    key = line.partition(b" ")[2]
                    if key in seen:
                        continue
                    seen.add(key)
                    batch.append(line)
                    if len(batch) == 2000:
                        break
                assert len(batch) == 2000 and i < start + 30000
                (ROOT / f"window{start}.log").write_bytes(b"\n".join(batch) + b"\n")


if __name__ == "__main__":
    reserve(FIRST)
    reserve(STARTS)
