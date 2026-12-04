// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Lối tới tài khoản trên thanh trên (Shell.tsx): cài đặt thông báo, thêm Passkey khi đơn vị cho phép, đăng xuất. Từ cỡ
// `sm` trở lên là các nút đứng cạnh đơn vị và tên đăng nhập; dưới cỡ đó thanh trên không đủ chỗ, nên gom cả đơn vị,
// tên đăng nhập và các nút vào một menu mở từ nút tài khoản, đứng cạnh chuông.

import { ActionIcon, Box, Button, Menu, Text } from "@mantine/core";
import { IconUserCircle } from "@tabler/icons-react";
import { Link } from "react-router";
import { userManager } from "./auth";
import { clearChats } from "./chatStore";
import { removePushSubscription } from "./notificationSettings";
import { addPasskey, canAddPasskey } from "./passkey";
import { unsubscribePush } from "./pushClient";
import { useSession } from "./session";
import { TenantName } from "./TenantInfo";

// Đăng xuất thì hủy đăng ký đẩy của trình duyệt này (ADR 0085) và xóa câu trả lời của trợ lý đã giữ trên thẻ (ADR
// 0101): người dùng sau trên cùng máy không thấy thông báo hay dòng dữ liệu của người trước. Hủy lỗi thì vẫn đăng xuất;
// máy chủ xóa đăng ký khi dịch vụ đẩy báo nó hết hiệu lực.
const signOut = async (getToken: () => string | undefined) => {
  clearChats();
  try {
    const endpoint = await unsubscribePush();
    if (endpoint) await removePushSubscription(getToken(), endpoint);
  } catch {
    // Không chặn đăng xuất.
  }
  await userManager.signoutRedirect();
};

/** Cài đặt thông báo, thêm Passkey (khi đơn vị cho phép) và đăng xuất, thành nút trên thanh trên ở màn hình rộng. */
export function AccountActions({ returnTo }: { returnTo: string }) {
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

/**
 * Cùng các việc đó trong một menu cho màn hình hẹp, đầu menu là đơn vị và tên đăng nhập: thanh trên chỉ còn chỗ cho
 * một nút, mà cùng máy có thể đăng nhập nhiều đơn vị nên vẫn phải xem được mình đang ở đơn vị nào.
 */
export function AccountMenu({ returnTo }: { returnTo: string }) {
  const { user, getToken } = useSession();
  const username = user.profile.preferred_username;
  return (
    <Menu position="bottom-end" shadow="md" width={260}>
      <Menu.Target>
        <ActionIcon variant="subtle" size="lg" aria-label={username ? `Tài khoản ${username}` : "Tài khoản"}>
          <IconUserCircle size={24} stroke={1.6} aria-hidden="true" />
        </ActionIcon>
      </Menu.Target>
      <Menu.Dropdown>
        <Box px="sm" py="xs">
          <TenantName wrap />
          {username && (
            <Text size="sm" c="gray.7" style={{ overflowWrap: "anywhere" }}>
              {username}
            </Text>
          )}
        </Box>
        <Menu.Divider />
        <Menu.Item component={Link} to="/notification-settings">
          Cài đặt thông báo
        </Menu.Item>
        {canAddPasskey(user.access_token) && <Menu.Item onClick={() => addPasskey(returnTo)}>Thêm Passkey</Menu.Item>}
        <Menu.Item onClick={() => void signOut(getToken)}>Đăng xuất</Menu.Item>
      </Menu.Dropdown>
    </Menu>
  );
}
