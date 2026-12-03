// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thành phần báo cáo (ADR 0103): đọc mọi nguồn của mẫu và tên đơn vị qua GraphQL bằng token người xuất, cho sửa số,
// nơi và ngày ban hành, hiện bản xem trước, và tải PDF dựng từ đúng văn bản đang xem (reportPdf.ts). Nguồn nào lỗi
// hay thiếu số thì trang nêu lỗi, không có bản xem trước và không có nút tải: không có đường ra PDF với số trống.

import { Alert, Box, Button, Group, Loader, Paper, Stack, Table, Text, TextInput } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { type Client, useClient } from "urql";
import { download } from "./CatalogExport";
import { PageHeader } from "./PageHeader";
import {
  type FilledReport,
  fillReport,
  type ReportConfig,
  type ReportInputs,
  type Row,
  reportFileName,
  roleOf,
  type SourceResult,
  sourceQuery,
} from "./report";
import { roleLabel } from "./users";

// Vai trò user chỉ đọc đúng đơn vị trong token (core/hasura/tables.yaml), kể cả với người của tỉnh có đơn vị con.
const TENANT = "query { tenants: core_tenants { id name } }";

/** Đọc mọi nguồn của mẫu; lỗi của một nguồn thành lời báo của nguồn đó, không làm hỏng các nguồn khác. */
async function readSources(client: Client, config: ReportConfig) {
  const entries = await Promise.all(
    config.sources.map(async (source): Promise<[string, SourceResult]> => {
      const { query, variables } = sourceQuery(source);
      const role = roleOf(source);
      // network-only: báo cáo trình ký phải là số lúc mở trang, không phải bản urql đã lưu từ trang khác.
      const result = await client
        .query<{ rows: Row[] }>(query, variables, { role, requestPolicy: "network-only" })
        .toPromise();
      if (result.error || !result.data) {
        const reason = result.error?.message ?? "máy chủ không trả dữ liệu";
        return [
          source.id,
          {
            error:
              "Không đọc được số liệu của báo cáo; tài khoản của bạn có thể chưa có quyền đọc số này. Báo quản trị đơn vị. " +
              `Chi tiết: nguồn "${source.id}", vai trò ${roleLabel(role)}: ${reason}.`,
          },
        ];
      }
      return [source.id, { rows: result.data.rows }];
    }),
  );
  const tenant = await client
    .query<{ tenants: { id: string; name: string }[] }>(TENANT, {}, { role: "user", requestPolicy: "network-only" })
    .toPromise();
  const issuer = tenant.data?.tenants.length === 1 ? (tenant.data.tenants[0]?.name ?? "") : "";
  return { results: Object.fromEntries(entries), issuer };
}

const today = () => {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
};

/** Bản xem trước trên màn hình: cùng thứ tự và cùng chữ với PDF, không cố giống từng milimét. */
function Preview({ report }: { report: FilledReport }) {
  return (
    <Paper withBorder p="xl" component="section" aria-label="Bản xem trước" maw={820}>
      <Stack gap="md">
        <Group justify="space-between" align="flex-start" wrap="wrap" gap="md">
          <Stack gap={2} align="center">
            {report.issuerAbove && <Text tt="uppercase">{report.issuerAbove}</Text>}
            <Text fw={700} tt="uppercase">
              {report.issuer}
            </Text>
            <Text>{report.number}</Text>
          </Stack>
          <Stack gap={2} align="center">
            <Text fw={700}>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</Text>
            <Text fw={700}>Độc lập - Tự do - Hạnh phúc</Text>
            <Text fs="italic">{report.placeDate}</Text>
          </Stack>
        </Group>
        <Stack gap={0} align="center">
          <Text fw={700} tt="uppercase">
            {report.kind}
          </Text>
          <Text fw={700}>{report.subject}</Text>
          <Text mt="xs">Kính gửi: {report.recipients.join("; ")}.</Text>
        </Stack>
        {report.body.map((part, index) =>
          part.kind === "paragraph" ? (
            // biome-ignore lint/suspicious/noArrayIndexKey: đoạn văn không có id, thứ tự không đổi.
            <Text key={index} ta="justify" style={{ textIndent: "2em" }}>
              {part.text}
            </Text>
          ) : (
            // biome-ignore lint/suspicious/noArrayIndexKey: bảng không có id, thứ tự không đổi.
            <Box key={index}>
              {part.caption && <Text fw={700}>{part.caption}</Text>}
              {part.empty ? (
                <Text fs="italic">{part.empty}</Text>
              ) : (
                // Bảng rộng cuộn ngang trong khung nhận focus, để người dùng bàn phím cuộn được như bảng số liệu của bảng điều hành.
                <Box
                  tabIndex={0}
                  role="group"
                  aria-label={part.caption ?? "Bảng của báo cáo"}
                  style={{ overflowX: "auto" }}
                >
                  <Table withTableBorder withColumnBorders>
                    <Table.Thead>
                      <Table.Tr>
                        {part.header.map((label) => (
                          <Table.Th key={label}>{label}</Table.Th>
                        ))}
                      </Table.Tr>
                    </Table.Thead>
                    <Table.Tbody>
                      {part.rows.map((row, rowIndex) => (
                        // biome-ignore lint/suspicious/noArrayIndexKey: dòng của bảng không có khóa chung.
                        <Table.Tr key={rowIndex}>
                          {row.map((cell, cellIndex) => (
                            // biome-ignore lint/suspicious/noArrayIndexKey: ô theo cột đã khai.
                            <Table.Td key={cellIndex} ta={cell.number ? "right" : undefined}>
                              {cell.text}
                            </Table.Td>
                          ))}
                        </Table.Tr>
                      ))}
                    </Table.Tbody>
                  </Table>
                </Box>
              )}
            </Box>
          ),
        )}
        <Group justify="space-between" align="flex-start" wrap="wrap" gap="md" mt="md">
          <Stack gap={0}>
            <Text fw={700} fs="italic" size="sm">
              Nơi nhận:
            </Text>
            {report.copies.map((line, index) => (
              <Text key={line} size="sm">
                - {line}
                {index === report.copies.length - 1 ? "." : ";"}
              </Text>
            ))}
          </Stack>
          <Stack gap={0} align="center" miw={240}>
            {report.signature.map((line) => (
              <Text key={line} fw={700} tt="uppercase">
                {line}
              </Text>
            ))}
          </Stack>
        </Group>
      </Stack>
    </Paper>
  );
}

export function ReportPanel({ config, app, item }: { config: ReportConfig; app: string; item: string }) {
  const client = useClient();
  const read = useQuery({
    queryKey: ["report", app, item],
    queryFn: () => readSources(client, config),
    // Số trình ký luôn đọc lại khi mở trang; không giữ bản cũ.
    gcTime: 0,
    staleTime: 0,
    retry: false,
  });
  const [number, setNumber] = useState("");
  const [place, setPlace] = useState(config.place ?? "");
  const [date, setDate] = useState(today);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  const filled = useMemo(() => {
    if (!read.data) return undefined;
    const inputs: ReportInputs = { issuer: read.data.issuer, number, place, date };
    return fillReport(config, read.data.results, inputs);
  }, [config, read.data, number, place, date]);

  const save = async (report: FilledReport) => {
    setBusy(true);
    setFailure(null);
    try {
      const { reportPdfBlob } = await import("./reportPdf");
      download(await reportPdfBlob(report), reportFileName(config, date));
    } catch (error) {
      const reason = error instanceof Error ? error.message : String(error);
      setFailure(`Không tạo được PDF: ${reason}. Thử tải lại trang rồi bấm lại.`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack gap="lg">
      <PageHeader
        title={config.title}
        description={config.description}
        action={
          filled?.report && (
            <Button onClick={() => filled.report && save(filled.report)} loading={busy}>
              Tải PDF
            </Button>
          )
        }
      />
      <Group align="flex-end" gap="md" wrap="wrap">
        <TextInput
          label="Số văn bản"
          description={config.number_suffix ? `In thành Số: <số>${config.number_suffix}` : undefined}
          value={number}
          onChange={(event) => setNumber(event.currentTarget.value)}
          maxLength={20}
        />
        <TextInput
          label="Nơi ban hành"
          value={place}
          onChange={(event) => setPlace(event.currentTarget.value)}
          maxLength={80}
          description="Để trống thì in hàng chấm để điền tay"
        />
        <TextInput
          label="Ngày ban hành"
          type="date"
          value={date}
          onChange={(event) => setDate(event.currentTarget.value)}
          required
        />
      </Group>
      {read.isPending && <Loader size="sm" aria-label="Đang đọc số liệu của báo cáo" />}
      {read.error && (
        <Alert color="red" title="Không đọc được số liệu" role="alert">
          {read.error.message}
        </Alert>
      )}
      {filled && filled.problems.length > 0 && (
        <Alert color="red" title="Chưa tạo được báo cáo" role="alert">
          <Stack gap={4}>
            {filled.problems.map((problem) => (
              <Text key={problem} size="sm">
                {problem}
              </Text>
            ))}
            <Text size="sm">Không có bản xem trước và không tải được PDF cho tới khi đủ số.</Text>
          </Stack>
        </Alert>
      )}
      {failure && (
        <Alert color="red" title="Không tải được PDF" role="alert">
          {failure}
        </Alert>
      )}
      {filled?.report && <Preview report={filled.report} />}
    </Stack>
  );
}
