"""Smoke test for the native libraries the engine depends on.

Runs a tiny real operation in each library, not just an import, so a broken
PyInstaller bundle (missing shared library, data file or hidden import) fails
here rather than in the middle of a user's analysis. CI runs it against the
bundled binary via `dq-engine --self-check`.
"""

from collections.abc import Callable

from engine.modules.system.dtos import LibraryCheck


def _duckdb() -> str:
    import duckdb

    with duckdb.connect() as con:
        assert con.execute("select 41 + 1").fetchone() == (42,)
    return duckdb.__version__


def _polars() -> str:
    import polars as pl

    assert pl.DataFrame({"a": [1, 2, None]})["a"].null_count() == 1
    return pl.__version__


def _pyarrow() -> str:
    import pyarrow as pa
    import pyarrow.compute as pc

    assert pc.sum(pa.array([1, 2, 3])).as_py() == 6
    return str(pa.__version__)


def _rapidfuzz() -> str:
    import rapidfuzz
    from rapidfuzz.distance import JaroWinkler

    assert JaroWinkler.similarity("Dar es Salaam", "Dar-es-Salaam") > 0.8
    return rapidfuzz.__version__


def _sklearn() -> str:
    import numpy as np
    import sklearn
    from sklearn.ensemble import IsolationForest

    data = np.vstack([np.zeros((50, 1)), [[100.0]]])
    assert IsolationForest(random_state=0).fit_predict(data)[-1] == -1
    return str(sklearn.__version__)


def _sqlglot() -> str:
    import sqlglot

    assert "FETCH FIRST" in sqlglot.transpile("SELECT a FROM t LIMIT 5", read="postgres", write="oracle")[0]
    return str(getattr(sqlglot, "__version__", "unknown"))


def _sqlalchemy() -> str:
    import sqlalchemy

    with sqlalchemy.create_engine("sqlite://").connect() as conn:
        assert conn.execute(sqlalchemy.text("select 1")).scalar() == 1
    return sqlalchemy.__version__


def _oracledb() -> str:
    import oracledb

    assert oracledb.is_thin_mode()
    return oracledb.__version__


def _keyring() -> str:
    import keyring

    keyring.get_keyring()  # resolves the OS backend without touching secrets
    return keyring.__version__ if hasattr(keyring, "__version__") else "ok"


CHECKS: dict[str, Callable[[], str]] = {
    "duckdb": _duckdb,
    "polars": _polars,
    "pyarrow": _pyarrow,
    "rapidfuzz": _rapidfuzz,
    "scikit-learn": _sklearn,
    "sqlglot": _sqlglot,
    "sqlalchemy": _sqlalchemy,
    "oracledb": _oracledb,
    "keyring": _keyring,
}


def run_self_check() -> list[LibraryCheck]:
    results: list[LibraryCheck] = []
    for name, check in CHECKS.items():
        try:
            results.append(LibraryCheck(name=name, ok=True, version=check()))
        except Exception as exc:  # noqa: BLE001 - report every failure, don't stop at the first
            results.append(LibraryCheck(name=name, ok=False, error=f"{type(exc).__name__}: {exc}"))
    return results
