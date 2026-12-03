// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thành phần bảng điều hành: các khối theo cấu hình của gói (contracts/dashboard.schema.json), mỗi khối đọc một nguồn
// bằng token của người xem, qua GraphQL ở đây hay qua REST ở DashboardRest.tsx (ADR 0035), rồi vẽ bằng
// DashboardView.tsx. Khối khai vai trò chỉ được truy vấn khi token có vai trò đó (ADR 0033). Các khối xếp theo lưới
// bốn cột trên màn hình rộng, hai cột trên màn hình vừa, đúng thứ tự khai; khối chính luôn là khối đầu (ADR 0049).
// Khối graphql có thêm mục "Nguồn dữ liệu" dưới "Xem cách tính" (LineageDetails.tsx, ADR 0081). Ở đây không có tên
// bảng hay chữ của một lĩnh vực nào.

import { Alert, Anchor, Grid, Loader, Paper, Stack, Text, Title } from "@mantine/core";
import { type ReactNode, useMemo } from "react";
import { Link } from "react-router";
import { type CombinedError, useQuery } from "urql";
import { recordWhere, useBlock } from "./blockContext";
import { presetPath } from "./catalogPresets";
import { RestBody } from "./DashboardRest";
import { CardsView, ChartView, MethodDetails } from "./DashboardView";
import { panelSpans } from "./dashboardBento";
import {
  type Card,
  type DashboardConfig,
  dashboardProblems,
  type GraphqlSource,
  limitOf,
  type Panel,
  panelQuery,
  panelRole,
  queryErrorText,
  type Row,
  visiblePanels,
} from "./dashboardConfig";
import { LineageDetails } from "./LineageDetails";
import { findItem, itemPath, recordPath, rolesOf } from "./menu";
import { usePackageMenu } from "./PackagePage";
import { PageHeader } from "./PageHeader";
import { variantOf } from "./page";
import { ErrorNotice } from "./States";
import { useSession } from "./session";

type GraphqlPanel = Panel & { graphql: GraphqlSource };

/** Lỗi do cấu hình của gói (bảng, cột ngoài quyền) nói rõ cho người quản trị; lỗi khác dùng khung báo lỗi chung. */
function PanelError({ panel, error }: { panel: Panel; error: CombinedError }) {
  const title = `Không đọc được số liệu của khối "${panel.title}"`;
  const config = queryErrorText(
    panel,
    error.graphQLErrors.map((item) => String(item.extensions?.code ?? "")),
    error.graphQLErrors[0]?.message ?? error.message,
  );
  if (config === null) return <ErrorNotice title={title} error={error} />;
  return (
    <Alert color="red" title={title}>
      {config}
    </Alert>
  );
}

type BodyProps = { panel: GraphqlPanel; app: string; link: ReactNode; columns: number };

/**
 * Địa chỉ danh sách bản ghi nguồn của thẻ (ADR 0072). Không có khi mục danh mục không nằm trên menu của người xem (mục
 * của vai trò khác), hay khi khối đã lọc theo dòng đang xem: số khi đó chỉ đếm dòng thuộc dòng đó, danh sách thì không.
 */
function useCardLink(app: string, filtered: boolean) {
  const { items } = usePackageMenu();
  return (card: Card) => {
    const source = card.source;
    const target = source && !filtered ? findItem(items, app, source.item) : undefined;
    return source && target ? presetPath(itemPath(target), source.preset) : undefined;
  };
}

function GraphqlBody({ panel, app, link, columns }: BodyProps) {
  // Khối trong chi tiết một dòng chỉ đếm dòng thuộc dòng đó khi gói gắn bảng của khối (ADR 0068); so theo chuỗi để
  // điều kiện tạo mới mỗi lần vẽ không làm truy vấn bị coi là mới.
  const fixed = JSON.stringify(recordWhere(useBlock(), panel.graphql.field) ?? null);
  const cardLink = useCardLink(app, fixed !== "null");
  const request = useMemo(() => panelQuery(panel, JSON.parse(fixed) ?? undefined), [panel, fixed]);
  const record = panel.chart?.record;
  const rowLink = record
    ? (row: Row) => {
        const key = row[record.column];
        return key === null || key === undefined || key === "" ? undefined : recordPath(app, record.item, key);
      }
    : undefined;
  const context = useMemo(() => ({ role: panelRole(panel) }), [panel]);
  // Truy vấn mang vai trò riêng; bộ nhớ đệm của urql không phân biệt vai trò nên luôn đọc lại từ máy chủ.
  const [{ data, fetching, error }] = useQuery<{ rows: Row[] }>({
    query: request.query,
    variables: request.variables,
    context,
    requestPolicy: "network-only",
  });
  const rows = data?.rows ?? [];
  const shown = panel.chart ? rows.slice(0, limitOf(panel)) : rows;
  return (
    <>
      {error && <PanelError panel={panel} error={error} />}
      {fetching && !data && <Loader size="sm" aria-label={`Đang tải ${panel.title}`} />}
      {data && panel.cards && (
        <CardsView
          cards={panel.cards}
          rows={shown}
          large={panel.primary}
          columns={columns}
          gauge={panel.gauge}
          cardLink={cardLink}
        />
      )}
      {data && panel.chart && <ChartView chart={panel.chart} rows={shown} title={panel.title} rowLink={rowLink} />}
      {panel.chart && rows.length > limitOf(panel) && (
        <Text size="sm">
          Nguồn có hơn {limitOf(panel)} dòng; chỉ hiện {limitOf(panel)} dòng đầu.
        </Text>
      )}
      {link}
      <MethodDetails panel={panel} request={request} />
      {/* Cây từ view của khối xuống tới bảng gốc (ADR 0081); chỉ nguồn graphql có view của gói để lần theo. */}
      <LineageDetails app={app} root={panel.graphql.field} />
    </>
  );
}

type SectionProps = { panel: Panel; app: string; columns: number; compact: boolean };

function PanelSection({ panel, app, columns, compact }: SectionProps) {
  const { items } = usePackageMenu();
  // Mục dành cho vai trò khác không có trong danh sách, nên không hiện đường dẫn tới trang không mở được.
  const target = panel.link ? findItem(items, app, panel.link.menu) : undefined;
  const link = panel.link && target && (
    <Anchor component={Link} to={itemPath(target)} size="sm">
      {panel.link.label}
    </Anchor>
  );
  return (
    <Paper withBorder radius="md" p="md" component="section" aria-label={panel.title} h="100%">
      <Stack gap="sm">
        <Title order={2} size={panel.primary ? "h3" : "h4"}>
          {panel.title}
        </Title>
        {/* Kiểu gọn (ADR 0061) bỏ lời mô tả, giữ con số và mục "Xem cách tính" để số vẫn giải thích được. */}
        {!compact && <Text size="sm">{panel.description}</Text>}
        {panel.graphql ? (
          <GraphqlBody panel={panel as GraphqlPanel} app={app} link={link} columns={columns} />
        ) : (
          <RestBody panel={panel} link={link} columns={columns} />
        )}
      </Stack>
    </Paper>
  );
}

export function DashboardPanel({ config, app }: { config: DashboardConfig; app: string }) {
  const { getToken } = useSession();
  // Token được làm mới vài phút một lần; so theo danh sách vai trò để các khối không bị coi là mới mỗi lần làm mới.
  const roles = rolesOf(getToken()).join(" ");
  const panels = useMemo(() => visiblePanels(config, roles.split(" ")), [config, roles]);
  // Bề rộng tính trên các khối người xem thấy, nên khối bị ẩn theo vai trò không để lại ô trống (dashboardBento.ts).
  const wide = useMemo(() => panelSpans(panels, 4), [panels]);
  const medium = useMemo(() => panelSpans(panels, 2), [panels]);
  const problems = dashboardProblems(config);
  if (problems.length > 0) {
    return (
      <Alert color="red" title="Cấu hình bảng điều hành sai">
        Màn hình này chưa dùng được vì cấu hình của ứng dụng có lỗi. Báo bộ phận kỹ thuật sửa. Chi tiết:{" "}
        {problems.join("; ")}.
      </Alert>
    );
  }
  const compact = variantOf("dashboard", config.variant) === "compact";
  return (
    <Stack>
      <PageHeader title={config.title} />
      {config.description && !compact && <Text>{config.description}</Text>}
      {panels.length === 0 && <Text>Tài khoản đang đăng nhập không có vai trò của khối nào.</Text>}
      {/* Lưới 12 phần của Mantine: một cột của lưới bốn cột là 3 phần, của lưới hai cột là 6 phần. */}
      <Grid gap="md">
        {panels.map((panel, index) => (
          <Grid.Col key={panel.id} span={{ base: 12, md: 6 * (medium[index] ?? 2), lg: 3 * (wide[index] ?? 4) }}>
            <PanelSection
              panel={panel}
              app={app}
              columns={Math.min(wide[index] ?? 4, panel.cards?.length ?? 1)}
              compact={compact}
            />
          </Grid.Col>
        ))}
      </Grid>
    </Stack>
  );
}
