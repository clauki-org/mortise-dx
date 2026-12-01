#!/bin/bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Vai trò CSDL của các dịch vụ tự viết, chạy mỗi lần `make up` trước migration (dịch vụ db-roles trong
# compose.yaml). Script init chỉ chạy khi volume còn trống, nên vai trò thêm sau đó phải tạo ở đây thì bản
# cài đã có dữ liệu mới nâng cấp được bằng `make up`, không phải `make reset` (ADR 0005). Chạy lại nhiều lần
# vẫn đúng: vai trò đã có thì chỉ đặt lại mật khẩu theo .env. Quyền trên bảng do migration cấp.
set -euo pipefail

psql -v ON_ERROR_STOP=1 -v files_password="$FILES_DB_PASSWORD" --host postgres --username postgres --dbname mortise <<'SQL'
SELECT 'CREATE ROLE files_api LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'files_api') \gexec
ALTER ROLE files_api PASSWORD :'files_password';
SQL
echo "db-roles: vai trò files_api sẵn sàng"

psql -v ON_ERROR_STOP=1 -v bridge_password="$IOT_BRIDGE_DB_PASSWORD" --host postgres --username postgres --dbname mortise <<'SQL'
SELECT 'CREATE ROLE iot_bridge LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'iot_bridge') \gexec
ALTER ROLE iot_bridge PASSWORD :'bridge_password';
SQL
echo "db-roles: vai trò iot_bridge sẵn sàng"

psql -v ON_ERROR_STOP=1 -v assistant_password="$ASSISTANT_DB_PASSWORD" --host postgres --username postgres --dbname mortise <<'SQL'
SELECT 'CREATE ROLE assistant LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'assistant') \gexec
ALTER ROLE assistant PASSWORD :'assistant_password';
SQL
echo "db-roles: vai trò assistant sẵn sàng"

psql -v ON_ERROR_STOP=1 -v workflow_password="$WORKFLOW_DB_PASSWORD" --host postgres --username postgres --dbname mortise <<'SQL'
SELECT 'CREATE ROLE workflow_api LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'workflow_api') \gexec
ALTER ROLE workflow_api PASSWORD :'workflow_password';
SQL
echo "db-roles: vai trò workflow_api sẵn sàng"

psql -v ON_ERROR_STOP=1 -v ocr_password="$OCR_DB_PASSWORD" --host postgres --username postgres --dbname mortise <<'SQL'
SELECT 'CREATE ROLE ocr LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ocr') \gexec
ALTER ROLE ocr PASSWORD :'ocr_password';
SQL
echo "db-roles: vai trò ocr sẵn sàng"
psql -v ON_ERROR_STOP=1 -v lake_password="$LAKE_DB_PASSWORD" --host postgres --username postgres --dbname mortise <<'SQL'
SELECT 'CREATE ROLE lake_api LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lake_api') \gexec
ALTER ROLE lake_api PASSWORD :'lake_password';
SQL
echo "db-roles: vai trò lake_api sẵn sàng"
