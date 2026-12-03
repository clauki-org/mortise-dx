// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Ô chuyển app ở đầu thanh bên (ADR 0078): một nút mở, đóng danh sách các app đang bật (tên, mô tả một dòng, biểu tượng
// của mục đầu), app đang hiện được đánh dấu. Mỗi app là một liên kết tới mục đầu của nó, nên app hiện tại luôn suy từ
// đường dẫn. Danh sách nằm ngay trong thanh bên chứ không trong lớp nổi: trên điện thoại nó nằm trong menu gập, Tab
// đi theo đúng thứ tự trên màn hình. Không có chữ của lĩnh vực nào: tên và mô tả đọc từ bảng (appNav.ts).

import { Box, NavLink, Text, UnstyledButton } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { IconChevronDown } from "@tabler/icons-react";
import { type KeyboardEvent, useId, useRef } from "react";
import { Link } from "react-router";
import type { AppEntry } from "./appNav";
import { MenuIconShape } from "./menuIcons";

type Props = { apps: AppEntry[]; current: string | null };

export function AppSwitcher({ apps, current }: Props) {
  const [opened, { toggle, close }] = useDisclosure(false);
  const listId = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const shown = apps.find((entry) => entry.app === current);
  // Đóng danh sách thì trả tiêu điểm về nút: liên kết vừa bấm biến mất cùng danh sách, tiêu điểm rơi về đầu trang
  // và người dùng bàn phím phải Tab lại từ đầu để tới menu của app vừa chọn.
  const done = () => {
    close();
    trigger.current?.focus();
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === "Escape") done();
  };
  if (apps.length === 0) return null;
  return (
    <Box mb="xs" onKeyDown={onKeyDown}>
      {/* Chữ trên nút là tên truy cập của nó ("Chọn ứng dụng" rồi tên app), không có aria-label riêng: tên đọc lên
          trùng chữ nhìn thấy, người dùng giọng nói gọi được đúng nút (WCAG 2.5.3). */}
      <UnstyledButton
        ref={trigger}
        onClick={toggle}
        aria-expanded={opened}
        aria-controls={listId}
        w="100%"
        px="sm"
        py={8}
        style={{
          display: "flex",
          alignItems: "center",
          gap: 8,
          border: "1px solid var(--mantine-color-gray-4)",
          borderRadius: 8,
        }}
      >
        <MenuIconShape icon={shown?.icon ?? null} />
        <Box style={{ flex: 1, minWidth: 0 }}>
          <Text component="span" size="xs" c="gray.7" display="block">
            Chọn ứng dụng
          </Text>
          <Text component="span" fw={700} size="sm" display="block" truncate>
            {shown ? shown.name : "Chưa chọn"}
          </Text>
        </Box>
        <IconChevronDown
          size={16}
          aria-hidden="true"
          style={{ transform: opened ? "rotate(180deg)" : undefined, transition: "transform 150ms" }}
        />
      </UnstyledButton>
      {opened && (
        <Box component="ul" id={listId} aria-label="Ứng dụng đang bật" m={0} mt={4} p={0} style={{ listStyle: "none" }}>
          {apps.map((entry) => (
            <li key={entry.app}>
              <NavLink
                component={Link}
                to={entry.to}
                label={entry.name}
                description={entry.description ? <span title={entry.description}>{entry.description}</span> : undefined}
                leftSection={<MenuIconShape icon={entry.icon} />}
                active={entry.app === current}
                aria-current={entry.app === current ? "true" : undefined}
                onClick={done}
                // Màu mờ mặc định của mô tả dưới chuẩn tương phản AA trên nền trắng; gray.7 như tên nhóm của menu. Mô tả
                // một dòng, cắt bằng dấu ba chấm: mô tả đủ của gói dài năm, sáu dòng ở bề ngang thanh bên, danh sách dài
                // hơn màn hình và phải cuộn lâu mới tới gói cần chọn; mô tả đủ có ở Trang chủ, trang "Ứng dụng" và
                // trong `title`.
                styles={{
                  body: { minWidth: 0 },
                  description: {
                    color: "var(--mantine-color-gray-7)",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  },
                }}
              />
            </li>
          ))}
        </Box>
      )}
    </Box>
  );
}
