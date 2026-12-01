// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhãn chữ nhận dạng cạnh một tệp đính kèm và hộp xem chữ (ADR 0092): chữ từng trang đúng như đã lưu, kèm ô hỏi trợ
// lý về riêng tệp đó. Trợ lý tìm trong chính chữ này bằng token người xem, nên câu trích luôn có trong hộp. CatalogDocuments.tsx
// gọi thành phần này với chữ của tệp đọc qua dòng nối `source` (fileTexts.ts), nếu có.

import { Alert, Button, Group, Modal, Stack, Text, Title } from "@mantine/core";
import { useState } from "react";
import { Assistant } from "./Assistant";
import { askFileConfig, FILES_OWNER, type FileText, textBadge } from "./fileTexts";
import { StatusBadge } from "./StatusBadge";

type Props = { text?: FileText; name: string; source: string };

export function FileTextView({ text, name, source }: Props) {
  const [open, setOpen] = useState(false);
  const badge = textBadge(text);
  if (!text || !badge) return null;
  return (
    <Group gap="xs">
      <StatusBadge tone={badge.tone} title={badge.title}>
        {badge.label}
      </StatusBadge>
      {text.status === "failed" && text.reason && (
        <Text size="sm" c="dimmed">
          {text.reason}
        </Text>
      )}
      {text.status === "done" && (
        <Button variant="subtle" size="compact-sm" onClick={() => setOpen(true)}>
          Xem chữ
        </Button>
      )}
      <Modal opened={open} onClose={() => setOpen(false)} title={`Chữ nhận dạng: ${name}`} size="xl">
        <Stack>
          <Alert color="gray" title="Chữ do máy nhận dạng từ ảnh">
            Chữ có thể sai so với bản gốc; đối chiếu với tệp trước khi dùng.{" "}
            {text.engine && `Nhận dạng bằng ${text.engine}.`} {text.reason}
          </Alert>
          {text.pages.map((page, index) => (
            // Trang chỉ có thứ tự, không có mã riêng; danh sách không đổi trong lúc hộp mở.
            // biome-ignore lint/suspicious/noArrayIndexKey: số trang là khóa đúng của trang
            <Stack key={index} gap={4}>
              <Title order={3} size="h5">
                Trang {index + 1}
              </Title>
              <Text style={{ whiteSpace: "pre-wrap" }}>{page}</Text>
            </Stack>
          ))}
          <Assistant config={askFileConfig(text.file_id, source)} app={FILES_OWNER} />
        </Stack>
      </Modal>
    </Group>
  );
}
