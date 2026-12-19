"""Import a heavy module on first use instead of at start-up.

pandas alone is ~0.4s of the web app's import time -- paid on every cold
start (Vercel) -- yet the web pages only need it for a few fallbacks. A module
that writes `pd = lazy_module('pandas')` keeps calling pd.read_sql_query(...)
as before; pandas loads the first time an attribute is used.
"""

import importlib


class _LazyModule:
    def __init__(self, name):
        self._name = name
        self._module = None

    def __getattr__(self, attr):
        if self._module is None:
            self._module = importlib.import_module(self._name)
        return getattr(self._module, attr)


def lazy_module(name):
    return _LazyModule(name)
