import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from quantive.log import run_logger
from quantive.models import ClassificationRow, RunRecord, StepStatus, Todo


def default_todos() -> list[Todo]:
    """The same list the manager walks."""
    from quantive.manager import tasks_as_todos

    return tasks_as_todos()


class Run:
    def __init__(self, output_dir: Path, tickers: list[str]) -> None:
        self.output_dir = output_dir
        self.record = RunRecord(
            id=uuid4().hex[:12],
            created_at=datetime.now(timezone.utc),
            status=StepStatus.in_progress,
            tickers=list(tickers),
            todos=default_todos(),
        )
        self._write_lock = threading.Lock()
        self.log = run_logger(output_dir / "logs", self.record.id)
        self.log.info("started tickers=%s", ",".join(tickers) or "-")

    def start(self, todo_id: str) -> None:
        todo = self._todo(todo_id)
        todo.status = StepStatus.in_progress
        self.log.info("todo=%s status=in_progress title=%s", todo.id, todo.title)
        self.save()

    def note(self, detail: str) -> None:
        """Say what the current step is doing. This is a status, not a verdict."""
        for todo in self.record.todos:
            if todo.status == StepStatus.in_progress:
                todo.detail = detail
                self.log.info("todo=%s note=%s", todo.id, detail)
                self.save()
                return

    def complete(self, todo_id: str, detail: str | None = None) -> None:
        todo = self._todo(todo_id)
        todo.status = StepStatus.completed
        if detail:
            todo.detail = detail
        self.log.info("todo=%s status=completed detail=%s", todo.id, detail or "-")
        self.save()

    def fail(self, todo_id: str, detail: str) -> None:
        todo = self._todo(todo_id)
        todo.status = StepStatus.failed
        todo.detail = detail
        self.record.status = StepStatus.failed
        self.log.error("todo=%s status=failed detail=%s", todo.id, detail)
        self.save()

    def add_rows(self, rows: list[ClassificationRow]) -> None:
        self.record.rows = rows

    def finish(self) -> RunRecord:
        with self._write_lock:
            if self.record.status != StepStatus.failed:
                self.record.status = StepStatus.completed
            self._write(copy=True)
        self.log.info("finished status=%s rows=%s", self.record.status.value, len(self.record.rows))
        return self.record

    def save(self) -> RunRecord:
        """Write the file the page polls. The database copy waits for finish."""
        with self._write_lock:
            self._write(copy=False)
        return self.record

    def _write(self, *, copy: bool) -> None:
        path = self.output_dir / "runs" / f"{self.record.id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads(self.record.model_dump_json())
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        _replace(temporary, path)
        if not copy:
            return
        from quantive.db import copy_saved

        copy_saved("run", self.record.id, path, payload, self.output_dir)

    def _todo(self, todo_id: str) -> Todo:
        for todo in self.record.todos:
            if todo.id == todo_id:
                return todo
        raise KeyError(todo_id)


def _replace(temporary: Path, path: Path) -> None:
    """Replace the run file. A reader on Windows can hold it for a moment."""
    for attempt in range(5):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05)
