-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Sinh bởi scripts/model_gen.py (bộ sinh 1, mẫu 1) từ model.yaml, mô hình 2.
-- Không sửa tay: sửa model.yaml rồi chạy make model-gen APP=equipment-register (ADR 0088).
-- Nối tiếp mô hình 1: hiệu của schema/model/v1.yaml và schema/model/v2.yaml.

-- migrate:up
ALTER TABLE app_equipment_register.thiet_bi ADD COLUMN han_bao_hanh date;

-- migrate:down
ALTER TABLE app_equipment_register.thiet_bi DROP COLUMN han_bao_hanh;
