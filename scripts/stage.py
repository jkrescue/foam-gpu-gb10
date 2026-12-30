"""Assemble a fresh, allow-listed local Docker context. Does not edit the host install."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

tag = "linuxARM64Nvidia-gpuDPInt32Opt-gb10"
sdk = "toolchain/Linux_aarch64/26.11"
version = "OpenFOAM-v2612"
root = Path(__file__).resolve().parents[1]
out = root / "payload"
runtime = ("libaccdevaux libaccdevice libacchost libcudanvhpc libnvc libnvcpumath "
           "libnvhpcatm libnvhpcmanaux libnvmalloc libnvomp").split()


def rewrite(data, old, new):
    # No offsets or instructions change. Pad path components with POSIX separators.
    if old not in data:
        return data
    if len(old) < len(new):
        raise ValueError("Use a longer build prefix")
    return data.replace(old, new.replace(b"/opt/", b"/opt/" + b"/"*(len(old)-len(new)), 1))


def stage(prefix, archive, scratch):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != (
            root / "scripts/sources.sha256").read_text().split()[0]:
        raise ValueError("Expected the official OpenCFD v2612 source archive")
    prefix = prefix.resolve(strict=True)
    libraries = prefix / sdk
    platform = prefix / version / "platforms" / tag
    if "cc121," not in (prefix / version / "wmake/rules/linuxARM64Nvidia-gpu/c++").read_text():
        raise ValueError("Not a GB10 build")
    out.mkdir()
    source = out / "src"
    source.mkdir()
    shutil.copyfile(archive, source / "upstream-v2612.tgz")
    subprocess.run(["tar","--no-same-owner","-xzf",str(archive),"-C",str(out)] +
                   [version+"/"+s for s in ("etc","bin","META-INFO","LICENSE.md",
                      "tutorials/incompressible/simpleFoam/pitzDaily",
                      "tutorials/incompressible/icoFoam/cavity/cavity")], check=True)
    dst = out / version / "platforms" / tag
    count = 0
    for item in sorted(platform.rglob("*")):
        rel = item.relative_to(platform)
        if item.is_symlink():
            raise ValueError(f"Unexpected symlink {rel}")
        if not item.is_file() or not ((rel.parent == Path("bin")) or
                (rel.parent in (Path("lib"),Path("lib/sys-openmpi"),Path("lib/dummy"))
                 and item.suffix == ".so")):
            continue
        data = item.read_bytes()
        if not data.startswith(b"\x7fELF") or int.from_bytes(data[18:20],"little") != 183:
            raise ValueError(f"Expected AArch64 ELF {rel}")
        data = rewrite(data, os.fsencode(prefix), b"/opt/foam")
        # NVHPC also encodes paths in local C++ symbol names.
        name = re.sub(rb"[^a-zA-Z0-9]", b"_", os.fsencode(prefix))
        if name in data:
            if name in subprocess.check_output(["readelf", "-W", "--dyn-syms", item]):
                raise ValueError(f"Build path in a dynamic symbol of {rel}")
            data = data.replace(name, b"_opt_foam".ljust(len(name), b"_"))
        data = rewrite(data, os.fsencode(scratch.resolve()), b"/opt/build")
        if any(p in data for p in (b"/home/", b"/Users/", b"/root/", b"PRIVATE KEY-----")):
            raise ValueError(f"Review embedded paths in {rel}")
        target = dst / rel
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o755)
        count += rel.parent == Path("bin")
    print("Applications:",count)
    if not all((dst/"bin"/s).is_file() for s in ("blockMesh","checkMesh","icoFoam","simpleFoam")):
        raise ValueError("Incomplete installation")
    # Only the runtime files listed for redistribution in this exact SDK.
    for name in runtime:
        lib = libraries/"REDIST/compilers/lib"/(name+".so")
        dest = out/sdk/"compilers/lib"/lib.name
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not lib.samefile(libraries/"compilers/lib"/lib.name):
            raise ValueError(f"Unexpected runtime file {lib.name}")
        shutil.copyfile(lib,dest)
    shutil.copytree(libraries/"compilers/license",out/"licenses/nvhpc")
    for p in out.rglob("*"):
        if p.is_symlink():
            if not p.resolve().is_relative_to(out):
                raise ValueError(f"Non-portable link {p}")
        else:
            p.chmod(0o755 if p.is_dir() or p.stat().st_mode & stat.S_IXUSR else 0o644)
    out.chmod(0o755)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: stage.py BUILD_PREFIX SOURCE_TGZ BUILD_TMPDIR")
    stage(*map(Path,sys.argv[1:]))
