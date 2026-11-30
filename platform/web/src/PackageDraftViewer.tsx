// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung đọc một tệp của bản nháp cấu hình gói (ADR 0071), bên phải khung chat như khung xem tệp của các ứng dụng
// chat; trên điện thoại phủ cả màn hình. Đóng bằng nút hay phím Esc; PackageDraftPage.tsx giữ tệp đang mở và trả
// con trỏ về thẻ tệp khi đóng. Nội dung tệp hiện như chữ thường.

import { ActionIcon, Group, Text } from "@mantine/core";
import { IconDownload, IconX } from "@tabler/icons-react";
import { useEffect, useRef } from "react";
import { saveFile } from "./PackageDraftFiles";
import classes from "./PackageDraftFiles.module.css";
import type { DraftFile } from "./packageDraft";

export function FileViewer({ file, onClose }: { file: DraftFile; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null);
  // Mở là đưa con trỏ vào khung, để người dùng bàn phím đọc và đóng được ngay.
  useEffect(() => {
    close.current?.focus();
  }, []);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  const save = () => saveFile(file);
  return (
    <aside className={classes.panel} aria-label={`Tệp ${file.path}`}>
      <div className={classes.panelHead}>
        <Text fw={600} size="sm" ff="monospace" truncate>
          {file.path}
        </Text>
        <Group gap={4} wrap="nowrap">
          <ActionIcon variant="subtle" color="gray" size="lg" aria-label={`Tải tệp ${file.path}`} onClick={save}>
            <IconDownload size={18} />
          </ActionIcon>
          <ActionIcon ref={close} variant="subtle" color="gray" size="lg" aria-label="Đóng" onClick={onClose}>
            <IconX size={18} />
          </ActionIcon>
        </Group>
      </div>
      {/* Dòng dài cuộn ngang trong khung, không xuống dòng: YAML xuống dòng thì thụt lề đọc sai. */}
      <pre className={classes.code}>{file.content}</pre>
    </aside>
  );
}
