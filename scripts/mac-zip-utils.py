from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path


def extract_zip(source: str, target: str) -> None:
    source_path = Path(source)
    target_path = Path(target)
    target_path.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source_path) as archive:
        for info in archive.infolist():
            destination = target_path / info.filename
            if info.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source_file, destination.open("wb") as target_file:
                target_file.write(source_file.read())
            mode = (info.external_attr >> 16) & 0o777
            if mode:
                os.chmod(destination, mode)


def zip_app(source: str, output: str) -> None:
    app_path = Path(source)
    output_path = Path(output)
    app_name = app_path.name
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for root, directories, files in os.walk(app_path):
            root_path = Path(root)
            relative_root = root_path.relative_to(app_path.parent)
            if not files:
                archive.writestr(
                    zipfile.ZipInfo(str(relative_root) + "/", date_time=(2026, 10, 12, 0, 0, 0)),
                    b"",
                )
            for file_name in files:
                path = root_path / file_name
                relative = path.relative_to(app_path.parent)
                info = zipfile.ZipInfo(str(relative), date_time=(2026, 10, 12, 0, 0, 0))
                executable = (
                    "/Contents/MacOS/" in str(relative)
                    or path.suffix in {".dylib", ".so", ".node"}
                    or path.name in {"Electron", "chrome_crashpad_handler"}
                )
                info.external_attr = ((0o755 if executable else 0o644) & 0xFFFF) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with path.open("rb") as file:
                    archive.writestr(info, file.read(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "extract":
        extract_zip(sys.argv[2], sys.argv[3])
    elif command == "zip":
        zip_app(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit(f"Unknown command: {command}")
