"""Cross-platform build of the native pieces without make/cmake (Windows PowerShell, Linux, macOS).

    python tools/build_native.py            # builds build/libastro_capi.(so|dylib|dll), physics_selftest, hal_selftest and runs both
    python tools/build_native.py --no-run

Needs one of: g++ (MinGW-w64 / MSYS2 / Linux), clang++, or MSVC `cl` in a Developer PowerShell.
"""
from __future__ import annotations

import argparse
import glob
import os
import platform
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
B = os.path.join(ROOT, "build")


def run(cmd, **kw):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT, **kw)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-run", action="store_true")
    a = ap.parse_args()
    os.makedirs(B, exist_ok=True)
    win = platform.system() == "Windows"
    exe = ".exe" if win else ""
    lib = "astro_capi.dll" if win else ("libastro_capi.dylib" if platform.system() == "Darwin" else "libastro_capi.so")
    phys = sorted(glob.glob(os.path.join(ROOT, "physics_orbital_engine", "src", "*.cpp")))
    inc = [f"-I{ROOT}/physics_orbital_engine/include", f"-I{ROOT}/bridges", f"-I{ROOT}/flight_hal/include"]
    sel = os.path.join(ROOT, "physics_orbital_engine", "tests", "selftest.cpp")
    hs = [os.path.join(ROOT, "flight_hal", "src", "simulated_hal.cpp"), os.path.join(ROOT, "flight_hal", "tests", "hal_selftest.cpp")]
    api = os.path.join(ROOT, "bridges", "cpp_api.cpp")
    cxx = next((c for c in ("g++", "clang++") if shutil.which(c)), None)
    if cxx:
        flags = ["-std=c++17", "-O2", "-Wall", "-Wextra"] + ([] if win else ["-fPIC"])
        run([cxx, *flags, *inc, "-shared", "-o", os.path.join(B, lib), api, *phys])
        run([cxx, *flags, *inc, "-o", os.path.join(B, "physics_selftest" + exe), sel, *phys])
        run([cxx, *flags, *inc, "-o", os.path.join(B, "hal_selftest" + exe), *hs])
    elif shutil.which("cl"):
        fl = ["/nologo", "/std:c++17", "/O2", "/EHsc", *[i.replace("-I", "/I") for i in inc]]
        run(["cl", *fl, "/LD", api, *phys, f"/Fe:{os.path.join(B, lib)}"])
        run(["cl", *fl, sel, *phys, f"/Fe:{os.path.join(B, 'physics_selftest.exe')}"])
        run(["cl", *fl, *hs, f"/Fe:{os.path.join(B, 'hal_selftest.exe')}"])
    else:
        print("No C++ compiler found (g++, clang++ or cl). Install MSYS2/MinGW-w64 (winget install MSYS2.MSYS2) or Visual Studio Build Tools.")
        return 2
    if not a.no_run:
        run([os.path.join(B, "physics_selftest" + exe)])
        run([os.path.join(B, "hal_selftest" + exe)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
