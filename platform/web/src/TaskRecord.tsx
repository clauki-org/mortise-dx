// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Bản ghi của gói gắn với một việc (step.record, ADR 0111) trên màn hình việc. Khai show thì vẽ phần chỉ đọc của chi
// tiết dòng bằng chính CatalogRecord (trường, chữ dài, số đo thiết bị, tài liệu), để người làm bước đối chiếu mà không
// rời việc; không thì chỉ là liên kết tới chi tiết dòng. Dữ liệu đọc bằng quyền Hasura của người xem như ở danh mục, và
// lỗi trong phần này chỉ thành lời báo trong khung của nó: biểu mẫu và nút quyết định bên cạnh vẫn dùng được.

import { Anchor, Paper } from "@mantine/core";
import { Link } from "react-router";
import { BlockBoundary } from "./Block";
import { CatalogRecord } from "./CatalogRecord";
import { type CatalogConfig, configProblems } from "./catalog";
import { itemPath, recordPath } from "./menu";
import { usePackageMenu } from "./PackagePage";
import { taskRecord } from "./taskRecord";
import type { StepConfig, Task } from "./workflow";

export function TaskRecord({ task, step }: { task: Task; step: StepConfig | undefined }) {
  const { items } = usePackageMenu();
  const place = taskRecord(items, task, step);
  // Mục dành cho vai trò khác, gói đã tắt hay hồ sơ chưa có khóa thì không có gì để mở; thông tin hồ sơ vẫn đủ để làm.
  if (!place) return null;
  const { entry, key, show } = place;
  const config = entry.config as CatalogConfig;
  if (!show || configProblems(config).length > 0) {
    return (
      <Anchor component={Link} to={recordPath(entry.app, entry.item, key)} size="sm">
        Mở {entry.label}
      </Anchor>
    );
  }
  return (
    <Paper withBorder radius="md" p="md" component="section" aria-label={entry.label}>
      <BlockBoundary label={entry.label}>
        <CatalogRecord
          embedded
          config={config}
          basePath={itemPath(entry)}
          steps={[{ node: config, key, path: encodeURIComponent(key) }]}
          app={entry.app}
          item={entry.item}
        />
      </BlockBoundary>
    </Paper>
  );
}
