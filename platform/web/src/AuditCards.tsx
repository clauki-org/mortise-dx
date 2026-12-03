// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các dòng nhật ký thay đổi (ADR 0089) cho màn hình hẹp: mỗi dòng một thẻ gọn thay cho bảng sáu cột của AuditParts.tsx.
// Bảng ở bề ngang điện thoại ép mỗi ô còn vài chữ một dòng, dòng cao vài trăm điểm ảnh, trang dài hàng chục nghìn
// điểm ảnh; thẻ giữ cùng thông tin và cùng nút xem trước, sau. AuditPage.tsx chọn bảng hay thẻ theo bề rộng.

import { Box, Button, Group, Paper, Stack, Text } from "@mantine/core";
import { useState } from "react";
import { Diff } from "./AuditParts";
import { type AuditEntry, OP_LABEL } from "./audit";
import { actorLabel, rowKeyLabel, type TableNames, tableLabel } from "./auditNames";
import type { Directory } from "./directory";
import { formatDateTime } from "./format";

type Lookup = { names: TableNames; directory: Directory };
type CardProps = Lookup & { row: AuditEntry; open: boolean; onToggle: () => void };

function EntryCard({ row, open, onToggle, names, directory }: CardProps) {
  const key = rowKeyLabel(row.row_key);
  return (
    <Paper component="li" withBorder radius="md" px="sm" py="xs">
      <Group justify="space-between" wrap="nowrap" gap="xs" align="baseline">
        <Text size="sm" fw={600}>
          {OP_LABEL[row.op]} lúc {formatDateTime(row.at)}
        </Text>
        <Button variant="subtle" size="compact-sm" aria-expanded={open} onClick={onToggle} style={{ flexShrink: 0 }}>
          {open ? "Ẩn" : "Xem trước, sau"}
        </Button>
      </Group>
      <Text size="sm" style={{ overflowWrap: "anywhere" }} title={row.table_name}>
        {tableLabel(names, row.table_name)}
        {key && `, ${key}`}
      </Text>
      <Text size="sm" c="gray.7" style={{ overflowWrap: "anywhere" }} title={row.actor}>
        Người sửa: {actorLabel(directory, row.actor, row.actor_role)}
      </Text>
      {open && (
        <Box mt="xs">
          <Diff entry={row} names={names} />
        </Box>
      )}
    </Paper>
  );
}

export function EntryCards({ rows, names, directory }: Lookup & { rows: AuditEntry[] }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <Stack component="ul" gap="xs" p={0} m={0} aria-label="Các dòng nhật ký" style={{ listStyle: "none" }}>
      {rows.map((row) => (
        <EntryCard
          key={row.id}
          row={row}
          names={names}
          directory={directory}
          open={open === row.id}
          onToggle={() => setOpen(open === row.id ? null : row.id)}
        />
      ))}
    </Stack>
  );
}
