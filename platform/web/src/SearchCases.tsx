// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhóm "Hồ sơ" trên trang tìm chung (ADR 0093): hồ sơ người xem đã lập khớp chữ tìm, mỗi dòng mở màn hình hồ sơ ở mục
// theo dõi trên menu. Tên hồ sơ và trạng thái tính như danh sách theo dõi (cases.ts). Truy vấn ở searchCases.ts.

import { Anchor, Paper, Stack, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { caseStatus, caseTitle, processSteps } from "./cases";
import type { MenuItem } from "./menu";
import { ErrorNotice, Loading } from "./States";
import { SEARCH_LIMIT } from "./search";
import { casePath, caseProcesses, searchCases } from "./searchCases";
import { useSession } from "./session";
import { useSteps } from "./steps";

export function SearchCases({ entries, query }: { entries: MenuItem[]; query: string }) {
  const { getToken } = useSession();
  const { steps } = useSteps();
  const processes = caseProcesses(entries);
  const found = useQuery({
    queryKey: ["search-cases", processes, query],
    queryFn: () => searchCases(getToken(), processes, query, SEARCH_LIMIT),
  });
  const items = (found.data?.items ?? []).flatMap((item) => {
    const path = casePath(entries, item);
    return path ? [{ item, path }] : [];
  });
  if (found.isSuccess && items.length === 0 && !found.data.partial) return null;
  return (
    <Paper withBorder p="md" component="section" aria-label="Hồ sơ">
      <Title order={2} size="h4" mb="xs">
        Hồ sơ
      </Title>
      {found.isPending && <Loading inline what="hồ sơ" />}
      {found.isError && <ErrorNotice title="Không tìm được trong hồ sơ" error={found.error} />}
      <Stack gap={6} component="ul" style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {items.map(({ item, path }) => (
          <li key={item.id}>
            <Anchor component={Link} to={path}>
              {caseTitle(item, processSteps(steps, item.process)) ?? `Hồ sơ ${item.id.slice(0, 8)}`}
            </Anchor>
            <Text size="sm" c="dimmed" lineClamp={1}>
              {caseStatus(item)}
            </Text>
          </li>
        ))}
      </Stack>
      {found.isSuccess && found.data.total > items.length && items.length > 0 && (
        <Text size="xs" c="dimmed" mt="xs">
          Chỉ hiện {items.length} trên {found.data.total} hồ sơ khớp; gõ thêm chữ để thu hẹp.
        </Text>
      )}
      {found.data?.partial && (
        <Text size="xs" c="dimmed" mt="xs">
          Chỉ tìm trong các hồ sơ mới nhất của bạn; hồ sơ cũ hơn xem ở trang theo dõi hồ sơ.
        </Text>
      )}
    </Paper>
  );
}
