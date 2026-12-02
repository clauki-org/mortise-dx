// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần vẽ của trang thiết lập lần đầu /setup (ADR 0109), không giữ trạng thái để kiểm bằng HTML tĩnh: ba bước
// (mã, tên org và gói, tài khoản quản trị), màn hình xong với mật khẩu tạm hiện một lần, và màn hình khi trang đã
// khóa. SetupPage.tsx giữ trạng thái và gọi API (setup.ts).

import { Alert, Button, Checkbox, CopyButton, Group, Stack, Text, TextInput, Title } from "@mantine/core";
import type { FormEvent, ReactNode } from "react";
import { requiredNames, type SetupApp, type SetupDone } from "./setup";

export const STEPS = ["Mã thiết lập", "Tên org và gói", "Tài khoản quản trị"] as const;

export function StepHeader({ step }: { step: number }) {
  return (
    <Stack gap={4}>
      <Title order={1} size="h2">
        Thiết lập bản cài
      </Title>
      <Text size="sm" c="dimmed">
        Bước {step + 1}/{STEPS.length}: {STEPS[step]}
      </Text>
    </Stack>
  );
}

function Form({ onSubmit, children }: { onSubmit: () => void; children: ReactNode }) {
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit();
  };
  return (
    <form onSubmit={submit} noValidate>
      <Stack>{children}</Stack>
    </form>
  );
}

export function CodeStep(props: { code: string; busy: boolean; onCode: (code: string) => void; onNext: () => void }) {
  return (
    <Form onSubmit={props.onNext}>
      <Text size="sm">
        Nhập mã thiết lập mà lệnh cài in ra trên máy chủ. Mã dùng một lần và có hạn; nhập sai nhiều lần thì mã bị khóa.
      </Text>
      <TextInput
        label="Mã thiết lập"
        placeholder="XXXX-XXXX-XXXX-XXXX-XXXX"
        autoComplete="off"
        spellCheck={false}
        value={props.code}
        onChange={(event) => props.onCode(event.currentTarget.value)}
        styles={{ input: { fontFamily: "monospace" } }}
        data-autofocus
      />
      <Group justify="flex-end">
        <Button type="submit" loading={props.busy} disabled={!props.code.trim()}>
          Tiếp tục
        </Button>
      </Group>
    </Form>
  );
}

export function OrgStep(props: {
  orgName: string;
  orgError: string | null;
  apps: SetupApp[];
  chosen: string[];
  onOrgName: (name: string) => void;
  onToggle: (app: string, on: boolean) => void;
  onBack: () => void;
  onNext: () => void;
}) {
  return (
    <Form onSubmit={props.onNext}>
      <TextInput
        label="Tên org"
        description="Tên hiện trên giao diện; đổi lại được sau này."
        placeholder="Công ty Điện lạnh Bắc Hà"
        value={props.orgName}
        error={props.orgError}
        onChange={(event) => props.onOrgName(event.currentTarget.value)}
        required
      />
      <Stack gap={4}>
        <Text size="sm" fw={600} id="setup-apps">
          Gói bật cho org
        </Text>
        <Text size="xs" c="dimmed">
          Gói không chọn vẫn được cài, bật sau trên trang Ứng dụng.
        </Text>
        <Stack gap="xs" mt="xs" role="group" aria-labelledby="setup-apps">
          {props.apps.map((app) => {
            const needs = requiredNames(props.apps, app);
            return (
              <Checkbox
                key={app.app}
                value={app.app}
                label={app.name}
                description={[app.description, needs.length ? `Cần gói ${needs.join(", ")}` : null]
                  .filter(Boolean)
                  .join(". ")}
                checked={props.chosen.includes(app.app)}
                onChange={(event) => props.onToggle(app.app, event.currentTarget.checked)}
              />
            );
          })}
        </Stack>
      </Stack>
      {props.apps.length === 0 && <Text size="sm">Bản cài chưa có gói nào; cài gói sau bằng make app-install.</Text>}
      <Group justify="space-between">
        <Button variant="default" onClick={props.onBack}>
          Quay lại
        </Button>
        <Button type="submit">Tiếp tục</Button>
      </Group>
    </Form>
  );
}

export type AdminFields = { username: string; displayName: string; email: string };

export function AdminStep(props: {
  admin: AdminFields;
  usernameError: string | null;
  busy: boolean;
  onAdmin: (admin: AdminFields) => void;
  onBack: () => void;
  onFinish: () => void;
}) {
  const set = (key: keyof AdminFields) => (event: { currentTarget: { value: string } }) =>
    props.onAdmin({ ...props.admin, [key]: event.currentTarget.value });
  return (
    <Form onSubmit={props.onFinish}>
      <Text size="sm">
        Tài khoản này quản trị cả org: bật tắt gói, tạo tài khoản cho người khác. Mật khẩu tạm hiện ở bước sau; lần đăng
        nhập đầu phải đặt mật khẩu mới.
      </Text>
      <TextInput
        label="Tên đăng nhập"
        placeholder="admin.bacha"
        autoComplete="off"
        value={props.admin.username}
        error={props.usernameError}
        onChange={set("username")}
        required
      />
      <TextInput label="Tên hiển thị" value={props.admin.displayName} onChange={set("displayName")} required />
      <TextInput label="Email" description="Bỏ trống được." value={props.admin.email} onChange={set("email")} />
      <Alert color="yellow" title="Bấm Hoàn tất là khóa trang này">
        Sau khi hoàn tất, trang thiết lập không mở lại được nữa.
      </Alert>
      <Group justify="space-between">
        <Button variant="default" onClick={props.onBack} disabled={props.busy}>
          Quay lại
        </Button>
        <Button type="submit" loading={props.busy}>
          Hoàn tất
        </Button>
      </Group>
    </Form>
  );
}

export function DoneView({ done, onSignIn }: { done: SetupDone; onSignIn: () => void }) {
  return (
    <Stack>
      <Title order={1} size="h2">
        Đã thiết lập xong
      </Title>
      <Text size="sm">
        <b>{done.org_name}</b> đã sẵn sàng với {done.apps.length} gói. Tài khoản quản trị <b>{done.user.username}</b>{" "}
        dùng mật khẩu tạm dưới đây; lần đăng nhập đầu phải đặt mật khẩu mới.
      </Text>
      <Group gap="sm" wrap="nowrap">
        <TextInput
          aria-label="Mật khẩu tạm"
          value={done.password}
          readOnly
          styles={{ input: { fontFamily: "monospace" } }}
          style={{ flex: 1 }}
        />
        <CopyButton value={done.password}>
          {({ copied, copy }) => (
            <Button onClick={copy} variant={copied ? "filled" : "light"}>
              {copied ? "Đã chép" : "Chép"}
            </Button>
          )}
        </CopyButton>
      </Group>
      <Alert color="yellow" title="Mật khẩu chỉ hiện một lần">
        Rời trang này là không xem lại được. Quên mật khẩu thì người vận hành đặt lại trên trang quản trị Keycloak.
      </Alert>
      {!done.user.enabled && (
        <Alert color="red" title="Tài khoản chưa bật được">
          Thiết lập đã lưu nhưng Keycloak chưa bật tài khoản {done.user.username}. Chép mật khẩu tạm, rồi nhờ người vận
          hành bật tài khoản trên trang quản trị Keycloak trước khi đăng nhập.
        </Alert>
      )}
      <Group justify="flex-end">
        <Button onClick={onSignIn}>Đăng nhập</Button>
      </Group>
    </Stack>
  );
}

export function ClosedView({ done, message, onHome }: { done: boolean; message: string; onHome: () => void }) {
  return (
    <Stack>
      <Title order={1} size="h2">
        {done ? "Bản cài đã thiết lập" : "Không có bước thiết lập"}
      </Title>
      <Text size="sm">{message}</Text>
      <Group justify="flex-end">
        <Button onClick={onHome}>Về trang chủ</Button>
      </Group>
    </Stack>
  );
}
