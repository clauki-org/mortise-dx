// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Mục "Nguồn dữ liệu" (ADR 0081), cạnh "Xem cách tính" của khối bảng điều hành và dưới danh sách của danh mục: cây từ
// view tính số xuống tới bảng gốc, dựng ở lineage.ts từ platform.relation_lineage. Chỉ đọc khi người xem mở mục, vì
// đa số người xem không mở và cây giống nhau cho mọi khối của một gói. Cây là danh sách lồng nhau của HTML, mở bằng
// phần tử details, nên bàn phím và trình đọc màn hình dùng được mà không cần mô hình phím riêng của role="tree".

import { Box, Code, Loader, Stack, Text } from "@mantine/core";
import { useMemo, useState } from "react";
import { useQuery } from "urql";
import {
  baseTables,
  catalogLabels,
  kindText,
  LINEAGE_QUERY,
  type LineageData,
  type LineageNode,
  lineageTree,
} from "./lineage";
import { usePackageMenu } from "./PackagePage";
import { ErrorNotice } from "./States";

const CONTEXT = { role: "user" };

function NodeItem({ node }: { node: LineageNode }) {
  return (
    // Tên kỹ thuật dài, không có chỗ ngắt (gạch dưới, dấu chấm); không cho ngắt ở bất kỳ đâu thì trang cuộn ngang ở
    // màn hình 390px.
    <Box component="li" mt={4} style={{ overflowWrap: "anywhere" }}>
      <Text span size="sm" fw={600}>
        {node.label}
      </Text>{" "}
      <Text span size="sm">
        ({kindText(node.kind)})
      </Text>
      {node.label !== node.technical && (
        <Text size="xs" style={{ overflowWrap: "anywhere" }}>
          <Code>{node.technical}</Code>
        </Text>
      )}
      <Text size="xs" style={{ overflowWrap: "anywhere" }}>
        Cột: {node.columns.join(", ")}
      </Text>
      {node.repeated && <Text size="xs">Các nguồn của mục này đã ghi ở trên.</Text>}
      {node.children.length > 0 && <NodeList nodes={node.children} />}
    </Box>
  );
}

function NodeList({ nodes }: { nodes: LineageNode[] }) {
  return (
    <Box component="ul" m={0} pl="md" style={{ borderLeft: "1px solid var(--mantine-color-default-border)" }}>
      {nodes.map((node) => (
        <NodeItem key={node.source} node={node} />
      ))}
    </Box>
  );
}

/** Phần thân khi mục đã mở: đọc một lần cho cả gói, lọc theo gói ở máy chủ, ghép cây ở trình duyệt. */
function LineageBody({ app, root }: { app: string; root: string }) {
  const { items } = usePackageMenu();
  const [{ data, fetching, error }] = useQuery<LineageData>({
    query: LINEAGE_QUERY,
    variables: { app },
    context: CONTEXT,
  });
  const labels = useMemo(() => catalogLabels(items, app), [items, app]);
  const tree = useMemo(() => (data ? lineageTree(data.rows, root, labels) : null), [data, root, labels]);
  if (error) return <ErrorNotice title="Không đọc được nguồn dữ liệu" error={error} />;
  if (fetching && !data) return <Loader size="sm" aria-label="Đang tải nguồn dữ liệu" />;
  if (!tree) {
    return (
      <Text size="sm">
        Không có nguồn dữ liệu cho bảng này: bảng không thuộc ứng dụng nào đang bật, hay ứng dụng được cài trước khi có
        mục này.
      </Text>
    );
  }
  const bases = baseTables(tree);
  return (
    <>
      <Text size="sm">
        Đọc từ cấu trúc của cơ sở dữ liệu lúc mở, không viết tay: mỗi mục đọc dữ liệu từ các mục lồng bên dưới, tới{" "}
        {bases.length} bảng gốc.
      </Text>
      <Box component="ul" m={0} p={0} style={{ listStyle: "none" }} aria-label={`Nguồn dữ liệu của ${tree.label}`}>
        <NodeItem node={tree} />
      </Box>
    </>
  );
}

/** Mục thu gọn "Nguồn dữ liệu" cho quan hệ `root` (tên GraphQL) của gói `app`. */
export function LineageDetails({ app, root }: { app: string; root: string }) {
  const [open, setOpen] = useState(false);
  return (
    <Box component="details" onToggle={(event) => setOpen((event.currentTarget as HTMLDetailsElement).open)}>
      <Box component="summary" style={{ cursor: "pointer" }}>
        <Text span size="sm" fw={500}>
          Nguồn dữ liệu
        </Text>
      </Box>
      <Stack gap={4} mt="xs">
        {open && <LineageBody app={app} root={root} />}
      </Stack>
    </Box>
  );
}
