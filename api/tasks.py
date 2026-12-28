"""
api/tasks.py: runs slow work, such as asking Claude, while the screens stay usable.

A click that takes a few seconds or minutes starts a "task" here and gets an answer straight away. The screen
then asks once a second how far it is. The last result of each kind is kept until the app stops, so you can go to
another screen, or reload, and it is still there when you come back.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock

from ai.client import AIError
from career.files import FileProblem
from jobs.sources import SiteProblem

# Problems whose message is written for you to read. Anything else is a mistake in the code.
READABLE = (AIError, FileProblem, SiteProblem, ValueError)


@dataclass
class Task:
    kind: str                # such as "search" or "match". Only one of each kind runs at a time
    text: str                # what it is doing now
    running: bool = True
    done: float = 0          # a share from 0 to 1, for the progress bar
    result: object = None
    problem: str = ""

    def progress(self, done: float, text: str) -> None:
        self.done, self.text = done, text


_tasks: dict[str, Task] = {}
_helpers = ThreadPoolExecutor(max_workers=4)
_lock = Lock()


def start(kind: str, text: str, work) -> dict:
    """Start work(task) in the background. Whatever it returns becomes the task's result."""
    with _lock:
        if kind in _tasks and _tasks[kind].running:
            raise ValueError("That is still running. Wait until it has finished.")
        task = _tasks[kind] = Task(kind, text)

    def run() -> None:
        try:
            task.result = work(task)
        except READABLE as problem:
            task.problem = str(problem)
        except Exception:
            logging.exception("The task %s failed", kind)
            task.problem = "Something went wrong in the app. The black window shows the details."
        task.running = False      # last, so the result is there once the screen sees that it has finished

    _helpers.submit(run)
    return look(kind)


def look(kind: str) -> dict | None:
    """How a task is doing. The result is only sent once it is complete."""
    task = _tasks.get(kind)
    if task is None:
        return None
    return {"kind": kind, "text": task.text, "running": task.running, "done": task.done, "problem": task.problem,
            "result": None if task.running else task.result}


def look_at_all() -> dict[str, dict]:
    return {kind: look(kind) for kind in list(_tasks)}


def forget(kind: str) -> None:
    """Drop a finished result you no longer need."""
    with _lock:
        if kind in _tasks and not _tasks[kind].running:
            del _tasks[kind]
