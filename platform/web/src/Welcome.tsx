// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang chào cho khách chưa đăng nhập (ADR 0077), thay màn chờ đăng nhập trong App.tsx: tên, logo, giới thiệu, ứng
// dụng đang dùng, liên hệ của org. Mọi nội dung đến từ tệp tĩnh công khai (welcome.ts), không gọi API dưới /v1, nên
// trang không bao giờ có dữ liệu nghiệp vụ. Đầu trang ở WelcomeHero.tsx, các phần dưới ở WelcomeSections.tsx.

import { Box, Button, Container, Group, Text } from "@mantine/core";
import { useEffect, useState } from "react";
import { Brand } from "./Brand";
import { useBranding } from "./branding";
import { WelcomeHero } from "./WelcomeHero";
import { AppCards, Contacts, Facts } from "./WelcomeSections";
import { loadPublicApps, type PublicApp } from "./welcome";
import "./welcome.css";

function Header({ onSignIn }: { onSignIn: () => void }) {
  return (
    <Box
      component="header"
      bg="var(--mantine-color-white)"
      style={{ borderBottom: "1px solid var(--mantine-color-gray-3)" }}
    >
      <Container size="lg" py="sm">
        <Group justify="space-between" wrap="nowrap" gap="sm">
          <Text fw={800} fz={{ base: "md", sm: "lg" }} style={{ minWidth: 0 }}>
            <Brand compact />
          </Text>
          {/* Nút duy nhất mang chữ "Đăng nhập" trên trang: e2e (support.ts) tìm theo vai trò và tên này. */}
          <Button size="md" onClick={onSignIn} style={{ flexShrink: 0 }}>
            Đăng nhập
          </Button>
        </Group>
      </Container>
    </Box>
  );
}

function Footer() {
  const { name, logo, welcome } = useBranding();
  return (
    <Box
      component="footer"
      bg="var(--mantine-color-white)"
      style={{ borderTop: "1px solid var(--mantine-color-gray-3)" }}
    >
      <Container size="lg" py="lg">
        <Group justify="space-between" gap="sm">
          <Group gap="xs" wrap="nowrap">
            {logo && <img src={logo} alt="" style={{ height: 24, width: "auto" }} />}
            <Text size="sm" c="dimmed">
              © {new Date().getFullYear()} {name}
            </Text>
          </Group>
          <Text size="sm" c="dimmed">
            Vận hành trên Mortise DX{welcome?.note ? ` · ${welcome.note}` : ""}
          </Text>
        </Group>
      </Container>
    </Box>
  );
}

// Phần vẽ tách khỏi phần tải để kiểm thử dựng bằng react-dom/server, nơi useEffect không chạy.
export function Welcome({ apps, onSignIn }: { apps: PublicApp[]; onSignIn: () => void }) {
  const { welcome } = useBranding();
  const hasContacts = !!welcome && welcome.contacts.length + welcome.hours.length + welcome.links.length > 0;
  return (
    <Box mih="100vh" bg="var(--mortise-page-background)" style={{ display: "flex", flexDirection: "column" }}>
      <Header onSignIn={onSignIn} />
      <Box component="main" style={{ flex: 1 }}>
        <WelcomeHero hasApps={apps.length > 0} hasContacts={hasContacts} />
        <Facts appCount={apps.length} />
        <AppCards apps={apps} />
        {welcome && <Contacts welcome={welcome} />}
      </Box>
      <Footer />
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
