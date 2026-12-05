# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hai tầng: tầng build cài phụ thuộc bằng uv từ uv.lock, tầng chạy chỉ có Python và
# môi trường ảo. Phụ thuộc được cài trước khi chép mã, nên sửa mã không làm mất cache.

FROM ghcr.io/astral-sh/uv:0.11.21 AS uv

FROM python:3.13.18-slim-trixie AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY simulate.py rhythm.py state.py control.py ./

FROM python:3.13.18-slim-trixie
# Bản dựng hiện có của image gốc còn openssl, libzstd1 có lỗ hổng HIGH đã có bản vá Debian, và pip kèm msgpack,
# urllib3, setuptools cũ. release.yml dừng khi Trivy thấy lỗ hổng như vậy (ADR 0098), nên tầng chạy nâng đúng các gói
# đó và gỡ pip: dịch vụ chạy từ môi trường ảo của uv, không cần pip.
RUN apt-get update \
  && apt-get install -y --no-install-recommends --only-upgrade libssl3t64 openssl openssl-provider-legacy libzstd1 \
  && rm -rf /var/lib/apt/lists/* \
  && python -m pip uninstall -y pip \
  && useradd --system --uid 10001 mortise
WORKDIR /srv
COPY --from=build /srv /srv
ENV PATH="/srv/.venv/bin:$PATH"
USER mortise
ENTRYPOINT ["python", "simulate.py"]
