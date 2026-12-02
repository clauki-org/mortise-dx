// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Đọc tiến độ hồ sơ của các dòng đang hiện cho cột list.status của danh mục (catalogStatus.ts, ADR 0110): một yêu cầu
// tới workflow-api cho cả trang, bằng token người xem. CatalogTable.tsx chỉ bọc các dòng bằng WithStatus khi danh mục
// khai cột này, nên danh mục khác không gọi workflow-api.

import { Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import type { Row } from "./catalog";
import { fetchRecordStatus, type StatusConfig, type StatusLabel, statusLabel, statusValues } from "./catalogStatus";
import { useSession } from "./session";

/** Cột tiến độ đưa cho phần vẽ dòng: tiêu đề, và nhãn theo khóa của dòng khi đã tải xong. */
export type RowStatus = { title: string; labels?: Map<string, StatusLabel | undefined>; failed?: boolean };

type Props = {
  config: StatusConfig;
  /** Cột khóa của dòng (key của danh mục) */
  rowKey: string;
  rows: Row[];
  children: (status: RowStatus) => ReactNode;
};

export function WithStatus({ config, rowKey, rows, children }: Props) {
  const { getToken } = useSession();
  const values = statusValues(rowKey, rows);
  const found = useQuery({
    queryKey: ["record-status", config.process, config.variable, values],
    queryFn: () => fetchRecordStatus(getToken(), config, values),
    enabled: values.length > 0,
  });
  const byValue = new Map(found.data?.items.map((item) => [item.value, item]));
  const labels = found.data
    ? new Map(values.map((value) => [value, statusLabel(config, byValue.get(value))]))
    : undefined;
  return (
    <>
      {children({ title: config.label, labels, failed: found.isError })}
      {found.isError && (
        <Text size="sm" c="dimmed" p="sm">
          Không tải được cột {config.label}. Tải lại trang; vẫn lỗi thì báo người quản trị.
        </Text>
      )}
    </>
  );
}
