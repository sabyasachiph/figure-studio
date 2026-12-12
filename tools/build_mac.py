"""Build the Figure Studio macOS .app bundle and an exFAT-safe (symlink-free) copy.

Usage:
    /Volumes/PyEnv/figstudio-venv/bin/python tools/build_mac.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "packaging" / "mac" / "FigureStudio.spec"
BUILD_ROOT = Path("/Volumes/PyEnv/tmp/figstudio-build")
WORK_DIR = BUILD_ROOT / "work"
SPEC_DIST_DIR = BUILD_ROOT / "dist-mac"  # APFS: the normal bundle has symlinks, exFAT cannot hold them
EXFAT_DIST_DIR = ROOT / "dist" / "mac-exfat"
APP_NAME = "Figure Studio.app"


def dir_size_bytes(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path, followlinks=False):
        root_path = Path(root)
        for name in files:
            p = root_path / name
            if not p.is_symlink():
                total += p.stat().st_size
    return total


def format_size(num_bytes: int) -> str:
    return f"{num_bytes / (1024 * 1024):.1f} MB ({num_bytes:,} bytes)"


def count_symlinks(path: Path) -> int:
    count = 0
    for root, dirs, files in os.walk(path, followlinks=False):
        root_path = Path(root)
        for name in [*dirs, *files]:
            if (root_path / name).is_symlink():
                count += 1
    return count


def make_exfat_copy(mac_app: Path, exfat_app: Path) -> None:
    """Create a symlink-free copy suitable for exFAT and re-sign it ad-hoc."""
    shutil.copytree(mac_app, exfat_app, symlinks=False)

    fw_dir = exfat_app / "Contents" / "Frameworks"

    # PyInstaller uses symlinks for dot-named dirs inside Contents/Frameworks because Apple's
    # codesign rejects non-.framework directories with dots in their names. Once dereferenced:
    # 1. Move stdlib C-extension .so files from python3.x/lib-dynload into Contents/Frameworks
    #    (which is sys._MEIPASS, already on sys.path) and remove python3.x / python3__dot__x.
    for py_dot in fw_dir.glob("python3__dot__*"):
        dynload = py_dot / "lib-dynload"
        if dynload.is_dir():
            for so in dynload.glob("*.so"):
                shutil.copy2(so, fw_dir / so.name)
        shutil.rmtree(py_dot)
    for py_ver in fw_dir.glob("python3.*"):
        if py_ver.is_dir():
            shutil.rmtree(py_ver)

    # 2. Remove dereferenced *.dist-info and PIL/.dylibs duplicates inside Contents/Frameworks
    #    (PIL extensions load their dylibs from @loader_path/.. = Contents/Frameworks).
    for dist_info in fw_dir.glob("*.dist-info"):
        if dist_info.is_dir():
            shutil.rmtree(dist_info)
    pil_dylibs = fw_dir / "PIL" / ".dylibs"
    if pil_dylibs.is_dir():
        shutil.rmtree(pil_dylibs)

    # 3. Flatten .framework bundles so they don't mix Versions/ with top-level Resources/binary.
    for fw in exfat_app.rglob("*.framework"):
        versions = fw / "Versions"
        if versions.is_dir():
            shutil.rmtree(versions)

    remaining_symlinks = count_symlinks(exfat_app)
    if remaining_symlinks:
        raise RuntimeError(f"exFAT copy still contains {remaining_symlinks} symlinks")

    subprocess.run(["codesign", "--force", "--deep", "-s", "-", str(exfat_app)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(exfat_app)], check=True)
    # On exFAT, macOS stores extended attributes (codesign seals of data files) as hidden "._name" files.
    # matplotlib reads every *.mplstyle, including "._x.mplstyle", and crashes; remove them all.
    # (The executables keep their embedded signatures; only the strict seal check of data files is lost.)
    removed = 0
    for junk in exfat_app.rglob("._*"):
        junk.unlink()
        removed += 1
    print(f"Removed {removed} AppleDouble '._' files from the exFAT copy")


def build() -> tuple[Path, Path]:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    SPEC_DIST_DIR.mkdir(parents=True, exist_ok=True)
    EXFAT_DIST_DIR.mkdir(parents=True, exist_ok=True)

    mac_app = SPEC_DIST_DIR / APP_NAME
    exfat_app = EXFAT_DIST_DIR / APP_NAME
    onedir_artifact = SPEC_DIST_DIR / "Figure Studio"

    for old in (mac_app, exfat_app, onedir_artifact):
        if old.exists() or old.is_symlink():
            shutil.rmtree(old)

    env = os.environ.copy()
    env.setdefault("MPLCONFIGDIR", str(BUILD_ROOT / "mplconfig"))
    env.setdefault("PYINSTALLER_CONFIG_DIR", str(BUILD_ROOT / "pyinstaller-config"))
    Path(env["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
    Path(env["PYINSTALLER_CONFIG_DIR"]).mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--workpath",
        str(WORK_DIR),
        "--distpath",
        str(SPEC_DIST_DIR),
        str(SPEC),
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)

    if not mac_app.is_dir():
        raise RuntimeError(f"Expected built app at {mac_app}")

    # PyInstaller onedir + BUNDLE creates a separate onedir folder alongside .app; remove it.
    if onedir_artifact.exists():
        shutil.rmtree(onedir_artifact)

    print(f"Creating symlink-free exFAT copy at {exfat_app} ...")
    make_exfat_copy(mac_app, exfat_app)

    mac_size = dir_size_bytes(mac_app)
    exfat_size = dir_size_bytes(exfat_app)
    print(f"macOS .app:       {mac_app} -> {format_size(mac_size)}")
    print(f"exFAT .app copy:  {exfat_app} -> {format_size(exfat_size)}")
    return mac_app, exfat_app


if __name__ == "__main__":
    build()
