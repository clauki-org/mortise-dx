// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Hai cách vẽ các dòng đã tải của một danh sách danh mục (ADR 0050): bảng và thẻ. CatalogTable.tsx giữ trạng thái,
// truy vấn, ô tìm, ô lọc và phân trang, rồi chọn một trong hai; ở đây chỉ vẽ, không gọi mạng, nên kiểm được bằng
// react-dom/server. Cả hai cách lấy cột từ list.columns, cột đầu là liên kết tới màn hình chi tiết, giá trị có tone
// thành nhãn StatusBadge có chữ.

import {
  Anchor,
  Box,
  Group,
  Paper,
  SegmentedControl,
  Select,
  SimpleGrid,
  Table,
  Text,
  UnstyledButton,
} from "@mantine/core";
import { Link } from "react-router";
import type { RowStatus } from "./CatalogStatus";
import { type CatalogNode, display, type Field, fieldValue, keyOf, type Row, type Sort, toneOf } from "./catalog";
import { sortable } from "./catalogQuery";
import type { StatusLabel } from "./catalogStatus";
import { VIEW_LABELS, type View } from "./catalogViews";
import { type CustomField, customValue, displayField } from "./customFields";
import { personName } from "./directory";
import { rowPath } from "./menu";
import { StatusBadge } from "./StatusBadge";
import { Blank, keepTogether, TableScroll } from "./TableScroll";
import { useDirectory } from "./useDirectory";

/** Một giá trị của dòng: nhãn có màu khi gói khai tone cho lựa chọn đó, không thì chữ, trống thì chữ mờ "Chưa có". */
export function CellValue({ field, value }: { field: Field; value: unknown }) {
  if (field.person) return <PersonValue field={field} value={value} />;
  const text = display(field, value);
  if (text === "") return <Blank />;
  const tone = toneOf(field, value);
  return tone ? <StatusBadge tone={tone}>{text}</StatusBadge> : text;
}

/** Ô của trường người (`person`): họ tên trong danh bạ đơn vị, không có thì tên đăng nhập đã lưu. */
function PersonValue({ field, value }: { field: Field; value: unknown }) {
  const directory = useDirectory();
  return <CellValue field={{ ...field, person: undefined }} value={personName(directory, value)} />;
}

/**
 * Ô tiến độ hồ sơ (ADR 0110): nhãn có màu. Lúc đang tải hay tải lỗi thì nói rõ như vậy: ô trống lúc đó đọc thành
 * "chưa có hồ sơ", sai với dòng đã có.
 */
function StatusCell({ status, rowKey }: { status: RowStatus; rowKey: string }) {
  if (!status.labels) {
    return (
      <Text span size="sm" c="dimmed">
        {status.failed ? "Không rõ" : "Đang tải"}
      </Text>
    );
  }
  const found: StatusLabel | undefined = status.labels.get(rowKey);
  if (!found) return <Blank />;
  return found.tone ? <StatusBadge tone={found.tone}>{found.label}</StatusBadge> : found.label;
}

type RowsProps = {
  config: CatalogNode;
  /** Các trường của list.columns theo thứ tự khai; trường đầu là liên kết tới màn hình chi tiết */
  columns: Field[];
  rows: Row[];
  /** Đường dẫn của danh sách; màn hình chi tiết của một dòng là `${path}/${khóa}` */
  path: string;
  /** Trường tùy chỉnh của bảng (ADR 0059), hiện sau các cột của gói; giá trị đọc từ cột `custom` của dòng */
  custom?: CustomField[];
  /**
   * Cột đầu dẫn tới chi tiết; false khi danh sách đọc bằng vai trò khác vai trò mà chi tiết đọc (điều kiện có tên,
   * ADR 0072): liên kết lúc đó mở ra "không tìm thấy" với dòng người xem không được giao.
   */
  linked?: boolean;
  /** Cột tiến độ hồ sơ, đứng ngay sau cột đầu; không tìm, lọc hay sắp theo nó (ADR 0110) */
  status?: RowStatus;
};

// Khóa React của cột tùy chỉnh: mã có thể trùng tên một cột của gói (ví dụ "name").
const customKey = (field: CustomField) => `custom.${field.code}`;

/** Chữ của liên kết ở cột đầu; giá trị trống thì dùng khóa để dòng vẫn mở được. */
export function linkText(config: CatalogNode, field: Field, row: Row): { key: string; text: string } {
  const key = String(row[keyOf(config)]);
  return { key, text: display(field, row[field.name]) || key };
}

/** Chữ của cột đầu: liên kết tới chi tiết, hay chữ đậm cùng cỡ khi danh sách không dẫn tới chi tiết. */
function FirstText({ to, text, linked, size }: { to: string; text: string; linked: boolean; size?: string }) {
  const weight = size ? 800 : 600;
  if (!linked) {
    return (
      <Text span fw={weight} fz={size}>
        {text}
      </Text>
    );
  }
  return (
    <Anchor component={Link} to={to} fw={weight} fz={size}>
      {text}
    </Anchor>
  );
}

type TableProps = RowsProps & {
  label: string;
  sort: Required<Sort>;
  onSort: (field: Field) => void;
};

export function RowsTable(props: TableProps) {
  const { config, columns, rows, path, label, sort, onSort, custom = [], linked = true, status } = props;
  const [head, ...tail] = columns;
  const sortHeader = (field: Field) => {
    const sorted = sort.field === field.name;
    return (
      <Table.Th
        key={field.name}
        ta={field.type === "number" ? "right" : undefined}
        aria-sort={sorted ? (sort.direction === "asc" ? "ascending" : "descending") : undefined}
      >
        {/* Nút không viền, không đệm: tiêu đề thẳng hàng với giá trị trong cột. Cột qua quan hệ không xếp được nên
            tiêu đề là chữ, không phải nút. */}
        {sortable(field.name) ? (
          <UnstyledButton fw={600} fz="sm" onClick={() => onSort(field)} title="Sắp xếp theo cột này">
            {field.label}
            {/* Mũi tên chỉ lặp lại điều aria-sort đã nói cho trình đọc màn hình. */}
            {sorted && <span aria-hidden="true">&nbsp;{sort.direction === "asc" ? "↑" : "↓"}</span>}
          </UnstyledButton>
        ) : (
          <Text component="span" fw={600} fz="sm">
            {field.label}
          </Text>
        )}
      </Table.Th>
    );
  };
  return (
    <TableScroll label={label} minWidth={480}>
      <Table highlightOnHover verticalSpacing="sm" horizontalSpacing="md">
        <Table.Thead>
          <Table.Tr>
            {head && sortHeader(head)}
            {status && (
              // Không sắp theo tiến độ: cột không có trong bảng của gói, tiêu đề là chữ, không phải nút.
              <Table.Th>
                <Text component="span" fw={600} fz="sm">
                  {status.title}
                </Text>
              </Table.Th>
            )}
            {tail.map(sortHeader)}
            {/* Không sắp theo trường tùy chỉnh (ADR 0059): tiêu đề là chữ, không phải nút. */}
            {custom.map((field) => (
              <Table.Th key={customKey(field)} ta={field.kind === "number" ? "right" : undefined}>
                <Text component="span" fw={600} fz="sm">
                  {field.label}
                </Text>
              </Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => {
            const [first, ...rest] = columns;
            if (!first) return null;
            const { key, text } = linkText(config, first, row);
            return (
              <Table.Tr key={key}>
                <Table.Td
                  ta={first.type === "number" ? "right" : undefined}
                  style={keepTogether(text) ? { whiteSpace: "nowrap" } : undefined}
                >
                  <FirstText to={rowPath(path, key)} text={text} linked={linked} />
                </Table.Td>
                {status && (
                  <Table.Td style={{ whiteSpace: "nowrap" }}>
                    <StatusCell status={status} rowKey={key} />
                  </Table.Td>
                )}
                {rest.map((field) => {
                  const value = fieldValue(row, field.name);
                  const shown = display(field, value);
                  return (
                    <Table.Td
                      key={field.name}
                      ta={field.type === "number" ? "right" : undefined}
                      style={keepTogether(shown) ? { whiteSpace: "nowrap" } : undefined}
                    >
                      <CellValue field={field} value={value} />
                    </Table.Td>
                  );
                })}
                {custom.map((field) => (
                  <Table.Td key={customKey(field)} ta={field.kind === "number" ? "right" : undefined}>
                    <CellValue field={displayField(field)} value={customValue(row, field.code)} />
                  </Table.Td>
                ))}
              </Table.Tr>
            );
          })}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}

/**
 * Mỗi dòng một thẻ: cột đầu là liên kết như ở bảng (cùng tên truy cập, nên đường đi bằng bàn phím và e2e không đổi),
 * các cột sau là cặp nhãn, giá trị. Thẻ là mục của một danh sách để trình đọc màn hình báo số thẻ; không có nút riêng
 * để mở, vì liên kết đã mở được và thêm nút là thêm một điểm dừng Tab cho mỗi dòng.
 */
export function RowsCards({ config, columns, rows, path, custom = [], linked = true, status }: RowsProps) {
  const [first, ...rest] = columns;
  if (!first) return null;
  return (
    <SimpleGrid component="ul" cols={{ base: 1, sm: 2, lg: 3 }} spacing="md" p={0} m={0} style={{ listStyle: "none" }}>
      {rows.map((row) => {
        const { key, text } = linkText(config, first, row);
        return (
          <Paper component="li" key={key} withBorder radius="md" p="md">
            <FirstText to={rowPath(path, key)} text={text} linked={linked} size="lg" />
            <Box component="dl" m={0} mt="sm">
              {status && (
                <Box mt="xs">
                  <Text component="dt" size="sm" c="dimmed">
                    {status.title}
                  </Text>
                  <Box component="dd" m={0}>
                    <StatusCell status={status} rowKey={key} />
                  </Box>
                </Box>
              )}
              {rest.map((field) => (
                <Box key={field.name} mt="xs">
                  <Text component="dt" size="sm" c="dimmed">
                    {field.label}
                  </Text>
                  <Box component="dd" m={0}>
                    <CellValue field={field} value={fieldValue(row, field.name)} />
                  </Box>
                </Box>
              ))}
              {custom.map((field) => (
                <Box key={customKey(field)} mt="xs">
                  <Text component="dt" size="sm" c="dimmed">
                    {field.label}
                  </Text>
                  <Box component="dd" m={0}>
                    <CellValue field={displayField(field)} value={customValue(row, field.code)} />
                  </Box>
                </Box>
              ))}
            </Box>
          </Paper>
        );
      })}
    </SimpleGrid>
  );
}

type ControlsProps = {
  columns: Field[];
  /** Kiểu vẽ được, theo thứ tự hiện; bảng và thẻ luôn có, Kanban và Lịch khi cấu hình khai (ADR 0066) */
  views: View[];
  view: View;
  sort: Required<Sort>;
  onView: (view: View) => void;
  onSort: (sort: Sort) => void;
};

/**
 * Nút chọn kiểu và ô "Sắp theo". Ô sắp xếp chỉ hiện ở dạng thẻ và Kanban, vì dạng bảng sắp bằng tiêu đề cột và lịch
 * xếp theo ngày; cùng một thứ tự của trạng thái danh sách, nên thứ tự do máy chủ xếp và giữ nguyên khi chuyển dạng.
 */
export function ViewControls({ columns, views, view, sort, onView, onSort }: ControlsProps) {
  const options = columns.flatMap((field) => [
    { value: field.name, label: `${field.label}, tăng dần` },
    { value: `-${field.name}`, label: `${field.label}, giảm dần` },
  ]);
  return (
    <Group gap="sm" ml="auto">
      {(view === "cards" || view === "kanban") && (
        <Select
          label="Sắp theo"
          // Nhãn đứng cạnh ô, không đứng trên: nhãn trên ô lơ lửng cao hơn nút chọn kiểu cùng hàng.
          styles={{
            root: { display: "flex", alignItems: "center", gap: "var(--mantine-spacing-xs)" },
            label: { whiteSpace: "nowrap" },
          }}
          data={options}
          value={`${sort.direction === "desc" ? "-" : ""}${sort.field}`}
          allowDeselect={false}
          onChange={(value) =>
            value && onSort({ field: value.replace(/^-/, ""), direction: value.startsWith("-") ? "desc" : "asc" })
          }
        />
      )}
      {/* Nhóm nút chọn một (radiogroup): một điểm dừng Tab, phím mũi tên đổi lựa chọn, tên nhóm đọc được. Một kiểu
          thì không có gì để chọn (điện thoại bỏ kiểu bảng). */}
      {views.length > 1 && (
        <SegmentedControl
          aria-label="Kiểu hiển thị"
          data={views.map((value) => ({ value, label: VIEW_LABELS[value] }))}
          value={view}
          onChange={(value) => onView(views.find((candidate) => candidate === value) ?? "table")}
        />
      )}
    </Group>
  );
}
