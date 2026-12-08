# MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
# Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
# Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""
Reading execution results files.

A completed execution's results file never changes once written. Its row count
is kept on the execution itself (``ExperimentExecution.row_count``), so lists
never open these files; the pages that do need a file's rows share a small cache
of parsed files, keyed by the file's identity on disk.
"""

import json
import logging
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from tables import ExperimentExecution
from workspace_files import confine, results_dir

logger = logging.getLogger(__name__)

# Parsed results files kept in memory. A file takes several times its size on disk
# once parsed, and some weigh tens of megabytes: the cache is bounded both by a
# number of files and by the total size on disk of the files it holds. A file
# bigger than that budget is parsed for its request and not kept.
PARSED_CACHE_SIZE = 32
PARSED_CACHE_BYTES = 64 * 1024 * 1024


def results_path(execution: ExperimentExecution) -> Path | None:
    """
    Absolute path of an execution's results file, or None when it has none.

    The stored path is relative to the results folder of the execution's own
    workspace. Anything that resolves outside that folder is refused.
    """
    if not execution.results_file_path:
        return None
    try:
        return confine(results_dir(execution.workspace_id), execution.results_file_path)
    except ValueError:
        logger.warning(
            "Ignoring results path outside the results folder: %s",
            execution.results_file_path,
        )
        return None


class _ParsedFiles:
    """
    The last few JSON files parsed, by (path, mtime_ns, size).

    A file rewritten in place gets another key, so a stale parse is never served;
    the least recently used one falls out once the cache is full. Endpoints run in
    a thread pool, hence the lock.
    """

    def __init__(self, size: int, max_bytes: int = PARSED_CACHE_BYTES) -> None:
        self.size = size
        self.max_bytes = max_bytes
        self._bytes = 0
        self._files: OrderedDict[tuple[str, int, int], Any] = OrderedDict()
        self._lock = threading.Lock()

    def load(self, path: Path) -> Any:
        """The parsed content of `path`. Raises OSError or ValueError like json.load."""
        stat = path.stat()
        key = (str(path), stat.st_mtime_ns, stat.st_size)
        with self._lock:
            if key in self._files:
                self._files.move_to_end(key)
                return self._files[key]
        # Parsed outside the lock: two requests may parse the same file at once,
        # which is cheaper than making every other file wait
        with open(path) as f:
            data = json.load(f)
        if stat.st_size > self.max_bytes:
            return data
        with self._lock:
            if key not in self._files:
                self._bytes += stat.st_size
            self._files[key] = data
            self._files.move_to_end(key)
            while len(self._files) > self.size or self._bytes > self.max_bytes:
                (_, _, dropped_size), _ = self._files.popitem(last=False)
                self._bytes -= dropped_size
        return data

    def clear(self) -> None:
        with self._lock:
            self._files.clear()
            self._bytes = 0


_parsed_files = _ParsedFiles(PARSED_CACHE_SIZE)


def load_results(execution: ExperimentExecution) -> dict | None:
    """
    The parsed results file of an execution, or None while it has none.

    The result is shared with every other caller through the cache: read it,
    never change it (copy what has to change).
    """
    path = results_path(execution)
    if path is None or not path.exists():
        return None
    return _parsed_files.load(path)

