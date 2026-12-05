// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thành phần danh mục: danh sách và màn hình chi tiết của một loại đối tượng, hiển thị hoàn toàn theo cấu hình
// của gói (contracts/catalog.schema.json). Thành phần không biết nó nằm ở trang nào: nơi gọi đưa cấu hình và địa
// chỉ gốc, mọi đường dẫn bên dưới địa chỉ gốc do thành phần tự đọc. Ở đây không có tên bảng, tên cột hay chữ của một
// lĩnh vực nào.

import { Alert, Group, Stack } from "@mantine/core";
import { useState } from "react";
import { useLocation, useSearchParams } from "react-router";
import { recordWhere, useBlock } from "./blockContext";
import { CatalogExport } from "./CatalogExport";
import { CatalogPreset, NoReadRole } from "./CatalogPreset";
import { CatalogRecord } from "./CatalogRecord";
import { CatalogTable } from "./CatalogTable";
import { CreateActions } from "./CreateActions";
import { type CatalogConfig, configProblems, resolvePath } from "./catalog";
import { activePreset, DEFAULT_ROLE, presetProblems, readRole } from "./catalogPresets";
import { emptyState, type ListState, readState, writeState } from "./catalogQuery";
import { viewOf, viewProblems, viewsOf } from "./catalogViews";
import { rolesOf } from "./menu";
import { PageHeader } from "./PageHeader";
import { ConfigProblems } from "./States";
import { useSession } from "./session";

/** Kiểu của danh sách ngoài cùng: kiểu vẽ được và kiểu mặc định; Kanban, Lịch thiếu mục cấu hình thì về bảng. */
const listViews = (config: CatalogConfig) => {
  const views = viewsOf(config);
  return {
    views,
    defaultView: viewOf(views, config.variant, undefined),
    kanban: config.kanban,
    calendar: config.calendar,
  };
};

type Props = {
  config: CatalogConfig;
  /** Địa chỉ của trang chứa thành phần, không có dấu / ở cuối. Danh sách nằm ở đây, chi tiết nằm bên dưới. */
  basePath: string;
  /** Gói và mục của danh mục: chi tiết dòng tìm khối của gói (detail.blocks, ADR 0068) theo đây */
  app: string;
  item: string;
};

/**
 * Danh sách đặt trong một khối của trang (ADR 0061): trạng thái tìm, lọc, trang nằm trong bộ nhớ vì thanh địa chỉ là
 * của trang và có thể có khối danh mục khác cùng trang. Dòng vẫn dẫn tới màn hình chi tiết dưới địa chỉ của mục.
 * Trong chi tiết một dòng (ADR 0068), danh sách chỉ có dòng thuộc dòng đang xem khi gói gắn bảng này.
 */
function BlockList({ config, basePath }: Pick<Props, "config" | "basePath">) {
  const [state, setState] = useState(emptyState);
  const fixed = recordWhere(useBlock(), config.source);
  const { getToken } = useSession();
  const role = readRole(config, rolesOf(getToken()));
  if (role === undefined) return <NoReadRole title={config.title} />;
  return (
    <Stack>
      <PageHeader title={config.title} />
      <CatalogTable
        config={config}
        label={config.title}
        path={basePath}
        state={state}
        onChange={setState}
        {...listViews(config)}
        fixed={fixed}
        role={role}
      />
    </Stack>
  );
}

/**
 * Danh sách ngoài cùng, trạng thái trên thanh địa chỉ. Có điều kiện có tên (?preset=, ADR 0072) thì điều kiện của nó
 * thành điều kiện cố định và vai trò của nó đi kèm mọi lần đọc, kể cả khi xuất. Vai trò của điều kiện khác vai trò
 * đọc của danh mục thì chỉ dạng bảng, không dẫn tới chi tiết: Kanban, Lịch và màn hình chi tiết đọc bằng vai trò đọc
 * của danh mục, có thể thấy ít dòng hơn.
 */
function RootList({ config, basePath, app }: Pick<Props, "config" | "basePath" | "app">) {
  const [params, setParams] = useSearchParams();
  const { getToken } = useSession();
  const state = readState(params);
  const drill = activePreset(config, state);
  const roles = rolesOf(getToken());
  const role = readRole(config, roles);
  const allowed = drill ? roles.includes(drill.role) : role !== undefined;
  const special = drill !== undefined && drill.role !== (role ?? DEFAULT_ROLE);
  const change = (next: ListState) => setParams(writeState(next));
  return (
    <Stack>
      {/* Nút xuất chỉ ở danh sách ngoài cùng; bảng đối tượng con trong màn hình chi tiết không xuất (ADR 0052). */}
      <PageHeader
        title={config.title}
        description={config.description}
        action={
          <Group gap="xs">
            <CreateActions app={app} actions={config.list.actions} />
            {allowed && <CatalogExport config={config} state={state} drill={drill} role={role} />}
          </Group>
        }
      />
      {!drill && !allowed && <NoReadRole title={config.title} />}
      {drill && (
        <CatalogPreset
          drill={drill}
          allowed={allowed}
          unlinked={special}
          onClear={() => change({ ...state, preset: undefined, page: 0 })}
        />
      )}
      {allowed && (
        <CatalogTable
          config={config}
          label={config.title}
          path={basePath}
          state={state}
          onChange={change}
          {...(special ? {} : listViews(config))}
          fixed={drill?.where}
          role={role}
          drill={drill && { role: drill.role, linked: !special }}
        />
      )}
    </Stack>
  );
}

export function Catalog({ config, basePath, app, item }: Props) {
  const { pathname } = useLocation();
  const block = useBlock();
  const problems = [...configProblems(config), ...viewProblems(config), ...presetProblems(config)];
  if (problems.length > 0) {
    return <ConfigProblems title="Cấu hình danh mục sai" problems={problems} />;
  }
  if (block) return <BlockList config={config} basePath={basePath} />;
  // Đọc địa chỉ thô của trình duyệt thay vì tham số của router: router đổi %2F thành / trước khi trả tham số, nên
  // một khóa chứa dấu / sẽ bị hiểu thành hai đoạn đường dẫn.
  const segments = pathname.slice(basePath.length).split("/").filter(Boolean).map(decodeURIComponent);
  if (segments.length === 0) return <RootList config={config} basePath={basePath} app={app} />;
  const steps = resolvePath(config, segments);
  if (!steps) {
    return (
      <Alert color="yellow" title="Không có trang này">
        Đường dẫn không khớp với cấu hình của danh mục. Mở lại danh mục từ menu.
      </Alert>
    );
  }
  // Mỗi dòng một cây riêng: chuyển sang dòng khác thì trạng thái tìm, lọc, trang của các bảng con bắt đầu lại.
  return <CatalogRecord key={pathname} config={config} basePath={basePath} steps={steps} app={app} item={item} />;
}
