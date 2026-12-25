"""DWG -> DXF, using a converter installed separately.

LibreDWG (dwg2dxf, GPL-3) is run as its own program, not linked in.
The ODA File Converter is used when it is installed instead.
"""
import os
import shutil
import subprocess
from pathlib import Path
import ezdxf
from ezdxf import recover
from ezdxf.addons import odafc

TIMEOUT = 180
NEEDED = ("To read DWG, install LibreDWG (the dwg2dxf program) or the ODA File Converter, "
          "or export to DXF from your CAD program.")

def find_converter() -> tuple[str, str] | None:
    program = os.environ.get("FLOORLAB3D_DWG2DXF") or shutil.which("dwg2dxf")
    if program:
        return "LibreDWG", program
    if odafc.is_installed():
        return "ODA File Converter", ""
    return None

def _load(path):
    try:
        return ezdxf.readfile(path)
    except ezdxf.DXFError:
        return recover.readfile(path)[0]      # converters are not always tidy

def read_dwg(path: Path, workdir: Path):
    """(ezdxf document, warning text)"""
    found = find_converter()
    if not found:
        raise ValueError(NEEDED)
    name, program = found
    warning = (f"This DWG was converted with {name}. Conversion can lose or change objects: "
               "compare the result with your drawing.")
    failed = "This DWG could not be converted. Export it to DXF from your CAD program."
    try:
        if not program:
            return odafc.readfile(path), warning
        out = workdir / "converted.dxf"
        run = subprocess.run([program, "-y", "-o", str(out), str(path)],
                             capture_output=True, timeout=TIMEOUT, cwd=workdir)
        if not out.is_file() or not out.stat().st_size:
            raise ValueError(failed)
        if run.returncode:
            warning += " The converter reported errors, so parts may be missing."
        return _load(out), warning
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f"{failed} ({type(e).__name__})") from None
