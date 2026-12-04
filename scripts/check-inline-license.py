# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Giấy phép phải ghi ngay trong từng tệp chứa được chú thích, không chỉ trong REUSE.toml.
# `reuse lint` (make lint) chấp nhận cả hai cách và bỏ qua tệp rỗng, nên một tệp mã rỗng hay
# khai qua REUSE.toml vẫn qua lint mà người đọc tệp đó không thấy giấy phép. Chỉ tệp không chứa
# được chú thích (JSON, ảnh, phông, uv.lock, văn bản giấy phép) được khai ở REUSE.toml.
import subprocess
import sys
from pathlib import Path

NO_COMMENT_SUFFIXES = {".json", ".png", ".jpg", ".webp", ".ico", ".woff2", ".lock"}
LICENSE_TEXTS = {"LICENSE"}
HEAD_BYTES = 4000


def needs_inline(path: Path) -> bool:
    if path.suffix in NO_COMMENT_SUFFIXES or path.name in LICENSE_TEXTS:
        return False
    return path.parts[0] != "LICENSES"


def has_inline(path: Path) -> bool:
    head = path.read_bytes()[:HEAD_BYTES].decode("utf-8", "ignore")
    return "SPDX-License-Identifier:" in head and "SPDX-FileCopyrightText:" in head


def main() -> int:
    tracked = (
        subprocess.run(  # noqa: S603
            ["git", "ls-files", "-z"],  # noqa: S607
            capture_output=True,
            check=True,
        )
        .stdout.decode()
        .split("\0")
    )
    missing = [name for name in tracked if name and needs_inline(Path(name)) and not has_inline(Path(name))]
    for name in missing:
        print(f"{name}: thiếu SPDX-FileCopyrightText, SPDX-License-Identifier ở đầu tệp", file=sys.stderr)
    if missing:
        print(
            "Thêm header như các tệp cùng loại; tệp không chứa được chú thích thì thêm đuôi vào danh sách "
            "của scripts/check-inline-license.py và khai ở REUSE.toml.",
            file=sys.stderr,
        )
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
