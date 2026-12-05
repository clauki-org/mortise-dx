# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dịch vụ nhận dạng chữ (ADR 0092). Tầng build cài phụ thuộc Python bằng uv từ uv.lock; tầng chạy thêm Tesseract, dữ
# liệu tiếng Việt và Poppler (pdftoppm, pdfinfo) từ kho gói Debian của chính image gốc, ghim đúng bản. Kho Debian bỏ bản
# cũ khi có bản vá bảo mật: bản ghim không còn thì dựng image lỗi ở bước apt-get, và phải nâng bản ghim ở đây (ADR 0092).
# fonts-liberation (OFL-1.1, có chữ tiếng Việt) chỉ để `text2image` (đi kèm gói tesseract-ocr) vẽ ảnh chữ mẫu cho
# bước smoke.

FROM ghcr.io/astral-sh/uv:0.11.21 AS uv

FROM python:3.13.18-slim-trixie AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app

FROM python:3.13.18-slim-trixie
# Bản dựng hiện có của image gốc còn openssl, libzstd1 có lỗ hổng HIGH đã có bản vá Debian, và pip kèm msgpack,
# urllib3, setuptools cũ. release.yml dừng khi Trivy thấy lỗ hổng như vậy (ADR 0098), nên tầng chạy nâng đúng các gói
# đó và gỡ pip: dịch vụ chạy từ môi trường ảo của uv, không cần pip.
RUN apt-get update \
  && apt-get install -y --no-install-recommends --only-upgrade libssl3t64 openssl openssl-provider-legacy libzstd1 \
  && apt-get install -y --no-install-recommends \
    tesseract-ocr=5.5.0-1+b1 \
    tesseract-ocr-vie=1:4.1.0-2 \
    poppler-utils=25.03.0-5+deb13u4 \
    fonts-liberation=1:2.1.5-3 \
  && rm -rf /var/lib/apt/lists/* \
  && python -m pip uninstall -y pip \
  && useradd --system --uid 10001 mortise
WORKDIR /srv
COPY --from=build /srv /srv
# Một luồng cho mỗi lần chạy Tesseract: dịch vụ xử lý từng tệp một, nhiều luồng OpenMP trên máy chung CPU với lõi
# chỉ làm các dịch vụ khác chậm đi.
ENV PATH="/srv/.venv/bin:$PATH" OMP_THREAD_LIMIT=1
USER mortise
CMD ["python", "-m", "app.main"]
