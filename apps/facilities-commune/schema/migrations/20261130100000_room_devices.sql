-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Cảm biến đặt trong phòng (#90, ADR 0105): mã thiết bị mà lõi nhận số đo qua MQTT (devices/simulator/devices.yaml,
-- make device-add). Trang chi tiết phòng (catalog/facilities.yaml, detail.device) đọc số đo mới nhất của thiết bị này
-- qua /v1/context bằng token người xem, nên context-api vẫn chỉ trả thiết bị của tenant trong token: gõ mã thiết bị của
-- xã khác vào đây không làm lộ số đo của xã đó.

-- migrate:up
-- Cùng luật tên với tài khoản thiết bị (scripts/device.sh) và chủ đề MQTT (core/iot-bridge/app/message.py): mã sai
-- dạng sẽ không bao giờ khớp thiết bị nào, nên CSDL từ chối ngay khi nhập thay vì để trang phòng báo chưa có số đo.
-- Bỏ trống khi phòng không có cảm biến.
ALTER TABLE app_facilities_commune.rooms
    ADD COLUMN device text CHECK (length(device) <= 64 AND device ~ '^[a-z0-9]+(-[a-z0-9]+)*$');

-- migrate:down
ALTER TABLE app_facilities_commune.rooms DROP COLUMN device;
