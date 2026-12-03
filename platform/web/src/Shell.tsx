// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung trang khi đã đăng nhập: thanh trên (tên hệ thống, ô tìm kiếm chung (ADR 0093), chuông thông báo, đơn vị và
// người dùng, thêm Passkey khi đơn vị cho phép, đăng xuất), thanh bên với menu chia nhóm (MenuNav.tsx, ADR 0044) và vùng nội dung do route hiện tại vẽ, giới hạn
// bề rộng. Thanh bên có ô chuyển app ở trên cùng rồi chỉ menu của app đang hiện, chia nhóm theo loại (ADR 0078). Dưới
// cỡ `sm` thanh bên thu vào nút mở menu; các nút tài khoản (cài đặt thông báo, Passkey, đăng xuất) chuyển xuống cuối
// thanh bên.

import { AppShell, Burger, Button, Container, Group, ScrollArea, Stack, Text, useMatches } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, Outlet, useLocation } from "react-router";
import { useQuery } from "urql";
import { AppSwitcher } from "./AppSwitcher";
import { useOrgAdmin } from "./AppsPage";
import { useAuthorityEditor } from "./AuthoritiesPage";
import {
  APP_DESCRIPTIONS_QUERY,
  type AppDescriptionsData,
  appEntries,
  appFromPath,
  shownApp,
  sidebarGroups,
} from "./appNav";
import { canMonitorAssistant } from "./assistantRuns";
import { canReadAudit } from "./audit";
import { userManager } from "./auth";
import { Brand } from "./Brand";
import { MenuNav } from "./MenuNav";
import type { MenuGroup, MenuLink } from "./menu";
import { NotificationBell } from "./NotificationBell";
import { fetchChannelSettings, removePushSubscription } from "./notificationSettings";
import { usePackageMenu } from "./PackagePage";
import { canDraft } from "./packageDraft";
import { addPasskey, canAddPasskey } from "./passkey";
import { unsubscribePush } from "./pushClient";
import { SearchBox, SearchLink } from "./SearchBox";
import { useSession } from "./session";
import { useSimulatorEnabled } from "./simulator";
import { TenantInfo } from "./TenantInfo";
import { canManageUsers } from "./users";

// Nhóm của các màn hình dùng chung, luôn có, đứng đầu; trang chủ là mục đầu (ADR 0051). Sau nó là mục của app đang hiện
// (ADR 0078), đọc qua GraphQL theo tenant: gỡ gói hay quản trị org tắt gói thì app tự mất khỏi ô chuyển app.
const SHARED_LINKS: MenuLink[] = [
  { to: "/", label: "Trang chủ", icon: "home" },
  { to: "/tasks", label: "Việc của tôi", icon: "inbox" },
  // Số đo của thiết bị đơn vị (ADR 0105); biểu tượng biểu đồ vì danh mục biểu tượng không có hình riêng cho thiết bị.
  { to: "/devices", label: "Số đo thiết bị", icon: "chart" },
];
// Trang bật, tắt gói chỉ dành cho quản trị org (ADR 0065); người khác mở đường dẫn thì trang tự báo không có quyền.
const APPS_LINK: MenuLink = { to: "/packages", label: "Ứng dụng", icon: "settings" };
// Cách đăng nhập của từng đơn vị (ADR 0079), cũng chỉ cho quản trị org; workflow-api kiểm lại quyền.
const LOGIN_LINK: MenuLink = { to: "/login-policy", label: "Đăng nhập", icon: "settings" };
// Tên, logo, màu của bản cài (ADR 0108), chỉ cho quản trị org; workflow-api kiểm lại quyền và org của bản cài.
const BRANDING_LINK: MenuLink = { to: "/branding", label: "Thương hiệu", icon: "settings" };
// Thiết kế quy trình (ADR 0102), chỉ cho quản trị org; workflow-api kiểm lại quyền trước mọi lần deploy.
const PROCESS_LINK: MenuLink = { to: "/process-designer", label: "Thiết kế quy trình", icon: "settings" };
// Bảng phân cấp thẩm quyền của các đơn vị con (ADR 0086): cho người Hasura trả ít nhất một dòng, tức quản trị của một
// đơn vị có đơn vị con, kể cả khi đơn vị đó không phải gốc của org.
const AUTHORITY_LINK: MenuLink = { to: "/authorities", label: "Phân cấp thẩm quyền", icon: "settings" };
// Soạn bản nháp cấu hình gói dành cho mọi quản trị đơn vị, kể cả đơn vị con (ADR 0071), không chỉ quản trị org.
const DRAFT_LINK: MenuLink = { to: "/package-drafts", label: "Tạo ứng dụng bằng trợ lý", icon: "form" };
// Nhật ký thay đổi của đơn vị (ADR 0089), cho mọi quản trị đơn vị; Hasura chỉ trả dòng của đơn vị trong token.
const AUDIT_LINK: MenuLink = { to: "/audit", label: "Nhật ký thay đổi", icon: "list" };
// Tài khoản và vai trò của đơn vị (ADR 0097), cho mọi quản trị đơn vị; workflow-api kiểm lại quyền và đơn vị.
const USERS_LINK: MenuLink = { to: "/users", label: "Người dùng", icon: "settings" };
// Giám sát trợ lý của đơn vị (ADR 0091), cũng cho mọi quản trị đơn vị; Hasura chỉ trả lượt của đơn vị trong token.
const RUNS_LINK: MenuLink = { to: "/assistant-runs", label: "Giám sát trợ lý", icon: "chart" };
// Kho dữ liệu (ADR 0095) cho mọi người có tenant: lake-api chỉ trả số tổng hợp của đơn vị trong token, thêm đơn vị con
// cho rollup_reader và dòng gốc đã lưu trữ cho quản trị đơn vị.
const LAKE_LINK: MenuLink = { to: "/lake", label: "Kho dữ liệu", icon: "chart" };
// Giả lập thiết bị (ADR 0104), chỉ cho quản trị đơn vị và chỉ khi bản cài bật SIMULATOR_CONTROL (API trả lời).
const SIMULATOR_LINK: MenuLink = { to: "/device-simulator", label: "Giả lập thiết bị", icon: "settings" };
const withSimulator = (group: MenuGroup, shown: boolean): MenuGroup =>
  shown ? { ...group, links: [...group.links, SIMULATOR_LINK] } : group;

const sharedGroup = (
  orgAdmin: boolean,
  drafter: boolean,
  authorities: boolean,
  auditor: boolean,
  monitor: boolean,
  userAdmin: boolean,
): MenuGroup => ({
  id: "",
  label: "Chung",
  links: [
    ...SHARED_LINKS,
    LAKE_LINK,
    ...(drafter ? [DRAFT_LINK] : []),
    ...(orgAdmin ? [APPS_LINK, LOGIN_LINK, BRANDING_LINK, PROCESS_LINK] : []),
    ...(userAdmin ? [USERS_LINK] : []),
    ...(authorities ? [AUTHORITY_LINK] : []),
    ...(auditor ? [AUDIT_LINK] : []),
    ...(monitor ? [RUNS_LINK] : []),
  ],
  collapsible: false,
});

// App mở gần nhất, để trang dùng chung (trang chủ, việc của tôi) vẫn hiện menu của app người dùng đang làm. Chỉ là
// tiện lợi của trình duyệt này: bộ nhớ bị chặn (cửa sổ riêng tư) thì trang dùng chung không có menu app, không lỗi.
const LAST_APP_KEY = "mortise.last-app";
const readLastApp = () => {
  try {
    return localStorage.getItem(LAST_APP_KEY);
  } catch {
    return null;
  }
};
const writeLastApp = (app: string) => {
  try {
    localStorage.setItem(LAST_APP_KEY, app);
  } catch {
    // Không lưu được thì lần sau trang dùng chung không có menu app; không có gì để báo người dùng.
  }
};

// Đăng xuất thì hủy đăng ký đẩy của trình duyệt này (ADR 0085): người dùng sau trên cùng máy không thấy thông báo của
// người trước. Hủy lỗi thì vẫn đăng xuất; máy chủ xóa đăng ký khi dịch vụ đẩy báo nó hết hiệu lực.
const signOut = async (getToken: () => string | undefined) => {
  try {
    const endpoint = await unsubscribePush();
    if (endpoint) await removePushSubscription(getToken(), endpoint);
  } catch {
    // Không chặn đăng xuất.
  }
  await userManager.signoutRedirect();
};

/** Thêm Passkey (khi đơn vị cho phép) và đăng xuất; Shell đặt ở thanh trên hay cuối thanh bên tùy bề rộng. */
function AccountActions({ returnTo }: { returnTo: string }) {
  const { user, getToken } = useSession();
  return (
    <>
      <Button variant="subtle" component={Link} to="/notification-settings">
        Cài đặt thông báo
      </Button>
      {canAddPasskey(user.access_token) && (
        <Button variant="subtle" onClick={() => addPasskey(returnTo)}>
          Thêm Passkey
        </Button>
      )}
      <Button variant="subtle" onClick={() => void signOut(getToken)}>
        Đăng xuất
      </Button>
    </>
  );
}

export function Shell() {
  const { user, getToken } = useSession();
  // Báo workflow-api một lần sau khi đăng nhập để nó ghi địa chỉ email trong token: email thông báo mặc định bật cho
  // người có địa chỉ, kể cả khi chưa mở trang cài đặt (ADR 0085). Lỗi thì chỉ là chưa ghi; lần đăng nhập sau thử lại.
  const reported = useRef(false);
  useEffect(() => {
    if (reported.current) return;
    reported.current = true;
    fetchChannelSettings(getToken()).catch(() => undefined);
  }, [getToken]);
  const [opened, { toggle, close }] = useDisclosure();
  const { pathname, search } = useLocation();
  const packages = usePackageMenu();
  const admin = useOrgAdmin();
  const orgAdmin = admin === true;
  const authorities = useAuthorityEditor() === true;
  const simulator = useSimulatorEnabled(user.access_token);
  const [described] = useQuery<AppDescriptionsData>({ query: APP_DESCRIPTIONS_QUERY });
  const descriptions = useMemo(
    () => new Map((described.data?.platform_apps_by_tenant ?? []).map((row) => [row.app, row.description ?? ""])),
    [described.data],
  );
  const apps = useMemo(() => appEntries(packages.items, descriptions), [packages.items, descriptions]);
  const [lastApp, setLastApp] = useState(readLastApp);
  const fromPath = appFromPath(pathname);
  useEffect(() => {
    if (fromPath && fromPath !== lastApp) {
      setLastApp(fromPath);
      writeLastApp(fromPath);
    }
  }, [fromPath, lastApp]);
  const current = shownApp(pathname, lastApp, apps);
  const groups = sidebarGroups(
    withSimulator(
      sharedGroup(
        orgAdmin,
        canDraft(user.access_token),
        authorities,
        canReadAudit(user.access_token),
        canMonitorAssistant(user.access_token),
        canManageUsers(user.access_token),
      ),
      simulator,
    ),
    packages.items,
    current,
  );
  // Dưới cỡ `sm` thanh bên đóng chỉ bị đẩy ra ngoài màn hình, các liên kết vẫn nhận Tab mà người dùng không thấy tiêu
  // điểm ở đâu. `inert` bỏ cả thanh khỏi thứ tự Tab và cây trợ năng cho tới khi mở menu.
  const narrow = useMatches({ base: true, sm: false }, { getInitialValueInEffect: false });

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 260, breakpoint: "sm", collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap" gap="md">
          <Group wrap="nowrap" gap="sm">
            <Burger
              opened={opened}
              onClick={toggle}
              hiddenFrom="sm"
              size="sm"
              aria-label={opened ? "Đóng menu" : "Mở menu"}
              aria-expanded={opened}
            />
            {/* Tên hệ thống không phải tiêu đề của trang; mỗi màn hình có tiêu đề cấp 1 của nó. */}
            <Text fw={800} size="lg" style={{ whiteSpace: "nowrap" }}>
              <Brand compact />
            </Text>
          </Group>
          {/* Đơn vị và người dùng hiện ở mọi bề rộng: cùng máy có thể đăng nhập nhiều đơn vị, nhìn nhầm là ghi nhầm. */}
          <Group wrap="nowrap" gap="xs" miw={0}>
            <Group visibleFrom="md">
              <SearchBox />
            </Group>
            <Group hiddenFrom="md">
              <SearchLink />
            </Group>
            {/* Chuông ở mọi bề rộng: việc mới phải thấy được cả trên điện thoại (ADR 0073). */}
            <NotificationBell items={packages.items} />
            <TenantInfo username={user.profile.preferred_username} />
            <Group visibleFrom="sm" wrap="nowrap" gap={4}>
              <AccountActions returnTo={`${pathname}${search}`} />
            </Group>
          </Group>
        </Group>
      </AppShell.Header>
      {/* aria-busy tới khi menu của gói và quyền quản trị org (mục "Ứng dụng") đã đọc xong: e2e chờ cờ này rồi mới kết
          luận một mục không có trên thanh bên. */}
      <AppShell.Navbar
        aria-label="Menu chính"
        aria-busy={(!packages.loaded && !packages.error) || admin === undefined}
        inert={narrow && !opened}
      >
        {/* Thanh bên chỉ cuộn dọc. ScrollArea mặc định cuộn cả hai chiều và nội dung của nó rộng theo phần tử rộng nhất:
            một nhãn hay mô tả không ngắt được làm vùng cuộn rộng hơn thanh bên, trình duyệt cuộn ngang khi đưa tiêu điểm
            hay cuộn chuột, và tên nhóm ở mép trái mất chữ đầu ("CHUNG" thành "UNG"). Chỉ cuộn dọc thì phần thừa bị cắt
            ở mép phải, nơi nhãn đã có dấu ba chấm; offsetScrollbars chừa chỗ cho thanh cuộn dọc để nó không đè lên mục. */}
        <AppShell.Section grow component={ScrollArea} scrollbars="y" offsetScrollbars="y" p="xs">
          {/* Chọn app không đóng menu gập trên điện thoại: người dùng chọn app để thấy menu của nó ngay bên dưới. */}
          <AppSwitcher apps={apps} current={current} />
          <MenuNav groups={groups} pathname={pathname} onNavigate={close} />
          {!current && apps.length > 0 && (
            <Text size="xs" c="gray.7" p="xs">
              Chọn một ứng dụng ở ô trên để thấy menu của nó.
            </Text>
          )}
          {/* Lỗi đọc menu của gói không chặn các màn hình dùng chung; chỉ báo ở cuối menu. */}
          {packages.error && (
            <Text size="xs" c="red.8" p="xs" title={packages.error.message}>
              Không đọc được menu của các ứng dụng
            </Text>
          )}
        </AppShell.Section>
        {/* Trên điện thoại thanh trên không đủ chỗ cho hai nút; Passkey thường là vân tay hay khuôn mặt trên điện
            thoại nên vẫn phải tới được. */}
        <AppShell.Section hiddenFrom="sm" p="xs" style={{ borderTop: "1px solid var(--mantine-color-gray-3)" }}>
          <Stack gap={4} align="flex-start">
            <AccountActions returnTo={`${pathname}${search}`} />
          </Stack>
        </AppShell.Section>
      </AppShell.Navbar>
      {/* Nền trang của bản cài (mặc định xám nhạt, ADR 0063) để các khung nội dung (Paper, nền trắng) tách khỏi nền.
          Giới hạn bề rộng để bảng và biểu mẫu không giãn hết màn hình rộng, dòng chữ còn đọc được. */}
      <AppShell.Main bg="var(--mortise-page-background)">
        <Container size="xl" px={0}>
          <Outlet />
        </Container>
      </AppShell.Main>
    </AppShell>
  );
}
