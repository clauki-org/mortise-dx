// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhóm "Chung" của thanh bên: các màn hình dùng chung của lõi, lọc theo quyền của người đăng nhập. Shell.tsx ghép nhóm
// này dưới menu của app đang mở; tách khỏi Shell.tsx để menuIcons.test.ts kiểm biểu tượng mà không dựng cả khung trang.

import type { MenuGroup, MenuLink } from "./menu";

// Nhóm của các màn hình dùng chung, luôn có, đứng đầu; trang chủ là mục đầu (ADR 0051). Sau nó là mục của app đang hiện
// (ADR 0078), đọc qua GraphQL theo tenant: gỡ gói hay quản trị org tắt gói thì app tự mất khỏi ô chuyển app.
const SHARED_LINKS: MenuLink[] = [
  { to: "/", label: "Trang chủ", icon: "home" },
  { to: "/tasks", label: "Việc của tôi", icon: "inbox" },
  // Số đo của thiết bị đơn vị (ADR 0105).
  { to: "/devices", label: "Số đo thiết bị", icon: "gauge" },
];
// Trang bật, tắt gói chỉ dành cho quản trị org (ADR 0065); người khác mở đường dẫn thì trang tự báo không có quyền.
const APPS_LINK: MenuLink = { to: "/packages", label: "Ứng dụng", icon: "apps" };
// Cách đăng nhập của từng đơn vị (ADR 0079), cũng chỉ cho quản trị org; workflow-api kiểm lại quyền.
const LOGIN_LINK: MenuLink = { to: "/login-policy", label: "Đăng nhập", icon: "key" };
// Tên, logo, màu của bản cài (ADR 0108), chỉ cho quản trị org; workflow-api kiểm lại quyền và org của bản cài.
const BRANDING_LINK: MenuLink = { to: "/branding", label: "Thương hiệu", icon: "palette" };
// Thiết kế quy trình (ADR 0102), chỉ cho quản trị org; workflow-api kiểm lại quyền trước mọi lần deploy.
const PROCESS_LINK: MenuLink = { to: "/process-designer", label: "Thiết kế quy trình", icon: "workflow" };
// Bảng phân cấp thẩm quyền của các đơn vị con (ADR 0086): cho người Hasura trả ít nhất một dòng, tức quản trị của một
// đơn vị có đơn vị con, kể cả khi đơn vị đó không phải gốc của org.
const AUTHORITY_LINK: MenuLink = { to: "/authorities", label: "Phân cấp thẩm quyền", icon: "hierarchy" };
// Soạn bản nháp cấu hình gói dành cho mọi quản trị đơn vị, kể cả đơn vị con (ADR 0071), không chỉ quản trị org.
const DRAFT_LINK: MenuLink = { to: "/package-drafts", label: "Tạo ứng dụng bằng trợ lý", icon: "sparkles" };
// Nhật ký thay đổi của đơn vị (ADR 0089), cho mọi quản trị đơn vị; Hasura chỉ trả dòng của đơn vị trong token.
const AUDIT_LINK: MenuLink = { to: "/audit", label: "Nhật ký thay đổi", icon: "history" };
// Tài khoản và vai trò của đơn vị (ADR 0097), cho mọi quản trị đơn vị; workflow-api kiểm lại quyền và đơn vị.
const USERS_LINK: MenuLink = { to: "/users", label: "Người dùng", icon: "users" };
// Giám sát trợ lý của đơn vị (ADR 0091), cũng cho mọi quản trị đơn vị; Hasura chỉ trả lượt của đơn vị trong token.
const RUNS_LINK: MenuLink = { to: "/assistant-runs", label: "Giám sát trợ lý", icon: "activity" };
// Văn bản trợ lý dùng làm căn cứ cho đơn vị (ADR 0119), cho mọi quản trị đơn vị; dịch vụ trợ lý kiểm lại quyền và
// chỉ trả văn bản của đơn vị trong token.
const DOCUMENTS_LINK: MenuLink = { to: "/assistant-documents", label: "Văn bản của trợ lý", icon: "library" };
// Kho dữ liệu (ADR 0095) cho mọi người có tenant: lake-api chỉ trả số tổng hợp của đơn vị trong token, thêm đơn vị con
// cho rollup_reader và dòng gốc đã lưu trữ cho quản trị đơn vị.
const LAKE_LINK: MenuLink = { to: "/lake", label: "Kho dữ liệu", icon: "database" };
// Giả lập thiết bị (ADR 0104), chỉ cho quản trị đơn vị và chỉ khi bản cài bật SIMULATOR_CONTROL (API trả lời).
const SIMULATOR_LINK: MenuLink = { to: "/device-simulator", label: "Giả lập thiết bị", icon: "device" };
type SharedAccess = { orgAdmin: boolean; tenantAdmin: boolean; authorities: boolean; simulator: boolean };

// Mỗi mục của nhóm một biểu tượng riêng: nhiều mục cùng hình thì người dùng phải đọc nhãn mới phân biệt được, biểu
// tượng mất tác dụng; menuIcons.test.ts kiểm khi mọi mục cùng hiện.
export const sharedGroup = ({ orgAdmin, tenantAdmin, authorities, simulator }: SharedAccess): MenuGroup => ({
  id: "",
  label: "Chung",
  links: [
    ...SHARED_LINKS,
    LAKE_LINK,
    ...(tenantAdmin ? [DRAFT_LINK] : []),
    ...(orgAdmin ? [APPS_LINK, LOGIN_LINK, BRANDING_LINK, PROCESS_LINK] : []),
    ...(tenantAdmin ? [USERS_LINK] : []),
    ...(authorities ? [AUTHORITY_LINK] : []),
    ...(tenantAdmin ? [AUDIT_LINK, RUNS_LINK, DOCUMENTS_LINK] : []),
    ...(simulator ? [SIMULATOR_LINK] : []),
  ],
  collapsible: false,
});
