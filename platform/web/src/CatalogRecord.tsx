// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình chi tiết của thành phần danh mục: mọi trường của một dòng theo thứ tự gói khai, xếp thành lưới ô (ADR
// 0050), khối của gói gắn với dòng (detail.blocks, ADR 0068, RecordBlocks.tsx), số đo của thiết bị gắn với dòng
// (detail.device, ADR 0105, CatalogDevice.tsx), bảng của từng loại đối tượng con (detail.children) kèm nút thêm dòng
// con và nút nạp từ tệp (ADR 0064), nút sửa dòng (detail.edit, ADR 0054, CatalogEdit.tsx), nút khởi tạo quy trình
// (detail.actions), tài liệu đính kèm (detail.documents) và đường về các đối tượng cha. Catalog.tsx mở màn hình
// này sau khi đã kiểm cấu hình và đọc đường dẫn thành các chặng từ đối tượng ngoài cùng tới dòng đang xem. Màn hình
// một việc vẽ lại phần chỉ đọc của chi tiết (embedded) để người làm bước thấy bản ghi mà không phải rời việc
// (TaskRecord.tsx, ADR 0111).

import { Alert, Anchor, Box, Breadcrumbs, Group, Paper, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { useQuery } from "urql";
import { CatalogActions } from "./CatalogActions";
import { CatalogDevice } from "./CatalogDevice";
import { CatalogDocuments } from "./CatalogDocuments";
import { CatalogEdit } from "./CatalogEdit";
import { CatalogForm } from "./CatalogForm";
import { CatalogImport } from "./CatalogImport";
import { NoReadRole } from "./CatalogPreset";
import { CellValue } from "./CatalogRows";
import { CatalogTable } from "./CatalogTable";
import { CatalogText } from "./CatalogText";
import {
  type CatalogConfig,
  type Child,
  display,
  fieldOf,
  fieldValue,
  keyOf,
  type Row,
  type Step,
  titleField,
} from "./catalog";
import { readContext, readRole } from "./catalogPresets";
import { chainQuery, chainVariables, emptyState } from "./catalogQuery";
import { customValue, displayField, withCustomColumn } from "./customFields";
import { rolesOf } from "./menu";
import { PageHeader } from "./PageHeader";
import { RecordBlocks } from "./RecordBlocks";
import { ErrorNotice, Loading } from "./States";
import { useSession } from "./session";
import { useCustomFields } from "./useCustomFields";
import { useUnmasked } from "./useUnmasked";

/** Tiêu đề của một dòng theo cấu hình; trường tiêu đề trống thì dùng giá trị khóa. */
function titleOf(step: Step, row: Row): string {
  const field = fieldOf(step.node, titleField(step.node));
  return (field && display(field, row[field.name])) || step.key;
}

type ChildrenProps = {
  child: Child;
  path: string;
  parentKey: unknown;
  parent: { label: string; text: string };
  /** Vai trò đọc của danh mục: bảng con đọc bằng cùng vai trò với dòng cha, không thì thấy ít dòng hơn */
  role?: string;
};

/** Ô chỉ đọc của biểu mẫu thêm dòng con: tên bảng cha làm nhãn, giá trị của trường add.parent (bỏ trống là tiêu đề). */
function parentShown(step: Step, child: Child, row: Row, label: string) {
  const name = child.add?.parent ?? titleField(step.node);
  const field = fieldOf(step.node, name);
  const value = fieldValue(row, name);
  return { label, text: (field ? display(field, value) : String(value ?? "")) || step.key };
}

function Children({ child, path, parentKey, parent, role }: ChildrenProps) {
  const [state, setState] = useState(emptyState);
  // Dựng lại bảng sau khi thêm dòng: bảng đang trống không mang kiểu của bảng con trong kết quả, nên urql không tự
  // biết phải đọc lại, và lời "chưa có dòng nào" sẽ còn đó dù vừa thêm.
  const [added, setAdded] = useState(0);
  return (
    <Stack gap="xs">
      <Group justify="space-between" align="flex-start">
        <Title order={2} size="h4">
          {child.label}
        </Title>
        <Group align="flex-start">
          {child.import && (
            <CatalogImport
              id={child.id}
              config={child.import}
              table={child.source}
              via={child.via}
              parentKey={parentKey}
              onSaved={() => setAdded((count) => count + 1)}
            />
          )}
          {child.add && (
            <CatalogForm
              label={child.add.label}
              form={child.add.form}
              target={{ kind: "insert", via: child.via, parentKey, shown: parent }}
              onSaved={() => setAdded((count) => count + 1)}
            />
          )}
        </Group>
      </Group>
      <CatalogTable
        key={added}
        config={child}
        label={child.label}
        path={path}
        state={state}
        onChange={setState}
        fixed={{ [child.via]: { _eq: parentKey } }}
        role={role}
      />
    </Stack>
  );
}

type Props = {
  config: CatalogConfig;
  basePath: string;
  /** Các chặng từ đối tượng ngoài cùng tới dòng đang xem; chặng cuối là dòng này */
  steps: Step[];
  app: string;
  item: string;
  /**
   * Vẽ trong màn hình khác, ví dụ màn hình một việc (step.record.show, ADR 0111): không có tiêu đề trang, nút quy trình,
   * nút sửa, khối và bảng con, chỉ trường, chữ dài, số đo thiết bị, tài liệu và liên kết tới trang đầy đủ của dòng.
   */
  embedded?: boolean;
};

export function CatalogRecord({ config, basePath, steps, app, item, embedded = false }: Props) {
  const current = steps[steps.length - 1];
  if (!current) throw new Error("CatalogRecord cần ít nhất một chặng");
  const custom = useCustomFields(current.node.source);
  // Đọc dòng bằng vai trò đọc của danh mục, cùng vai trò với danh sách đã dẫn tới đây (catalogPresets.ts).
  const { getToken } = useSession();
  const role = readRole(config, rolesOf(getToken()));
  const context = useMemo(() => readContext(role), [role]);
  const [{ data, fetching, error }, reload] = useQuery<Record<string, Row[]>>({
    query: chainQuery(steps, withCustomColumn([], custom.fields)),
    variables: chainVariables(steps),
    context,
    // Hiện ngay kết quả đã tải rồi đọc lại từ máy chủ, để dòng vừa đổi ở nơi khác không hiện bản cũ mãi.
    requestPolicy: "cache-and-network",
    // Chờ định nghĩa trường tùy chỉnh để biết có đọc cột `custom` không (ADR 0059).
    pause: !custom.settled || role === undefined,
  });
  // Trường dữ liệu cá nhân của dòng đang xem: bản gốc cho người xem được đọc nó (ADR 0094). Gọi trước mọi lần trả
  // sớm vì là hook.
  const found = data?.[`s${steps.length - 1}`]?.[0];
  const [unmasked] = useUnmasked(
    current.node,
    found ? [found] : [],
    current.node.fields.map((field) => field.name),
  );
  if (role === undefined) return <NoReadRole title={config.title} />;
  if (error) {
    return (
      <ErrorNotice
        title="Không tải được dữ liệu"
        error={error}
        onRetry={() => reload({ requestPolicy: "network-only" })}
      />
    );
  }
  if (!data && (fetching || !custom.settled)) return <Loading />;
  const rows = steps.map((_, index) => data?.[`s${index}`]?.[0]);
  const row = unmasked ?? rows[rows.length - 1];
  if (!row || rows.some((found) => found === undefined)) {
    return (
      <Stack align="flex-start">
        <Alert color="yellow" title="Không tìm thấy dòng này">
          Dòng đã bị xóa, đường dẫn sai, hoặc dòng thuộc đơn vị khác.
        </Alert>
        <Anchor component={Link} to={basePath}>
          Về {config.title}
        </Anchor>
      </Stack>
    );
  }
  const node = current.node;
  // Tên của loại đối tượng đang xem: tiêu đề danh mục ở chặng đầu, nhãn của bảng con ở các chặng sau.
  const label = steps.length === 1 ? config.title : ((node as Child).label ?? config.title);
  const here = `${basePath}/${current.path}`;

  return (
    <Stack>
      {embedded ? (
        <Group justify="space-between" align="baseline" gap="xs">
          <Title order={2} size="h5">
            {label}: {titleOf(current, row)}
          </Title>
          <Anchor component={Link} to={here} size="sm">
            Mở trang đầy đủ
          </Anchor>
        </Group>
      ) : (
        <PageHeader
          before={
            <Breadcrumbs>
              <Anchor component={Link} to={basePath}>
                {config.title}
              </Anchor>
              {steps.slice(0, -1).map((step, index) => (
                <Anchor key={step.path} component={Link} to={`${basePath}/${step.path}`}>
                  {titleOf(step, rows[index] ?? {})}
                </Anchor>
              ))}
            </Breadcrumbs>
          }
          title={titleOf(current, row)}
          action={
            <Group align="flex-start">
              <CatalogActions node={node} row={row} />
              <CatalogEdit
                node={node}
                row={row}
                onSaved={() => reload({ requestPolicy: "network-only" })}
                // Nút đầu của màn hình chi tiết là nút chính (ADR 0047): không có nút quy trình nào thì là nút sửa.
                primary={(node.detail?.actions ?? []).length === 0}
              />
            </Group>
          }
        />
      )}
      {/* Mỗi trường một ô (ADR 0050): danh sách định nghĩa để trình đọc màn hình đọc nhãn rồi giá trị như bảng dọc cũ. */}
      <SimpleGrid component="dl" cols={embedded ? { base: 1, sm: 2 } : { base: 1, sm: 2, lg: 3 }} spacing="sm" m={0}>
        {/* Trường của detail.text hiện riêng bên dưới, nguyên các dòng; trong ô lưới nó mất xuống dòng. */}
        {node.fields
          .filter((field) => field.name !== node.detail?.text?.field)
          .map((field) => (
            <Paper key={field.name} withBorder radius="md" px="md" py="sm">
              <Text component="dt" size="sm" c="dimmed">
                {field.label}
              </Text>
              <Box component="dd" m={0} mt={4} fw={600} style={{ overflowWrap: "anywhere" }}>
                <CellValue field={field} value={fieldValue(row, field.name)} />
              </Box>
            </Paper>
          ))}
        {custom.fields.map((field) => (
          <Paper key={`custom.${field.code}`} withBorder radius="md" px="md" py="sm">
            <Text component="dt" size="sm" c="dimmed">
              {field.label}
            </Text>
            <Box component="dd" m={0} mt={4} fw={600} style={{ overflowWrap: "anywhere" }}>
              <CellValue field={displayField(field)} value={customValue(row, field.code)} />
            </Box>
          </Paper>
        ))}
      </SimpleGrid>
      {node.detail?.text && (
        <CatalogText
          block={node.detail.text}
          value={fieldValue(row, node.detail.text.field)}
          recordKey={row[keyOf(node)]}
        />
      )}
      {node.detail?.device && (
        <CatalogDevice block={node.detail.device} value={fieldValue(row, node.detail.device.field)} />
      )}
      {!embedded && node.detail?.blocks && (
        <RecordBlocks
          blocks={node.detail.blocks}
          record={{ app, item, source: node.source, key: keyOf(node), id: row[keyOf(node)], row }}
        />
      )}
      {node.detail?.documents && (
        <CatalogDocuments config={node.detail.documents} recordKey={row[keyOf(node)]} role={role} />
      )}
      {(embedded ? [] : (node.detail?.children ?? [])).map((child) => (
        <Children
          key={child.id}
          child={child}
          path={`${here}/${child.id}`}
          parentKey={row[keyOf(node)]}
          parent={parentShown(current, child, row, label)}
          role={role}
        />
      ))}
    </Stack>
  );
}
