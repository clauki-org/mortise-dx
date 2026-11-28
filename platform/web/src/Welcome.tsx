// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang chào cho khách chưa đăng nhập (ADR 0077), thay màn chờ đăng nhập trong App.tsx: tên, logo, giới thiệu, ứng
// dụng đang dùng, liên hệ của org. Mọi nội dung đến từ tệp tĩnh công khai (welcome.ts), không gọi API dưới /v1, nên
// trang không bao giờ có dữ liệu nghiệp vụ. Chữ chỉ đặt trên nền trang và thẻ trắng, hai nền mà themeContrast.ts đo
// với mọi thương hiệu được nhận.

import { Anchor, Box, Button, Container, Group, Paper, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { type ReactNode, useEffect, useState } from "react";
import { Brand } from "./Brand";
import { useBranding } from "./branding";
import { loadPublicApps, type PublicApp, type Welcome as WelcomeContent } from "./welcome";

// Một khối của phần liên hệ; tiêu đề cấp 2 để trình đọc màn hình nhảy được giữa các khối.
function InfoBlock({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Paper withBorder radius="md" p="md">
      <Title order={2} size="h4" mb="xs">
        {title}
      </Title>
      {children}
    </Paper>
  );
}

function Contacts({ welcome }: { welcome: WelcomeContent }) {
  const { contacts, hours, links } = welcome;
  if (contacts.length + hours.length + links.length === 0) return null;
  return (
    <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }} component="section" aria-label="Liên hệ và giờ làm việc">
      {contacts.length > 0 && (
        <InfoBlock title="Liên hệ">
          <Stack gap={6} component="dl" m={0}>
            {contacts.map((entry) => (
              <div key={`${entry.label}-${entry.value}`}>
                <Text component="dt" size="sm" c="dimmed">
                  {entry.label}
                </Text>
                {/* Chữ thường, không thành liên kết tel: hay mailto: (schema ghi rõ), để nội dung tệp không mở được
                    ứng dụng nào trên máy khách. */}
                <Text component="dd" m={0} style={{ overflowWrap: "anywhere" }}>
                  {entry.value}
                </Text>
              </div>
            ))}
          </Stack>
        </InfoBlock>
      )}
      {hours.length > 0 && (
        <InfoBlock title="Giờ làm việc">
          <Stack gap={4}>
            {hours.map((line) => (
              <Text key={line}>{line}</Text>
            ))}
          </Stack>
        </InfoBlock>
      )}
      {links.length > 0 && (
        <InfoBlock title="Liên kết">
          <Stack gap={4} component="ul" m={0} p={0} style={{ listStyle: "none" }}>
            {links.map((entry) => (
              <li key={entry.url}>
                {/* noreferrer: trang ngoài không biết địa chỉ của bản cài, noopener: không điều khiển được tab này. */}
                <Anchor href={entry.url} target="_blank" rel="noopener noreferrer">
                  {entry.label}
                </Anchor>
              </li>
            ))}
          </Stack>
        </InfoBlock>
      )}
    </SimpleGrid>
  );
}

function AppCards({ apps }: { apps: PublicApp[] }) {
  if (apps.length === 0) return null;
  return (
    <Stack component="section" aria-labelledby="welcome-apps" gap="sm">
      <Title order={2} size="h3" id="welcome-apps">
        Ứng dụng đang dùng
      </Title>
      <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }} component="ul" m={0} p={0} style={{ listStyle: "none" }}>
        {apps.map((app) => (
          <Paper key={app.name} component="li" withBorder radius="md" p="md">
            <Text fw={600}>{app.name}</Text>
            {app.description && (
              <Text size="sm" c="dimmed" mt={4}>
                {app.description}
              </Text>
            )}
          </Paper>
        ))}
      </SimpleGrid>
    </Stack>
  );
}

// Phần vẽ tách khỏi phần tải để kiểm thử dựng bằng react-dom/server, nơi useEffect không chạy.
export function Welcome({ apps, onSignIn }: { apps: PublicApp[]; onSignIn: () => void }) {
  const { name, welcome } = useBranding();
  return (
    <Box mih="100vh" bg="var(--mortise-page-background)" style={{ display: "flex", flexDirection: "column" }}>
      <Box
        component="header"
        py="sm"
        bg="var(--mantine-color-white)"
        style={{ borderBottom: "1px solid var(--mantine-color-gray-3)" }}
      >
        <Container size="lg">
          <Group justify="space-between" wrap="nowrap" gap="sm">
            <Title order={1} size="h3" style={{ minWidth: 0 }}>
              <Brand compact />
            </Title>
            {/* Nút duy nhất mang chữ "Đăng nhập" trên trang: e2e (support.ts) tìm theo vai trò và tên này. */}
            <Button size="md" onClick={onSignIn} style={{ flexShrink: 0 }}>
              Đăng nhập
            </Button>
          </Group>
        </Container>
      </Box>
      <Container size="lg" component="main" py="xl" style={{ flex: 1, width: "100%" }}>
        <Stack gap="xl">
          <Stack gap="xs" maw={720}>
            {welcome?.intro && <Text size="lg">{welcome.intro}</Text>}
            <Text c="dimmed">Cán bộ đăng nhập bằng tài khoản do đơn vị cấp để xem và xử lý việc.</Text>
          </Stack>
          <AppCards apps={apps} />
          {welcome && <Contacts welcome={welcome} />}
        </Stack>
      </Container>
      <Box component="footer" py="md">
        <Container size="lg">
          <Text size="sm" c="dimmed">
            {name}. Chạy trên Mortise DX, phần mềm nguồn mở Apache-2.0.
          </Text>
        </Container>
      </Box>
    </Box>
  );
}

// Danh sách ứng dụng tải sau lần vẽ đầu: tên, giới thiệu và nút Đăng nhập không phải chờ tệp này.
export function WelcomePage({ onSignIn }: { onSignIn: () => void }) {
  const [apps, setApps] = useState<PublicApp[]>([]);
  useEffect(() => {
    let active = true;
    loadPublicApps().then((list) => {
      if (active) setApps(list);
    });
    return () => {
      active = false;
    };
  }, []);
  return <Welcome apps={apps} onSignIn={onSignIn} />;
}
