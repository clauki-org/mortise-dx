// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần menu của thanh bên: mỗi nhóm (sidebarGroups trong appNav.ts) là các liên kết kèm biểu tượng. Thanh bên chỉ có
// mục của app đang hiện và mục dùng chung (ADR 0078), nên không nhóm nào phải thu gọn. Nhóm của app không in tên (tên
// app đã ở ô chuyển app), nhóm dùng chung in tên và có một đường kẻ ngăn với nhóm trên. Không có chữ của lĩnh vực nào:
// nhãn đến từ dữ liệu.

import { Box, Divider, NavLink, Text, VisuallyHidden } from "@mantine/core";
import { useId } from "react";
import { Link } from "react-router";
import { isActive, type MenuGroup } from "./menu";
import { MenuIconShape } from "./menuIcons";

type Props = { groups: MenuGroup[]; pathname: string; onNavigate: () => void };

export function MenuNav({ groups, pathname, onNavigate }: Props) {
  return groups.map((group, index) => (
    <Box key={group.id}>
      {index > 0 && <Divider mt="sm" color="gray.3" />}
      <MenuSection group={group} pathname={pathname} onNavigate={onNavigate} />
    </Box>
  ));
}

function MenuSection({ group, pathname, onNavigate }: { group: MenuGroup } & Omit<Props, "groups">) {
  const headingId = useId();
  return (
    <Box role="group" aria-labelledby={headingId} mt="sm">
      {group.unlabelled ? (
        <VisuallyHidden id={headingId}>{group.label}</VisuallyHidden>
      ) : (
        <Box px="sm" py={6}>
          {/* Tên nhóm xuống dòng khi dài thay vì tràn: chữ tràn làm vùng cuộn của thanh bên rộng ra (Shell.tsx). */}
          <Text
            component="span"
            size="xs"
            fw={800}
            tt="uppercase"
            c="gray.7"
            id={headingId}
            display="block"
            style={{ overflowWrap: "anywhere" }}
          >
            {group.label}
          </Text>
        </Box>
      )}
      {group.links.map((link) => (
        <NavLink
          key={link.to}
          component={Link}
          to={link.to}
          label={link.label}
          leftSection={<MenuIconShape icon={link.icon} />}
          active={isActive(pathname, link.to)}
          onClick={onNavigate}
        />
      ))}
    </Box>
  );
}
