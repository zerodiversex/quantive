import json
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
        self.log = run_logger(output_dir / "logs", self.record.id)
        self.log.info("started tickers=%s", ",".join(tickers) or "-")

    def start(self, todo_id: str) -> None:
        todo = self._todo(todo_id)
        todo.status = StepStatus.in_progress
        self.log.info("todo=%s status=in_progress title=%s", todo.id, todo.title)

    def complete(self, todo_id: str, detail: str | None = None) -> None:
        todo = self._todo(todo_id)
        todo.status = StepStatus.completed
        if detail:
            todo.detail = detail
        self.log.info("todo=%s status=completed detail=%s", todo.id, detail or "-")

    def fail(self, todo_id: str, detail: str) -> None:
        todo = self._todo(todo_id)
        todo.status = StepStatus.failed
        todo.detail = detail
        self.record.status = StepStatus.failed
        self.log.error("todo=%s status=failed detail=%s", todo.id, detail)

    def add_rows(self, rows: list[ClassificationRow]) -> None:
        self.record.rows = rows

    def finish(self) -> RunRecord:
        if self.record.status != StepStatus.failed:
            self.record.status = StepStatus.completed
        self._write()
        self.log.info("finished status=%s rows=%s", self.record.status.value, len(self.record.rows))
        return self.record

    def save(self) -> RunRecord:
        self._write()
        return self.record

    def _write(self) -> None:
        path = self.output_dir / "runs" / f"{self.record.id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads(self.record.model_dump_json())
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        from quantive.db import copy_saved

        copy_saved("run", self.record.id, path, payload, self.output_dir)

    def _todo(self, todo_id: str) -> Todo:
        for todo in self.record.todos:
            if todo.id == todo_id:
                return todo
        raise KeyError(todo_id)
