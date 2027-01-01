"""imx6/minimal/tools/kpy_geo.sh: the KiCad geometry python env carries numba.

Without numba the imx6 DDR3 router (route_ddr3.py) falls back to pure python and takes
130-450 s per rip-up round instead of 30-60 s for a full run (spike 4c26853).
The static check runs everywhere (CI has no nix store); the import check runs where the
wrapper's nix interpreter exists (`just check` on the dev host) and is skipped otherwise.
"""

import re
import subprocess
from pathlib import Path

import pytest

KPY_GEO = Path(__file__).resolve().parents[1] / "imx6" / "minimal" / "tools" / "kpy_geo.sh"
WRAPPER = KPY_GEO.read_text()


def _pythonpath():
    m = re.search(r"^export PYTHONPATH='([^']*)'", WRAPPER, re.M)
    assert m, "kpy_geo.sh must export a quoted PYTHONPATH"
    return m.group(1).split(":")


def _interpreter():
    m = re.search(r"^exec (\S+)", WRAPPER, re.M)
    assert m, "kpy_geo.sh must exec its interpreter"
    return Path(m.group(1))


@pytest.mark.parametrize("pkg", ["numba", "llvmlite", "numpy", "scipy", "shapely", "kicad-base"])
def test_kpy_geo_pythonpath_has(pkg):
    hits = [p for p in _pythonpath() if re.search(rf"-(python3\.\d+-)?{re.escape(pkg)}-\d", p)]
    assert len(hits) == 1, f"{pkg}: {hits}"


def test_kpy_geo_pythonpath_one_python_version():
    vers = {m.group(1) for p in _pythonpath() for m in [re.search(r"/lib/python(3\.\d+)/", p)] if m}
    exe = re.search(r"python(3\.\d+)$", _interpreter().name)
    assert exe, _interpreter()
    assert vers == {exe.group(1)}


@pytest.mark.skipif(not _interpreter().exists(), reason="kpy_geo.sh nix interpreter not in this store")
def test_kpy_geo_imports_numba():
    code = (
        "import numba, numpy as np\n"
        "@numba.njit(cache=False)\n"
        "def f(a):\n"
        "    s = 0.0\n"
        "    for x in a:\n"
        "        s += x\n"
        "    return s\n"
        "print(numba.__version__, f(np.arange(4.0)))\n"
    )
    r = subprocess.run([str(KPY_GEO), "-c", code], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.split()[-1] == "6.0", r.stdout
