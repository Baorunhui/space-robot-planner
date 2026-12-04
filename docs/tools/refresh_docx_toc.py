#!/usr/bin/python3
"""Refresh Writer indexes/fields in a DOCX and optionally export a PDF.

Run this script with the system Python because the LibreOffice UNO module is
installed there, for example:
    /usr/bin/python3 refresh_docx_toc.py report.docx --pdf report.pdf
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import uno
from com.sun.star.beans import PropertyValue


def prop(name: str, value):
    item = PropertyValue()
    item.Name = name
    item.Value = value
    return item


def connect(port: int, timeout: float = 30.0):
    local_context = uno.getComponentContext()
    resolver = local_context.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local_context
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            context = resolver.resolve(
                f"uno:socket,host=127.0.0.1,port={port};urp;StarOffice.ComponentContext"
            )
            service_manager = context.ServiceManager
            desktop = service_manager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
            return desktop
        except Exception:
            time.sleep(0.25)
    raise TimeoutError("Unable to connect to the LibreOffice UNO service")


def refresh(docx_path: Path, pdf_path: Path | None, port: int) -> None:
    docx_path = docx_path.resolve()
    if not docx_path.exists():
        raise FileNotFoundError(docx_path)

    profile_dir = Path(tempfile.mkdtemp(prefix="codex-lo-profile-"))
    profile_url = uno.systemPathToFileUrl(str(profile_dir))
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("LibreOffice is not installed")

    process = subprocess.Popen(
        [
            soffice,
            "--headless",
            "--nologo",
            "--nodefault",
            "--norestore",
            "--nofirststartwizard",
            f"-env:UserInstallation={profile_url}",
            f"--accept=socket,host=127.0.0.1,port={port};urp;StarOffice.ServiceManager",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    document = None
    try:
        desktop = connect(port)
        document = desktop.loadComponentFromURL(
            uno.systemPathToFileUrl(str(docx_path)),
            "_blank",
            0,
            (
                prop("Hidden", True),
                prop("ReadOnly", False),
                prop("UpdateDocMode", 3),
            ),
        )
        if document is None:
            raise RuntimeError("LibreOffice failed to open the document")

        indexes = document.getDocumentIndexes()
        for index in range(indexes.getCount()):
            indexes.getByIndex(index).update()
        try:
            document.getTextFields().refresh()
        except Exception:
            pass
        try:
            document.calculateAll()
        except Exception:
            pass
        document.store()

        if pdf_path is not None:
            pdf_path = pdf_path.resolve()
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            document.storeToURL(
                uno.systemPathToFileUrl(str(pdf_path)),
                (
                    prop("FilterName", "writer_pdf_Export"),
                    prop("Overwrite", True),
                ),
            )
    finally:
        if document is not None:
            try:
                document.close(True)
            except Exception:
                pass
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("docx", type=Path)
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--port", type=int, default=2083)
    args = parser.parse_args()
    refresh(args.docx, args.pdf, args.port)
    print(args.docx)
    if args.pdf:
        print(args.pdf)


if __name__ == "__main__":
    main()
