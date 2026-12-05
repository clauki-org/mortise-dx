// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung trang khi đã đăng nhập: thanh trên (tên hệ thống, ô tìm kiếm chung (ADR 0093), chuông thông báo, đơn vị và
// người dùng, thêm Passkey khi đơn vị cho phép, đăng xuất), thanh bên với menu chia nhóm (MenuNav.tsx, ADR 0044) và vùng nội dung do route hiện tại vẽ, giới hạn
// bề rộng. Thanh bên có ô chuyển app ở trên cùng rồi chỉ menu của app đang hiện, chia nhóm theo loại (ADR 0078). Dưới
// cỡ `sm` thanh bên thu vào nút mở menu; đơn vị, tên đăng nhập và các nút tài khoản (cài đặt thông báo, Passkey, đăng
// xuất) gom vào menu tài khoản cạnh chuông (AccountMenu.tsx).

import { AppShell, Box, Burger, Container, Group, ScrollArea, Text, useMatches } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useEffect, useMemo, useRef, useState } from "react";
import { Outlet, useLocation } from "react-router";
import { useQuery } from "urql";
import { AccountActions, AccountMenu } from "./AccountMenu";
import { AppSwitcher } from "./AppSwitcher";
import { useOrgAdmin } from "./AppsPage";
import { useAuthorityEditor } from "./AuthoritiesPage";
import {
  APP_ICONS_QUERY,
  type AppIconsData,
  appEntries,
  appFromPath,
  appIcons,
  shownApp,
  sidebarGroups,
} from "./appNav";
import { PACKAGE_STATE_TYPENAME } from "./apps";

import { Brand } from "./Brand";
import { MenuNav } from "./MenuNav";
import { isTenantAdmin } from "./menu";
import { NotificationBell } from "./NotificationBell";
import { fetchChannelSettings } from "./notificationSettings";
import { usePackageMenu } from "./PackagePage";
import { SearchBox, SearchLink } from "./SearchBox";
import { SidebarHandle } from "./SidebarHandle";
import { useSession } from "./session";
import { sharedGroup } from "./sharedMenu";
import { readWidth, writeWidth } from "./sidebarWidth";
import { useSimulatorEnabled } from "./simulator";
import { TenantInfo } from "./TenantInfo";

// App mở gần nhất, để trang dùng chung (trang chủ, việc của tôi) vẫn hiện menu của app người dùng đang làm. Chỉ là
// tiện lợi của trình duyệt này: bộ nhớ bị chặn (cửa sổ riêng tư) thì trang dùng chung không có menu app, không lỗi.
// Bật, tắt gói ở trang "Ứng dụng" đổi danh sách gói đang bật; đọc lại biểu tượng ngay sau lần ghi đó như menu.
const ICONS_CONTEXT = { additionalTypenames: [PACKAGE_STATE_TYPENAME] };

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
  // Không đọc được biểu tượng của gói thì ô chuyển app vẫn đủ, mỗi app dùng hình chung.
  const [icons] = useQuery<AppIconsData>({ query: APP_ICONS_QUERY, context: ICONS_CONTEXT });
  const apps = useMemo(() => appEntries(packages.items, appIcons(icons.data)), [packages.items, icons.data]);
  const [lastApp, setLastApp] = useState(readLastApp);
  const [navWidth, setNavWidth] = useState(readWidth);
  const [resizing, setResizing] = useState(false);
  const resize = (width: number) => {
    setNavWidth(width);
    writeWidth(width);
  };
  const fromPath = appFromPath(pathname);
  useEffect(() => {
    if (fromPath && fromPath !== lastApp) {
      setLastApp(fromPath);
      writeLastApp(fromPath);
    }
  }, [fromPath, lastApp]);
  const current = shownApp(pathname, lastApp, apps);
  const groups = sidebarGroups(
    sharedGroup({ orgAdmin, tenantAdmin: isTenantAdmin(user.access_token), authorities, simulator }),
    packages.items,
    current,
  );
  // Dưới cỡ `sm` thanh bên đóng chỉ bị đẩy ra ngoài màn hình, các liên kết vẫn nhận Tab mà người dùng không thấy tiêu
  // điểm ở đâu. `inert` bỏ cả thanh khỏi thứ tự Tab và cây trợ năng cho tới khi mở menu.
  const narrow = useMatches({ base: true, sm: false }, { getInitialValueInEffect: false });

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: navWidth, breakpoint: "sm", collapsed: { mobile: !opened } }}
      // Thanh bên và vùng nội dung trượt theo bề rộng mới; trong lúc kéo thì bỏ hiệu ứng, không thì mép thanh trễ sau
      // con trỏ.
      transitionDuration={resizing ? 0 : undefined}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap" gap="md">
          {/* Màn hình hẹp: tên bản cài dài co lại có dấu ba chấm, chuông và nút tài khoản bên phải luôn trong màn hình.
              Màn hình rộng giữ cách cũ: tên bản cài đủ chữ, tên đơn vị co trước. */}
          <Group wrap="nowrap" gap="sm" miw={narrow ? 0 : undefined}>
            <Burger
              opened={opened}
              onClick={toggle}
              hiddenFrom="sm"
              size="sm"
              aria-label={opened ? "Đóng menu" : "Mở menu"}
              aria-expanded={opened}
            />
            {/* Tên hệ thống không phải tiêu đề của trang; mỗi màn hình có tiêu đề cấp 1 của nó. */}
            <Text fw={800} size="lg" miw={0} style={{ whiteSpace: "nowrap", display: "flex" }}>
              <Brand compact />
            </Text>
          </Group>
          {/* Đơn vị và người dùng xem được ở mọi bề rộng: cùng máy có thể đăng nhập nhiều đơn vị, nhìn nhầm là ghi nhầm.
              Dưới cỡ `sm` chúng nằm đầu menu tài khoản, vì thanh trên không đủ chỗ cho cả chuông lẫn hai tên. */}
          <Group wrap="nowrap" gap="xs" miw={0} style={narrow ? { flexShrink: 0 } : undefined}>
            <Group visibleFrom="md">
              <SearchBox />
            </Group>
            <Group hiddenFrom="md">
              <SearchLink />
            </Group>
            {/* Chuông ở mọi bề rộng: việc mới phải thấy được cả trên điện thoại (ADR 0073). */}
            <NotificationBell items={packages.items} />
            <Group visibleFrom="sm" wrap="nowrap" gap="xs" miw={0}>
              <TenantInfo username={user.profile.preferred_username} />
              <Group wrap="nowrap" gap={4}>
                <AccountActions returnTo={`${pathname}${search}`} />
              </Group>
            </Group>
            <Box hiddenFrom="sm">
              <AccountMenu returnTo={`${pathname}${search}`} />
            </Box>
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
        <SidebarHandle width={navWidth} onChange={resize} onDragging={setResizing} />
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
