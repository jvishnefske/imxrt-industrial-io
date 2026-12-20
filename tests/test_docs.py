"""The generated documentation must match the design.

docs/rt1062-pinmap.md is produced by tools/pinmap_doc.py from design/rt1062_core.py and the
committed NXP data. A pin-map change that forgets `just pinmap` is a test failure, not a doc that
quietly lies about the board.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_pinmap_doc_is_up_to_date():
    r = subprocess.run(
        [sys.executable, str(ROOT / "tools/pinmap_doc.py"), "--check"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert r.returncode == 0, r.stderr or r.stdout


def test_pinmap_doc_publishes_every_section():
    text = (ROOT / "docs/rt1062-pinmap.md").read_text()
    for heading in (
        "Debug, console and boot",
        "Boot flash (FlexSPI A, QSPI NOR)",
        "microSD (USDHC1)",
        "Ethernet (ENET1, RMII, KSZ8081RNB)",
        "Field I/O and backplane",
        "Non-pad signals",
        "Rails",
        "Boot configuration",
        "What is reserved and why",
        "Spare pads",
        "Known gaps",
    ):
        assert f"## {heading}" in text, heading
