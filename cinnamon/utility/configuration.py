# Copyright (c) 2023-2026 Federico Ruggeri
# SPDX-License-Identifier: MIT
import sys
from itertools import islice

__all__ = ["batched"]


# Only one branch can run on a given interpreter, so neither can be covered.
if sys.version_info >= (3, 12):  # pragma: no cover
    from itertools import batched
else:  # pragma: no cover

    def batched(iterable, chunk_size):
        iterator = iter(iterable)
        return iter(lambda: tuple(islice(iterator, chunk_size)), tuple())
