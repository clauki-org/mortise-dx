// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Tên gọi bốn vai trò của lõi trên giao diện (ADR 0117). Org đặt tên trong trường `role_labels` của thương hiệu
// (contracts/branding.schema.json, branding.ts đọc); main.tsx ghi tên đó vào đây trước lần vẽ đầu, nên mọi chỗ gọi
// roleLabel, kể cả hàm không có React (câu báo lỗi của biểu mẫu, nhật ký), dùng cùng một tên. Khóa org không ghi thì
// dùng tên trung tính: "Cán bộ" là cách gọi của cơ quan nhà nước, chỉ đến từ mẫu cài của chính quyền, vì platform
// không chứa từ của lĩnh vực nào.

// Thứ tự hiện trên trang "Người dùng" (ô lọc, nhãn trên bảng).
export const CORE_ROLES = ["user", "manager", "tenant_admin", "rollup_reader"] as const;

export type CoreRole = (typeof CORE_ROLES)[number];
export type RoleLabels = Record<CoreRole, string>;

// Phải trùng DEFAULTS của core/workflow-api/app/role_labels.py (tests/test_role_labels.py so): trang đăng nhập và giao
// diện gọi một vai trò cùng một tên.
export const ROLE_LABEL_DEFAULTS: RoleLabels = {
  user: "Thành viên",
  manager: "Người duyệt",
  tenant_admin: "Quản trị đơn vị",
  rollup_reader: "Xem số tổng hợp",
};

const isCoreRole = (role: string): role is CoreRole => (CORE_ROLES as readonly string[]).includes(role);

/**
 * Đọc trường role_labels của thương hiệu: không ghi thì tên trung tính; ghi sai (khóa lạ, chữ rỗng, quá 40 ký tự) thì
 * null để branding.ts bỏ cả tệp như mọi trường sai khác.
 */
export function parseRoleLabels(value: unknown): RoleLabels | null {
  if (value === undefined) return ROLE_LABEL_DEFAULTS;
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  const labels: RoleLabels = { ...ROLE_LABEL_DEFAULTS };
  for (const [role, label] of Object.entries(value)) {
    if (!isCoreRole(role) || typeof label !== "string" || label.trim() === "" || label.length > 40) return null;
    labels[role] = label;
  }
  return labels;
}

let current: RoleLabels = ROLE_LABEL_DEFAULTS;

/** main.tsx gọi một lần với thương hiệu đã đọc; kiểm thử gọi để thử tên của từng mẫu cài. */
export function setRoleLabels(labels: RoleLabels): void {
  current = labels;
}

/** Tên vai trò cho người đọc, viết hoa chữ đầu; vai trò do gói đặt hiện đúng mã, vì platform không biết tên đó. */
export const roleLabel = (role: string): string => (isCoreRole(role) ? current[role] : role);

/** Tên vai trò đặt giữa câu: viết thường chữ đầu ("Mọi tài khoản đều là nhân viên"). */
export const roleNoun = (role: string): string => {
  const label = roleLabel(role);
  return label.charAt(0).toLocaleLowerCase("vi") + label.slice(1);
};

/** Ô chọn vai trò; gọi lúc vẽ, không lúc nạp module, để có tên của bản cài chứ không phải tên mặc định. */
export const roleOptions = (): { value: CoreRole; label: string }[] =>
  CORE_ROLES.map((role) => ({ value: role, label: current[role] }));

/** Vai trò hiện trên bảng: bỏ vai trò kỹ thuật không có nhãn để danh sách gọn, giữ thứ tự của CORE_ROLES. */
export const shownRoles = (roles: string[]): CoreRole[] => CORE_ROLES.filter((role) => roles.includes(role));
