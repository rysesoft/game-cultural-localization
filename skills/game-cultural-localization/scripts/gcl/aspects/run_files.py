"""Atomic run records and process lifetime exclusion for a shared run directory."""

import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from gcl.domain.errors import L10nError
from gcl.domain.workflow import RUN_RECORD

__layer__ = "aspects"
__pattern__ = "Context Manager"
__owns__ = "exclusive access to active run artifacts and atomic run record publication"


@contextmanager
def run_access(folder: Path):
    # The OS releases the lock on crash. Keep its inode stable across transactions.
    with (folder / ".workflow.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise L10nError("another operation is using this workflow directory") from exc
        yield


def publish_record(folder: Path, record: dict, filename: str = RUN_RECORD) -> None:
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        except BaseException:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(folder / filename)
    finally:
        tmp.unlink(missing_ok=True)


def update_stages(folder: Path, run_id: str, stages: dict, evidence: dict, expected: dict | None = None) -> None:
    with run_access(folder):
        record = json.loads((folder / RUN_RECORD).read_text(encoding="utf-8"))
        if record.get("run_id") != run_id:
            raise L10nError("the run directory was reused before evidence could be attached")
        if any(record.get(k) != v for k, v in (expected or {}).items()):
            raise L10nError("the originating evidence changed before this result could be attached")
        record["stages"].update(stages)
        record.update(evidence)
        publish_record(folder, record)
