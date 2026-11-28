// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần dưới đầu trang chào (Welcome.tsx, ADR 0077): dải điều có thật về bản cài, thẻ ứng dụng đang mở, khối liên
// hệ. Kiểu lưới và đường chia ở welcome.css. Chữ nằm trên nền trang hay thẻ trắng, hai nền mà themeContrast.ts đo.

import { Anchor, Box, Container, Paper, Stack, Text, Title } from "@mantine/core";
import { IconClock, IconLink, IconLock, IconPhone, IconServer } from "@tabler/icons-react";
import type { ReactNode } from "react";
import { AppIconShape } from "./appIcons";
import { useBranding } from "./branding";
import { CUSTOM_SECONDARY } from "./theme";
import type { PublicApp, Welcome as WelcomeContent } from "./welcome";

// Mỗi điều là tính chất của chính nền tảng (một lần đăng nhập Keycloak cho mọi gói, bản cài trên máy chủ của org),
// không phải số chưa đo. Số ứng dụng đếm từ /welcome/apps.json nên chỉ hiện khi có tệp.
export function Facts({ appCount }: { appCount: number }) {
  const facts: [ReactNode, string][] = [
    [<IconLock key="l" size={18} aria-hidden="true" />, "Một tài khoản cho mọi ứng dụng"],
    [<IconServer key="s" size={18} aria-hidden="true" />, "Dữ liệu trên máy chủ của đơn vị"],
  ];
  return (
    <Box bg="var(--mantine-color-white)" style={{ borderBottom: "1px solid var(--mantine-color-gray-3)" }}>
      <Container size="lg" py="md">
        <ul className="welcome-facts" aria-label="Về hệ thống">
          {appCount > 0 && (
            <li>
              <Text fw={800} c="var(--mantine-color-anchor)" fz="xl" lh={1}>
                {appCount}
              </Text>
              <Text>ứng dụng đang mở</Text>
            </li>
          )}
          {facts.map(([icon, label]) => (
            <li key={label}>
              <Box c="var(--mantine-color-anchor)" display="inline-flex">
                {icon}
              </Box>
              <Text>{label}</Text>
            </li>
          ))}
        </ul>
      </Container>
    </Box>
  );
}

function SectionTitle({ id, eyebrow, title, sub }: { id: string; eyebrow: string; title: string; sub?: string }) {
  return (
    <Stack gap={4} mb="lg">
      <Text className="welcome-eyebrow">{eyebrow}</Text>
      <Title order={2} id={id}>
        {title}
      </Title>
      {sub && <Text c="dimmed">{sub}</Text>}
    </Stack>
  );
}

type Accent = { background: string; color: string };

// Màu của ô biểu tượng xen kẽ để lưới thẻ không đơn điệu mà vẫn chỉ dùng màu của thương hiệu: màu chính và màu phụ khi
// bản cài khai màu phụ, không thì hai sắc của màu chính. Hình là thành phần không phải chữ, cần 3:1: sắc 8 trên sắc 0
// và sắc 9 trên sắc 1 đều vượt mức đó với mọi bảng màu được nhận.
function useAccents(): Accent[] {
  const { secondaryColor } = useBranding().theme;
  const primary = { background: "var(--mantine-primary-color-0)", color: "var(--mantine-primary-color-8)" };
  if (!secondaryColor)
    return [primary, { background: "var(--mantine-primary-color-1)", color: "var(--mantine-primary-color-9)" }];
  const name = typeof secondaryColor === "string" ? secondaryColor : CUSTOM_SECONDARY;
  return [primary, { background: `var(--mantine-color-${name}-0)`, color: `var(--mantine-color-${name}-8)` }];
}

export function AppCards({ apps }: { apps: PublicApp[] }) {
  const accents = useAccents();
  if (apps.length === 0) return null;
  return (
    <section aria-labelledby="welcome-apps" id="ung-dung" className="welcome-section">
      <Container size="lg">
        <SectionTitle
          id="welcome-apps"
          eyebrow="Dành cho cán bộ"
          title="Ứng dụng đang mở"
          sub="Cán bộ đăng nhập để dùng; mỗi người chỉ thấy phần được giao."
        />
        <ul className="welcome-apps">
          {apps.map((app, index) => {
            const accent = accents[index % accents.length];
            return (
              <Paper key={app.name} component="li" withBorder radius="md">
                <span className="welcome-app-icon" style={accent}>
                  <AppIconShape icon={app.icon} />
                </span>
                <div style={{ minWidth: 0 }}>
                  <Title order={3} size="h4">
                    {app.name}
                  </Title>
                  {app.description && (
                    <Text size="sm" c="dimmed" mt={4} lineClamp={2}>
                      {app.description}
                    </Text>
                  )}
                </div>
              </Paper>
            );
          })}
        </ul>
      </Container>
    </section>
  );
}

function InfoColumn({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div>
      <Title order={3} size="h4" mb="sm" style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <Box component="span" c="var(--mantine-color-anchor)" display="inline-flex" aria-hidden="true">
          {icon}
        </Box>
        {title}
      </Title>
      {children}
    </div>
  );
}

export function Contacts({ welcome }: { welcome: WelcomeContent }) {
  const { contacts, hours, links } = welcome;
  if (contacts.length + hours.length + links.length === 0) return null;
  return (
    <section aria-labelledby="welcome-contacts" id="lien-he" className="welcome-section" style={{ paddingTop: 0 }}>
      <Container size="lg">
        <SectionTitle id="welcome-contacts" eyebrow="Hỗ trợ" title="Liên hệ và giờ làm việc" />
        <Paper withBorder radius="md" className="welcome-info">
          {contacts.length > 0 && (
            <InfoColumn icon={<IconPhone size={18} />} title="Liên hệ">
              <Stack gap={10} component="dl" m={0}>
                {contacts.map((entry) => (
                  <div key={`${entry.label}-${entry.value}`}>
                    <Text component="dt" size="sm" c="dimmed">
                      {entry.label}
                    </Text>
                    {/* Chữ thường, không thành liên kết tel: hay mailto: (schema ghi rõ), để nội dung tệp không mở
                        được ứng dụng nào trên máy khách. */}
                    <Text component="dd" m={0} style={{ overflowWrap: "anywhere" }}>
                      {entry.value}
                    </Text>
                  </div>
                ))}
              </Stack>
            </InfoColumn>
          )}
          {hours.length > 0 && (
            <InfoColumn icon={<IconClock size={18} />} title="Giờ làm việc">
              <Stack gap={8}>
                {hours.map((line) => (
                  <Text key={line}>{line}</Text>
                ))}
              </Stack>
            </InfoColumn>
          )}
          {links.length > 0 && (
            <InfoColumn icon={<IconLink size={18} />} title="Liên kết">
              <Stack gap={8} component="ul" m={0} p={0} style={{ listStyle: "none" }}>
                {links.map((entry) => (
                  <li key={entry.url}>
                    {/* noreferrer: trang ngoài không biết địa chỉ của bản cài, noopener: không điều khiển được tab
                        này. */}
                    <Anchor href={entry.url} target="_blank" rel="noopener noreferrer">
                      {entry.label}
                    </Anchor>
                  </li>
                ))}
              </Stack>
            </InfoColumn>
          )}
        </Paper>
      </Container>
    </section>
  );
}
