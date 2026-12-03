// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần vẽ của bảng điều hành, nhận dòng đã đọc làm tham số, không gọi mạng: thẻ số (cỡ lớn ở khối chính, màu và chữ
// mức độ theo khai báo của gói, vòng đo ở DashboardGauge.tsx), biểu đồ cột ngang có số trên từng thanh và thang chung,
// bảng số liệu thu gọn, và mục "Xem cách tính" gồm cách tính cùng nguyên văn câu truy vấn đã gửi (ADR 0033, 0045,
// 0049). Tách khỏi DashboardPanel.tsx (đọc dữ liệu) để kiểm thử được
// cách vẽ bằng react-dom/server. Ở đây không có tên bảng hay chữ của một lĩnh vực nào.

import { Alert, Anchor, Box, Code, Flex, Group, Paper, SimpleGrid, Stack, Table, Text } from "@mantine/core";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { GaugeView } from "./DashboardGauge";
import { cardLevel } from "./dashboardBento";
import {
  barMarks,
  type Card,
  type Chart,
  categoryText,
  columnsOf,
  type Gauge,
  NO_DATA,
  nothingToDraw,
  numberText,
  type Panel,
  type PanelQuery,
  panelRole,
  type Row,
  scaleTop,
  sentText,
  sourceKind,
} from "./dashboardConfig";
import { StatusBadge } from "./StatusBadge";
import { TONE_COLOR } from "./tones";

const swatch = (color: string) => `var(--mantine-color-${color}-6)`;

/**
 * Nhãn của một nhóm thanh: nhãn trong choices; không có thì mã máy đổi thành "<nhãn trục> <số thứ tự>", mã gốc vẫn
 * nằm trong bảng số liệu thu gọn.
 */
function axisText(chart: Chart, value: unknown, index: number, ordinal: boolean): string {
  const text = categoryText(chart, value);
  const named = chart.x.choices?.some((choice) => choice.value === String(value));
  return ordinal && !named ? `${chart.x.label} ${index + 1}` : text;
}

/** Phần phụ thu gọn: mở bằng chuột hay bàn phím (phần tử details của trình duyệt), đóng sẵn. */
function Disclosure({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box component="details">
      <Box component="summary" style={{ cursor: "pointer" }}>
        <Text span size="sm" fw={500}>
          {label}
        </Text>
      </Box>
      <Stack gap={4} mt="xs">
        {children}
      </Stack>
    </Box>
  );
}

// Chữ của thẻ là nhãn, rồi số liền đơn vị trong một phần tử: tìm "1.234 m²" trên trang thì khớp đúng một số. Thẻ có
// mức độ thì viền và số mang màu của nghĩa (tones.ts, chữ màu đó đạt AA trên nền trắng theo theme.test.tsx) và luôn có
// chữ của mức đó, nên màu không là tín hiệu duy nhất.
// Thẻ có bản ghi nguồn (ADR 0072) thì con số là liên kết tới danh sách các dòng tạo nên nó; chữ của thẻ không đổi, tên
// liên kết nói rõ bấm vào được gì.
function CardBox({ card, row, large, to }: { card: Card; row: Row; large: boolean; to?: string }) {
  const text = numberText(row[card.column], card.format);
  const level = cardLevel(card, row[card.column]);
  const color = level && `var(--mantine-color-${TONE_COLOR[level.tone]}-light-color)`;
  return (
    <Paper
      withBorder
      radius="md"
      p="md"
      role="group"
      aria-label={card.label}
      style={color ? { borderColor: color } : undefined}
    >
      <Stack gap={4} align="flex-start">
        <Text size="sm">{card.label}</Text>
        {/* Số và đơn vị luôn cùng một dòng: "580" một dòng, "m²" dòng dưới thì đọc như hai giá trị. */}
        <Text fz={large ? "h1" : "xl"} fw={800} lh={1.2} c={color} style={{ whiteSpace: "nowrap" }}>
          {to && text !== NO_DATA ? (
            <Anchor
              component={Link}
              to={to}
              inherit
              c="inherit"
              underline="always"
              aria-label={`${card.label}: ${text}${card.unit ? ` ${card.unit}` : ""}, xem danh sách`}
            >
              {text}
              {card.unit ? ` ${card.unit}` : ""}
            </Anchor>
          ) : (
            <>
              {text}
              {card.unit && text !== NO_DATA ? ` ${card.unit}` : ""}
            </>
          )}
        </Text>
        {level && <StatusBadge tone={level.tone}>{level.label}</StatusBadge>}
      </Stack>
    </Paper>
  );
}

/**
 * Thẻ số cần đúng một dòng: không dòng là chưa có số liệu (`empty`); nhiều dòng là cấu hình sai, không chọn đại một
 * dòng. `large` là thẻ của khối chính; `columns` là số cột thẻ trên màn hình rộng, theo bề rộng của khối chứ không
 * theo màn hình, để khối một phần tư hàng không chia thẻ thành cột hẹp. Có `gauge` thì vòng đo đứng trước các thẻ.
 */
export function CardsView({
  cards,
  rows,
  empty = NO_DATA,
  large = false,
  columns = Math.min(cards.length, 4),
  gauge,
  cardLink,
}: {
  cards: Card[];
  rows: Row[];
  empty?: string;
  large?: boolean;
  columns?: number;
  gauge?: Gauge;
  /** Địa chỉ danh sách bản ghi nguồn của một thẻ (card.source, ADR 0072); undefined thì số chỉ là chữ */
  cardLink?: (card: Card) => string | undefined;
}) {
  const [row] = rows;
  if (!row) return <Text>{empty}.</Text>;
  if (rows.length > 1) {
    return (
      <Alert color="red" title="Cấu hình khối sai">
        Nguồn trả nhiều hơn một dòng, mà thẻ số cần đúng một dòng. Báo bộ phận kỹ thuật sửa cấu hình của khối để nguồn
        chỉ trả một dòng, hoặc đổi khối sang biểu đồ.
      </Alert>
    );
  }
  const grid = (
    // Lưới thẻ cần ít nhất 20rem cạnh vòng đo, không đủ thì xuống dưới vòng đo: hai cột thẻ hẹp hơn thì số lớn như
    // "1.000 m²" không vừa một dòng.
    <SimpleGrid cols={{ base: 1, xs: Math.min(columns, 2), lg: columns }} style={{ flex: "1 1 20rem", minWidth: 0 }}>
      {cards.map((card) => (
        <CardBox key={card.column + card.label} card={card} row={row} large={large} to={cardLink?.(card)} />
      ))}
    </SimpleGrid>
  );
  if (!gauge) return grid;
  return (
    <Flex gap="md" wrap="wrap" align="center" justify="center">
      <GaugeView gauge={gauge} cards={cards} row={row} />
      {grid}
    </Flex>
  );
}

// Cột trái là thanh, cột phải là số của thanh; thang ở dòng cuối nằm đúng dưới cột thanh.
const BAR_GRID = { display: "grid", gridTemplateColumns: "minmax(0, 1fr) auto", columnGap: 8, alignItems: "center" };

function Bars({ chart, rows, ordinal }: { chart: Chart; rows: Row[]; ordinal: boolean }) {
  const marks = barMarks(chart, rows);
  // Thanh và số cạnh thanh để nhìn nhanh; trình đọc màn hình đọc bảng số liệu ngay dưới, nên phần này ẩn khỏi nó.
  return (
    <Stack gap="sm" aria-hidden>
      {chart.y.length > 1 ? (
        <Group gap="md">
          {chart.y.map((series) => (
            <Group key={series.column} gap={6}>
              <Box w={12} h={12} style={{ background: swatch(series.color), borderRadius: 2 }} />
              <Text size="sm">{series.label}</Text>
            </Group>
          ))}
        </Group>
      ) : (
        <Text size="sm">{chart.y[0]?.label}</Text>
      )}
      {/* Mọi nhóm và thang chung một lưới: cột số rộng theo số dài nhất của cả biểu đồ, nên mọi thanh và thang có
          cùng bề rộng; tách mỗi nhóm một lưới thì cùng giá trị mà thanh dài khác nhau. */}
      <Box style={{ ...BAR_GRID, rowGap: 2 }}>
        {rows.map((row, index) => (
          // Dòng không có khóa riêng (view tổng hợp có thể không có cột id); thứ tự đã cố định bằng order_by.
          // biome-ignore lint/suspicious/noArrayIndexKey: xem chú thích trên
          <Box key={index} style={{ display: "contents" }}>
            <Text size="sm" mt={index > 0 ? "xs" : 0} style={{ gridColumn: "1 / -1" }}>
              {axisText(chart, row[chart.x.column], index, ordinal)}
            </Text>
            {chart.y.map((series, at) => {
              const mark = marks[index]?.[at];
              return (
                <Box key={series.column} style={{ display: "contents" }}>
                  <Box h={12}>
                    {mark?.drawn && (
                      // Số 0 vẫn có vạch 2px để người xem thấy dòng có số, không phải thiếu dòng.
                      <Box
                        h={12}
                        style={{
                          width: `max(${mark.percent}%, 2px)`,
                          background: swatch(series.color),
                          borderRadius: "0 4px 4px 0",
                        }}
                      />
                    )}
                  </Box>
                  <Text size="xs" ta="right">
                    {mark?.text}
                  </Text>
                </Box>
              );
            })}
          </Box>
        ))}
        <Group
          justify="space-between"
          mt={4}
          pt={2}
          style={{ gridColumn: 1, borderTop: "1px solid var(--mantine-color-default-border)" }}
        >
          <Text size="xs">0</Text>
          <Text size="xs">{numberText(scaleTop(chart, rows))}</Text>
        </Group>
      </Box>
    </Stack>
  );
}

/** Tên nhóm ở bảng số liệu: liên kết chung tới chi tiết dòng khi khối khai chart.record (ADR 0068). */
function RowName({ text, to }: { text: string; to?: string }) {
  if (!to) return <>{text}</>;
  return (
    <Anchor component={Link} to={to}>
      {text}
    </Anchor>
  );
}

/**
 * Biểu đồ cột ngang và bảng số liệu của nó. Bảng là bản đọc được của biểu đồ, luôn có trong trang, thu gọn trong
 * "Xem bảng số liệu" vì các thanh đã ghi số.
 */
export function ChartView({
  chart,
  rows,
  title,
  empty = NO_DATA,
  ordinal = false,
  rowLink,
}: {
  chart: Chart;
  rows: Row[];
  title: string;
  empty?: string;
  /** Giá trị trục là mã máy (ví dụ mã entity): thanh ghi số thứ tự thay cho mã khi choices không có nhãn */
  ordinal?: boolean;
  /** Địa chỉ chi tiết dòng của một dòng số liệu (chart.record, ADR 0068); undefined thì tên nhóm chỉ là chữ */
  rowLink?: (row: Row) => string | undefined;
}) {
  if (rows.length === 0) return <Text>{empty}.</Text>;
  return (
    <Stack gap="sm">
      {nothingToDraw(chart, rows) ? <Text>{empty}.</Text> : <Bars chart={chart} rows={rows} ordinal={ordinal} />}
      <Disclosure label="Xem bảng số liệu">
        {/* Bảng hẹp thì cuộn ngang trong khung này; khung nhận focus để người dùng bàn phím cuộn được. */}
        <Box tabIndex={0} role="group" aria-label={`Bảng số liệu của biểu đồ "${title}"`} style={{ overflowX: "auto" }}>
          <Table captionSide="top">
            <Table.Caption>Số liệu của biểu đồ "{title}"</Table.Caption>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{chart.x.label}</Table.Th>
                {chart.y.map((series) => (
                  <Table.Th key={series.column}>{series.label}</Table.Th>
                ))}
                {(chart.details ?? []).map((detail) => (
                  <Table.Th key={detail.column}>{detail.label}</Table.Th>
                ))}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row, index) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: như ở Bars, dòng không có khóa riêng
                <Table.Tr key={index}>
                  <Table.Th scope="row">
                    <RowName text={categoryText(chart, row[chart.x.column])} to={rowLink?.(row)} />
                  </Table.Th>
                  {chart.y.map((series) => (
                    <Table.Td key={series.column}>{numberText(row[series.column])}</Table.Td>
                  ))}
                  {(chart.details ?? []).map((detail) => (
                    <Table.Td key={detail.column}>
                      {detail.format ? numberText(row[detail.column], detail.format) : String(row[detail.column] ?? "")}
                    </Table.Td>
                  ))}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Box>
      </Disclosure>
    </Stack>
  );
}

const KIND_LABEL: Record<string, string> = {
  graphql: "GraphQL (Hasura), bằng token của người xem",
  workflow: "API quy trình (workflow-api), bằng token của người xem",
  context: "API dữ liệu thiết bị (context-api, NGSI-LD), bằng token của người xem",
};

/** Yêu cầu REST của khối: đường dẫn đã gửi qua cổng và các dòng giải thích thêm, ví dụ phần đếm trên trình duyệt. */
export type RestSent = { path: string; notes: string[] };

/**
 * Mục "Xem cách tính", một mục cho mỗi khối: cách tính của khối (method) và của từng thẻ, rồi phần "Nguồn" đủ để
 * người xem chạy lại đúng câu truy vấn hay yêu cầu và đối chiếu từng số. Tên bảng, cột, vai trò chỉ hiện ở đây.
 */
export function MethodDetails({ panel, request, rest }: { panel: Panel; request?: PanelQuery; rest?: RestSent }) {
  return (
    <Disclosure label="Xem cách tính">
      {panel.method && <Text size="sm">{panel.method}</Text>}
      {(panel.cards ?? []).map((card) => (
        <Text size="sm" key={card.column + card.label}>
          <Text span size="sm" fw={500}>
            {card.label}:
          </Text>{" "}
          {card.description}
        </Text>
      ))}
      <Text size="sm" fw={600} mt="xs">
        Nguồn
      </Text>
      <Text size="sm">Loại nguồn: {KIND_LABEL[sourceKind(panel)]}</Text>
      {panel.graphql && <Text size="sm">Bảng: {panel.graphql.field}</Text>}
      <Text size="sm">
        {panel.graphql ? "Cột" : "Giá trị"}: {columnsOf(panel).join(", ")}
      </Text>
      {/* Nguồn REST không gửi vai trò: workflow-api, context-api đọc vai trò và tenant từ token. */}
      <Text size="sm">
        {panel.graphql ? "Vai trò" : "Khối chỉ hiện với vai trò"}: {panelRole(panel)}
      </Text>
      {rest && (
        <>
          <Text size="sm">Yêu cầu đã gửi:</Text>
          <Code block>GET {rest.path}</Code>
          {rest.notes.map((note) => (
            <Text size="sm" key={note}>
              {note}
            </Text>
          ))}
        </>
      )}
      {request && (
        <>
          <Text size="sm">Câu truy vấn đã gửi:</Text>
          <Code block>{sentText(request.query)}</Code>
          <Text size="sm">Biến:</Text>
          <Code block>{JSON.stringify(request.variables)}</Code>
        </>
      )}
    </Disclosure>
  );
}
