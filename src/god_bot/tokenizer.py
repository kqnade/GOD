"""The one Janome tokenizer the bot shares, with its tables packed.

Janome keeps its connection-cost matrix and dictionary offsets as Python
lists of ints: about 2.5 million int objects that never change. Packing
them into typed arrays, and dropping the base64 source of the FST once it
has been decoded, cuts the tokenizer's resident memory by roughly 40%.
Each ``Tokenizer()`` also decodes its own copy of the FST, so every module
must use ``TOKENIZER`` instead of creating another one.
"""

from __future__ import annotations

import gc
import logging
import sys
from array import array

from janome.tokenizer import Tokenizer

LOGGER = logging.getLogger(__name__)


def _pack_connections() -> None:
    import janome.sysdic as sysdic
    from janome.sysdic import connections1, connections2

    # Janome's dictionaries all share this outer list, so replacing the
    # rows in place updates every reference to the matrix at once.
    connections = sysdic.connections
    for index, row in enumerate(connections):
        if isinstance(row, array):
            continue
        try:
            connections[index] = array("h", row)
        except OverflowError:
            connections[index] = array("i", row)
    for module in (connections1, connections2):
        if hasattr(module, "DATA"):
            del module.DATA


def _pack_entry_positions(tokenizer: Tokenizer) -> None:
    dictionary = tokenizer.sys_dic
    for store in (
        getattr(dictionary, "entries_compact", None),
        getattr(dictionary, "entries_extra", None),
    ):
        if not store:
            continue
        for _, index in store.values():
            positions = index["positions"]
            if not isinstance(positions, array):
                index["positions"] = array("I", positions)


def _drop_fst_source(tokenizer: Tokenizer) -> None:
    import janome.sysdic as sysdic
    import janome.tokenizer as janome_tokenizer
    from janome.sysdic import fst_data0, fst_data1

    decoded = tokenizer.matcher.dict_data

    def all_fstdata() -> list[bytes]:
        return decoded

    # Keep later ``Tokenizer()`` calls working without the base64 source.
    sysdic.all_fstdata = all_fstdata
    janome_tokenizer.all_fstdata = all_fstdata
    for module in (fst_data0, fst_data1):
        if hasattr(module, "DATA"):
            del module.DATA


def release_free_memory() -> None:
    """Hand heap pages freed during start-up back to the OS (glibc only)."""
    gc.collect()
    if not sys.platform.startswith("linux"):
        return
    try:
        import ctypes

        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


def compact_tokenizer(tokenizer: Tokenizer) -> bool:
    """Pack Janome's tables; return False if its internals have changed."""
    try:
        _pack_connections()
        _pack_entry_positions(tokenizer)
        _drop_fst_source(tokenizer)
    except Exception:
        # Every step leaves the tokenizer usable, so only the saving is lost.
        LOGGER.warning(
            "Could not compact Janome's tables; memory use will be higher",
            exc_info=True,
        )
        return False
    return True


TOKENIZER = Tokenizer()
compact_tokenizer(TOKENIZER)
release_free_memory()
