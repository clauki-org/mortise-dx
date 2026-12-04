// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Chi tiết của điểm đang chọn khi lớp khai parts (ADR 0114): các thành phần bên trong và dòng con của từng thành phần,
// nhóm theo bậc. Là chữ HTML dưới khung bản đồ, không chỉ là khối trên canvas: trình đọc màn hình, bàn phím và trình
// duyệt không có WebGL đọc được đủ. Thứ tự thành phần lấy từ point.parts, trùng với thứ tự khối trên bản đồ
// (mapBuildings.ts). Nhãn đều do gói khai; ở đây không có chữ của một lĩnh vực nào.

import { Badge, Button, Group, Paper, Stack, Table, Text, Title } from "@mantine/core";
import type { Part, Parts } from "./mapBuildings";
import { fieldText, type Point, valueAt } from "./mapConfig";
import { TableScroll } from "./TableScroll";

const lower = (text: string) => text.toLocaleLowerCase("vi");

/** Khóa React theo tên, thêm số thứ tự khi trùng tên: thành phần và dòng con không có cột khóa trong cấu hình. */
function keysOf(names: string[]): string[] {
  const seen = new Map<string, number>();
  return names.map((name) => {
    const count = seen.get(name) ?? 0;
    seen.set(name, count + 1);
    return count === 0 ? name : `${name}#${count}`;
  });
}

type Props = { point: Point; parts: Parts; focus?: number; onFocus: (part?: number) => void };

export function PartsDetail({ point, parts, focus, onFocus }: Props) {
  const list = point.parts ?? [];
  const keys = keysOf(list.map((part) => part.name));
  return (
    <Paper withBorder radius="md" p="md" component="section" aria-label={`Chi tiết ${point.title}`}>
      <Stack gap="sm">
        <Group justify="space-between" wrap="wrap">
          <Title order={2} size="h4">
            {point.title}
          </Title>
          <Text size="sm" c="dimmed">
            {list.length} {lower(parts.label)}
          </Text>
        </Group>
        {list.length === 0 && <Text size="sm">Chưa khai {lower(parts.label)} nào.</Text>}
        {list.map((part, index) => (
          <PartCard
            key={keys[index]}
            part={part}
            parts={parts}
            focused={focus === index}
            onFocus={() => onFocus(focus === index ? undefined : index)}
          />
        ))}
      </Stack>
    </Paper>
  );
}

type CardProps = { part: Part; parts: Parts; focused: boolean; onFocus: () => void };

function PartCard({ part, parts, focused, onFocus }: CardProps) {
  const children = parts.children;
  const keys = keysOf(part.children.map((child) => child.name));
  return (
    <Paper
      withBorder
      radius="md"
      p="sm"
      style={focused ? { borderColor: "var(--mantine-color-dark-4)", borderWidth: 2 } : undefined}
    >
      <Stack gap="xs">
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Group gap="xs">
            <Text fw={600}>{part.name || `${parts.label} chưa đặt tên`}</Text>
            <Badge variant="light" color="gray">
              {part.levels} {lower(parts.level_label)}
            </Badge>
            {children && (
              <Badge variant="light" color="gray">
                {part.children.length} {lower(children.label)}
              </Badge>
            )}
          </Group>
          {/* Tô thành phần này trên bản đồ, như bấm vào khối của nó; bấm lần nữa thì bỏ tô. */}
          <Button size="compact-sm" variant={focused ? "filled" : "default"} onClick={onFocus} aria-pressed={focused}>
            {focused ? "Đang tô trên bản đồ" : "Tô trên bản đồ"}
          </Button>
        </Group>
        {children && part.children.length === 0 && <Text size="sm">Chưa có {lower(children.label)} nào.</Text>}
        {children && part.children.length > 0 && (
          <TableScroll label={`${children.label} của ${part.name}`} minWidth={420}>
            <Table striped withRowBorders={false} verticalSpacing={4}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{parts.level_label}</Table.Th>
                  <Table.Th>{children.label}</Table.Th>
                  {(children.fields ?? []).map((field) => (
                    <Table.Th key={field.name}>{field.label}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {part.children.map((child, index) => {
                  // Dòng đầu của mỗi bậc đậm, các dòng sau nhạt: mắt lướt theo nhóm, còn trình đọc màn hình vẫn đọc bậc
                  // ở từng dòng.
                  const first = index === 0 || part.children[index - 1]?.level !== child.level;
                  return (
                    <Table.Tr key={keys[index]}>
                      <Table.Td fw={first ? 600 : undefined} c={first ? undefined : "dimmed"}>
                        {child.level ?? "Chưa ghi"}
                      </Table.Td>
                      <Table.Td>{child.name}</Table.Td>
                      {(children.fields ?? []).map((field) => (
                        <Table.Td key={field.name}>{fieldText(field, valueAt(child.row, field.name))}</Table.Td>
                      ))}
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </TableScroll>
        )}
      </Stack>
    </Paper>
  );
}
