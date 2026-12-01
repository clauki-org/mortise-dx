-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Trình thiết kế biểu mẫu (ADR 0096) lưu vào lớp ghi đè cấu hình của org (ADR 0060), không DDL, không sửa tệp của gói.
-- Thêm năm loại vào danh sách đóng: section (tên phần), width (cả dòng hay nửa dòng), required (thêm bắt buộc), help
-- (dòng gợi ý), widget (kiểu ô). Đích của biểu mẫu nhận thêm trường tùy chỉnh (ADR 0059) viết là `custom.<mã>`. Mọi
-- phần chỉnh trên trường của biểu mẫu đi qua platform.config_override_form_problem(); phần còn lại vẫn qua
-- platform.config_override_target_problem() như trước. Hàm trộn phía trình duyệt ở platform/web/src/configOverrides.ts
-- (mergeForm, overrideTargets) phải nói cùng điều; platform/schema/tests/config_overrides.sql thử từng loại.

-- migrate:up

ALTER TABLE platform.config_overrides
    DROP CONSTRAINT config_overrides_kind_check,
    ADD CONSTRAINT config_overrides_kind_check CHECK (kind IN (
        'label', 'hidden', 'order', 'variant', 'block', 'threshold',
        'section', 'width', 'required', 'help', 'widget'));

-- Lỗi của một phần chỉnh trên trường của biểu mẫu (dạng value và đích), NULL là nhận. Tham số không trùng tên cột của
-- config_overrides: plpgsql báo lỗi khi một tên vừa là biến vừa là cột trong câu truy vấn bên dưới.
CREATE FUNCTION platform.config_override_form_problem(
    root text, form_app text, form_item text, config jsonb, change_kind text, change_target text, change_value jsonb)
RETURNS text
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog
AS $$
DECLARE
    field      jsonb;
    custom     platform.custom_fields;
    field_type text;
    has_source boolean := false;
    required   boolean;
    widgets    text[] := ARRAY[]::text[];
BEGIN
    IF change_kind NOT IN ('label', 'hidden', 'order', 'section', 'width', 'required', 'help', 'widget') THEN
        RETURN format('loại %s không áp cho trường của biểu mẫu', change_kind);
    END IF;
    IF change_kind IN ('section', 'help') AND (jsonb_typeof(change_value) <> 'string'
            OR btrim(change_value #>> '{}') = '' OR length(change_value #>> '{}') > 200) THEN
        RETURN format('%s phải là chữ, từ 1 tới 200 ký tự',
                      CASE change_kind WHEN 'section' THEN 'tên phần' ELSE 'gợi ý' END);
    END IF;
    IF change_kind = 'width' AND change_value NOT IN ('"full"', '"half"') THEN
        RETURN 'độ rộng phải là "full" hay "half"';
    END IF;
    -- Chỉ thêm bắt buộc, không bỏ: trường gói đặt bắt buộc thường là cột NOT NULL hay biến quy trình cần có, bỏ đi thì
    -- người gửi chỉ biết khi máy chủ từ chối. Bỏ bắt buộc đã thêm là xóa dòng phần chỉnh.
    IF change_kind = 'required' AND change_value <> 'true' THEN
        RETURN 'chỉ thêm được bắt buộc (true); muốn bỏ bắt buộc đã thêm thì xóa phần chỉnh đó';
    END IF;
    IF change_kind = 'widget' AND (jsonb_typeof(change_value) <> 'string'
            OR (change_value #>> '{}') NOT IN ('text', 'textarea', 'select', 'radio')) THEN
        RETURN 'kiểu ô phải là text, textarea, select hay radio';
    END IF;

    -- Trường tùy chỉnh chỉ có trên biểu mẫu thêm dòng vào bảng đã bật (submit.insert), định nghĩa ở tenant gốc.
    IF change_target LIKE 'custom.%' THEN
        SELECT c.* INTO custom FROM platform.custom_fields c
        WHERE c.root_tenant_id = root AND c.source = config #>> '{submit,insert}'
            AND c.code = substr(change_target, length('custom.') + 1);
        IF NOT FOUND THEN
            RETURN format('"%s" không phải trường tùy chỉnh của bảng mà biểu mẫu %s/%s thêm dòng',
                          change_target, form_app, form_item);
        END IF;
        field_type := CASE custom.kind WHEN 'text' THEN 'string' ELSE custom.kind END;
        required := custom.required;
    ELSE
        SELECT f INTO field FROM jsonb_array_elements(config -> 'fields') f WHERE f ->> 'name' = change_target;
        IF field IS NULL THEN
            RETURN format('"%s" không phải trường của biểu mẫu %s/%s', change_target, form_app, form_item);
        END IF;
        field_type := field ->> 'type';
        has_source := field ? 'source';
        required := coalesce(field ->> 'required' = 'true', false);
    END IF;
    required := required OR EXISTS (
        SELECT FROM platform.config_overrides o
        WHERE o.root_tenant_id = root AND o.app = form_app AND o.item = form_item
            AND o.kind = 'required' AND o.target = change_target);

    -- Ẩn trường bắt buộc thì biểu mẫu không bao giờ gửi được.
    IF change_kind = 'hidden' AND change_value = 'true' AND required THEN
        RETURN format('trường "%s" là bắt buộc, không ẩn được', change_target);
    END IF;
    IF change_kind = 'required' THEN
        -- Ô đánh dấu bắt buộc nghĩa là phải đánh dấu: đổi nghĩa của trường, không phải siết thêm.
        IF field_type = 'boolean' THEN
            RETURN format('trường "%s" là ô đánh dấu, không đặt bắt buộc được', change_target);
        END IF;
        IF EXISTS (SELECT FROM platform.config_overrides o
                   WHERE o.root_tenant_id = root AND o.app = form_app AND o.item = form_item
                       AND o.kind = 'hidden' AND o.target = change_target AND o.value = 'true') THEN
            RETURN format('trường "%s" đang ẩn; hiện trường trước khi đặt bắt buộc', change_target);
        END IF;
    END IF;
    IF change_kind = 'widget' THEN
        IF field_type = 'string' THEN
            widgets := ARRAY['text', 'textarea'];
        ELSIF field_type = 'choice' AND NOT has_source THEN
            widgets := ARRAY['select', 'radio'];
        END IF;
        IF NOT (change_value #>> '{}') = ANY (widgets) THEN
            RETURN format('trường "%s" chỉ nhận kiểu ô %s', change_target,
                          coalesce(nullif(array_to_string(widgets, ', '), ''), 'mặc định'));
        END IF;
    END IF;
    RETURN NULL;
END
$$;

-- Như bản của 20261127233000_config_overrides.sql, thêm một nhánh: trường của biểu mẫu đi qua hàm ở trên, loại mới
-- trên thành phần khác bị từ chối.
CREATE OR REPLACE FUNCTION platform.config_overrides_guard() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
DECLARE
    menu    platform.menu_items;
    problem text;
BEGIN
    IF TG_OP = 'UPDATE' AND (NEW.root_tenant_id, NEW.app, NEW.item, NEW.kind, NEW.target)
            IS DISTINCT FROM (OLD.root_tenant_id, OLD.app, OLD.item, OLD.kind, OLD.target) THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE =
            'Phần chỉnh cấu hình: chỉ sửa được giá trị; đổi đích thì xóa rồi thêm dòng mới (ADR 0060)';
    END IF;
    IF EXISTS (SELECT FROM core.tenants t WHERE t.id = NEW.root_tenant_id AND t.parent_id IS NOT NULL) THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = format(
            'Tenant %s có tenant cha: chỉ tenant gốc của org chỉnh được cấu hình (ADR 0060)', NEW.root_tenant_id);
    END IF;
    problem := platform.config_override_value_problem(NEW.kind, NEW.value);
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation',
            MESSAGE = format('Phần chỉnh %s của "%s": %s', NEW.kind, NEW.target, problem);
    END IF;
    SELECT m.* INTO menu FROM platform.menu_items m
    WHERE m.tenant_id = NEW.root_tenant_id AND m.app = NEW.app AND m.item = NEW.item;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = format(
            'Mục %s/%s chưa cài cho tenant %s: không có cấu hình gốc để chỉnh', NEW.app, NEW.item, NEW.root_tenant_id);
    END IF;
    IF menu.component = 'form' AND NEW.target <> '' THEN
        problem := platform.config_override_form_problem(NEW.root_tenant_id, NEW.app, NEW.item, menu.config,
                                                         NEW.kind, NEW.target, NEW.value);
    ELSIF NEW.kind IN ('section', 'width', 'required', 'help', 'widget') THEN
        problem := format('loại %s chỉ áp cho trường của biểu mẫu', NEW.kind);
    ELSE
        problem := platform.config_override_target_problem(NEW.root_tenant_id, NEW.app, NEW.item, menu.component,
                                                           menu.config, NEW.kind, NEW.target, NEW.value);
    END IF;
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = format('Phần chỉnh cấu hình: %s', problem);
    END IF;
    -- Hasura ghi được cột nhưng không đặt được giờ của máy chủ.
    NEW.updated_at := now();
    RETURN NEW;
END
$$;

-- migrate:down
-- Bản cũ không biết các loại mới hay đích custom.<mã>: xóa chúng trước (có nhật ký) rồi trả lại ràng buộc và trigger.
-- Đích custom.<mã> chỉ xét ở mục biểu mẫu: khối hay trường qua quan hệ của thành phần khác có thể mang tên đó.
DELETE FROM platform.config_overrides o
WHERE o.kind IN ('section', 'width', 'required', 'help', 'widget')
    OR (o.target LIKE 'custom.%' AND EXISTS (
        SELECT FROM platform.menu_items m
        WHERE m.tenant_id = o.root_tenant_id AND m.app = o.app AND m.item = o.item AND m.component = 'form'));

ALTER TABLE platform.config_overrides
    DROP CONSTRAINT config_overrides_kind_check,
    ADD CONSTRAINT config_overrides_kind_check CHECK (kind IN ('label', 'hidden', 'order', 'variant', 'block', 'threshold'));

CREATE OR REPLACE FUNCTION platform.config_overrides_guard() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
DECLARE
    menu    platform.menu_items;
    problem text;
BEGIN
    IF TG_OP = 'UPDATE' AND (NEW.root_tenant_id, NEW.app, NEW.item, NEW.kind, NEW.target)
            IS DISTINCT FROM (OLD.root_tenant_id, OLD.app, OLD.item, OLD.kind, OLD.target) THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE =
            'Phần chỉnh cấu hình: chỉ sửa được giá trị; đổi đích thì xóa rồi thêm dòng mới (ADR 0060)';
    END IF;
    IF EXISTS (SELECT FROM core.tenants t WHERE t.id = NEW.root_tenant_id AND t.parent_id IS NOT NULL) THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = format(
            'Tenant %s có tenant cha: chỉ tenant gốc của org chỉnh được cấu hình (ADR 0060)', NEW.root_tenant_id);
    END IF;
    problem := platform.config_override_value_problem(NEW.kind, NEW.value);
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation',
            MESSAGE = format('Phần chỉnh %s của "%s": %s', NEW.kind, NEW.target, problem);
    END IF;
    SELECT m.* INTO menu FROM platform.menu_items m
    WHERE m.tenant_id = NEW.root_tenant_id AND m.app = NEW.app AND m.item = NEW.item;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = format(
            'Mục %s/%s chưa cài cho tenant %s: không có cấu hình gốc để chỉnh', NEW.app, NEW.item, NEW.root_tenant_id);
    END IF;
    problem := platform.config_override_target_problem(NEW.root_tenant_id, NEW.app, NEW.item, menu.component,
                                                       menu.config, NEW.kind, NEW.target, NEW.value);
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = format('Phần chỉnh cấu hình: %s', problem);
    END IF;
    NEW.updated_at := now();
    RETURN NEW;
END
$$;

DROP FUNCTION platform.config_override_form_problem(text, text, text, jsonb, text, text, jsonb);
