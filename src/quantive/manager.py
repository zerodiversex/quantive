"""Walk the run's todo list in order. A task without a worker stays pending."""

from collections.abc import Callable
from dataclasses import dataclass

from quantive.data.provider import AsOfNotSupported
from quantive.models import Todo

WAITING = "Waiting. Not part of this run."


class StopRun(Exception):
    """The current task failed on purpose and the walk should stop."""


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    waiting: str | None = None


# Each task has a worker. The walk does not skip one because it is "later".
TASKS: tuple[Task, ...] = (
    Task("resolve", "Resolve the ticker list"),
    Task("load", "Load current statements"),
    Task("normalize", "Normalize the statements"),
    Task("gate", "Validate data quality"),
    Task("research", "Read the annual report"),
    Task("classify", "Classify each listing"),
    Task("score", "Score each category"),
    Task("story", "Write the two-minute story"),
    Task("review", "Review the scores"),
    Task("report", "Write the research report"),
    Task("save", "Save the label table"),
    Task("screen", "Rank a screen from the scores"),
    Task("decide", "Record the fund decision"),
    Task("book", "Allocate the book"),
    Task("backtest", "Backtest the rules on point-in-time data"),
)


def tasks_as_todos() -> list[Todo]:
    return [Todo(id=task.id, title=task.title, detail=task.waiting) for task in TASKS]


def manage(run, workers: dict[str, Callable[[], str | None]]) -> None:
    """Run each worker in list order. A waiting task is not called.

    A worker exception fails that todo and stops the walk. A past as_of is
    saved and raised again so the API can reject it.
    """
    for task in TASKS:
        if task.waiting:
            continue
        worker = workers.get(task.id)
        if worker is None:
            run.fail(task.id, "No worker is registered.")
            return
        run.start(task.id)
        try:
            detail = worker()
        except StopRun as exc:
            run.fail(task.id, str(exc))
            return
        except AsOfNotSupported as exc:
            run.fail(task.id, str(exc))
            run.save()
            raise
        except Exception as exc:
            run.fail(task.id, str(exc))
            return
        run.complete(task.id, detail)
