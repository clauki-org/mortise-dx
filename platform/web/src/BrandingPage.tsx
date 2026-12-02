// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Thương hiệu" của quản trị org (ADR 0108): đổi tên, tên ngắn, khẩu hiệu, logo, màu chính và nền trang của bản
// cài, xem trước và kiểm tương phản trước khi lưu, hay bỏ bản ghi để dùng lại branding.json. Logo tải qua /v1/files
// (quét mã độc) rồi mới gắn vào bản nháp. workflow-api kiểm quyền và kiểm lại; trang chào, giao diện và trang đăng
// nhập đọc thương hiệu mới ở lần tải trang sau. Shell.tsx chỉ đặt trang lên menu cho quản trị org.

import {
  Alert,
  Button,
  ColorInput,
  FileButton,
  Group,
  Modal,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useOrgAdmin } from "./AppsPage";
import { ApiError, uploadFile } from "./api";
import { BrandPreview, DraftCheck, SavedNotice } from "./BrandingParts";
import {
  type BrandingAdmin,
  type BrandingJson,
  baseOf,
  draftProblems,
  fetchBrandingAdmin,
  fetchFileBranding,
  isPalette,
  LOGO_TYPES,
  logoProblem,
  resetBranding,
  saveBranding,
  shadesFrom,
  taglineOf,
  uploadedLogoPath,
  withField,
  withTagline,
} from "./brandingAdmin";
import { errorText } from "./errorText";
import { PageHeader } from "./PageHeader";
import { ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

const KEY = ["branding-admin"];
const CUSTOM = "custom";
// Màu xanh lá làm điểm xuất phát của "Màu tự chọn": không có trong bảng màu có tên vì sắc 8 của Mantine chưa đạt AA.
const CUSTOM_START = "#2f9e44";
const COLOR_OPTIONS = [
  { value: "blue", label: "Xanh dương" },
  { value: "indigo", label: "Chàm" },
  { value: "violet", label: "Tím" },
  { value: "grape", label: "Tím nho" },
  { value: "pink", label: "Hồng" },
  { value: "dark", label: "Xám đậm" },
  { value: CUSTOM, label: "Màu tự chọn" },
];
const BACKGROUND_OPTIONS = [
  { value: "gray", label: "Xám nhạt" },
  { value: "white", label: "Trắng" },
  { value: "tint", label: "Nhạt theo màu chính" },
];

type Saved = { result: BrandingAdmin; reset: boolean };

const textOf = (value: unknown) => (typeof value === "string" ? value : "");

function readDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

type EditorProps = {
  admin: BrandingAdmin;
  initial: BrandingJson;
  saved: Saved | null;
  onSaved: (saved: Saved | null) => void;
};

function Editor({ admin, initial, saved, onSaved }: EditorProps) {
  const { getToken } = useSession();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<BrandingJson>(initial);
  // Logo vừa chọn xem trước bằng data: (CSP cho phép), vì đường /brand/org-logo-* chỉ mở khi bản ghi đã lưu.
  const [logoSrc, setLogoSrc] = useState<string | null>(typeof initial.logo === "string" ? initial.logo : null);
  const [logoError, setLogoError] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const problems = draftProblems(draft);
  const set = (key: string, value: unknown) => {
    onSaved(null);
    setDraft((current) => withField(current, key, value));
  };
  const done = async (result: BrandingAdmin, reset: boolean) => {
    onSaved({ result, reset });
    await queryClient.invalidateQueries({ queryKey: KEY });
  };
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const info = await uploadFile<{ id: string }>(getToken(), file);
      return { path: uploadedLogoPath(info.id, file.type), preview: await readDataUrl(file) };
    },
    onSuccess: ({ path, preview }) => {
      set("logo", path);
      setLogoSrc(preview);
    },
  });
  const save = useMutation({
    mutationFn: () => saveBranding(getToken(), draft),
    onSuccess: (result) => done(result, false),
  });
  const reset = useMutation({
    mutationFn: () => resetBranding(getToken()),
    onSuccess: (result) => {
      setConfirmReset(false);
      return done(result, true);
    },
  });
  const pickLogo = (file: File | null) => {
    if (!file) return;
    const problem = logoProblem(file, admin.logo_max_bytes);
    setLogoError(problem);
    if (!problem) upload.mutate(file);
  };
  const colorChoice = isPalette(draft.color) ? draft.color : CUSTOM;
  const failure = save.error ?? upload.error ?? reset.error;

  return (
    <Stack gap="lg">
      <Text size="sm" c="dimmed">
        {admin.record
          ? `Đang dùng thương hiệu chỉnh trên trang này, sửa lần cuối bởi ${admin.record.updated_by}.`
          : "Đang dùng tệp branding.json của bản cài. Lưu ở đây thì giao diện dùng thương hiệu mới thay cho tệp."}
      </Text>
      {saved && <SavedNotice result={saved.result} reset={saved.reset} />}
      {failure && (
        <Alert color="red" title="Chưa lưu được" role="alert">
          {errorText(failure).text}
        </Alert>
      )}
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="xl">
        <Stack gap="md">
          <TextInput
            label="Tên đầy đủ"
            description="Trên trang chào, thanh trên và trang đăng nhập."
            value={textOf(draft.name)}
            maxLength={80}
            onChange={(event) => set("name", event.currentTarget.value)}
          />
          <TextInput
            label="Tên ngắn"
            description="Thanh trên của màn hình hẹp."
            value={textOf(draft.short_name)}
            maxLength={24}
            onChange={(event) => set("short_name", event.currentTarget.value)}
          />
          <TextInput
            label="Khẩu hiệu"
            description="Một dòng dưới tên; bỏ trống được."
            value={taglineOf(draft)}
            maxLength={80}
            onChange={(event) => {
              const value = event.currentTarget.value;
              onSaved(null);
              setDraft((current) => withTagline(current, value));
            }}
          />
          <Stack gap={4}>
            <Text size="sm" fw={500}>
              Logo
            </Text>
            <Text size="xs" c="dimmed">
              Ảnh PNG hay WebP, tối đa {Math.floor(admin.logo_max_bytes / 1024)} KB. Tệp được quét mã độc trước khi lưu.
            </Text>
            <Group gap="xs">
              <FileButton onChange={pickLogo} accept={Object.keys(LOGO_TYPES).join(",")}>
                {(props) => (
                  <Button {...props} variant="light" loading={upload.isPending}>
                    Chọn logo
                  </Button>
                )}
              </FileButton>
              {typeof draft.logo === "string" && (
                <Button
                  variant="subtle"
                  onClick={() => {
                    set("logo", undefined);
                    setLogoSrc(null);
                  }}
                >
                  Bỏ logo
                </Button>
              )}
            </Group>
            {logoError && (
              <Text size="sm" c="red" role="alert">
                {logoError}
              </Text>
            )}
          </Stack>
          <Select
            label="Màu chính"
            data={COLOR_OPTIONS}
            value={colorChoice}
            allowDeselect={false}
            onChange={(value) => {
              if (!value) return;
              set("color", value === CUSTOM ? shadesFrom(baseOf(draft.color) ?? CUSTOM_START) : value);
            }}
          />
          {colorChoice === CUSTOM && (
            <ColorInput
              label="Màu tự chọn"
              description="Nút dùng sắc đậm hơn màu này; màu quá nhạt sẽ không đạt độ tương phản."
              format="hex"
              value={baseOf(draft.color) ?? CUSTOM_START}
              onChange={(value) => {
                if (/^#[0-9a-fA-F]{6}$/.test(value)) set("color", shadesFrom(value));
              }}
            />
          )}
          <Select
            label="Nền trang"
            data={BACKGROUND_OPTIONS}
            value={textOf(draft.background) || "gray"}
            allowDeselect={false}
            onChange={(value) => value && set("background", value)}
          />
        </Stack>
        <Stack gap="md">
          <BrandPreview draft={draft} logoSrc={logoSrc} />
          <DraftCheck problems={problems} />
        </Stack>
      </SimpleGrid>
      <Group gap="sm">
        <Button
          onClick={() => save.mutate()}
          loading={save.isPending}
          disabled={problems.length > 0 || upload.isPending}
        >
          Lưu
        </Button>
        {admin.record && (
          <Button variant="subtle" onClick={() => setConfirmReset(true)}>
            Dùng lại tệp branding.json
          </Button>
        )}
      </Group>
      <Modal opened={confirmReset} onClose={() => setConfirmReset(false)} title="Dùng lại tệp branding.json?">
        <Stack gap="md">
          <Text size="sm">
            Thương hiệu chỉnh trên trang này bị bỏ. Giao diện và trang đăng nhập dùng lại tệp của bản cài
            {admin.file_name ? ` (${admin.file_name})` : ""}.
          </Text>
          <Group justify="flex-end" gap="sm">
            <Button variant="subtle" onClick={() => setConfirmReset(false)}>
              Thôi
            </Button>
            <Button color="red" onClick={() => reset.mutate()} loading={reset.isPending}>
              Dùng lại tệp
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}

function Board() {
  const { getToken } = useSession();
  const admin = useQuery({ queryKey: KEY, queryFn: () => fetchBrandingAdmin(getToken()) });
  // Lời báo sau khi lưu nằm ở đây: lưu xong thì bản nháp dựng lại (key bên dưới) mà lời báo vẫn còn.
  const [saved, setSaved] = useState<Saved | null>(null);
  const file = useQuery({
    queryKey: [...KEY, "file"],
    queryFn: () => fetchFileBranding(),
    enabled: admin.data !== undefined && admin.data.record === null,
  });
  if (admin.isPending) return <Loading what="thương hiệu" />;
  // Bản cài có nhiều đơn vị gốc: chỉ đơn vị chạy bản cài (MORTISE_ORG_TENANT) đổi được thương hiệu, nên quản trị của
  // đơn vị gốc khác thấy lời giải thích thay vì lỗi.
  if (admin.error instanceof ApiError && admin.error.status === 403) return <NotOrgOwner />;
  if (admin.error) {
    return <ErrorNotice title="Không đọc được thương hiệu" error={admin.error} onRetry={() => admin.refetch()} />;
  }
  const record = admin.data.record;
  if (!record && file.isPending) return <Loading what="thương hiệu" />;
  const initial = record?.branding ?? file.data ?? { name: "", short_name: "", color: "blue" };
  // key: lưu hay bỏ bản ghi thì bản nháp bắt đầu lại từ thương hiệu đang dùng.
  return (
    <Editor key={record?.updated_at ?? "file"} admin={admin.data} initial={initial} saved={saved} onSaved={setSaved} />
  );
}

function NotOrgOwner() {
  return (
    <Alert color="yellow" title="Thương hiệu do đơn vị gốc khác quản lý">
      Thương hiệu áp cho cả bản cài và chỉ quản trị của đơn vị gốc chạy bản cài đổi được.
    </Alert>
  );
}

export function BrandingPage() {
  const orgAdmin = useOrgAdmin();
  const header = (
    <PageHeader
      title="Thương hiệu"
      description="Tên, khẩu hiệu, logo và màu của bản cài. Trang chào, giao diện và trang đăng nhập đổi theo ở lần tải trang sau."
    />
  );
  if (orgAdmin === undefined) return <Loading what="thương hiệu" />;
  return (
    <>
      {header}
      {orgAdmin ? (
        <Board />
      ) : (
        <Alert color="yellow" title="Chỉ quản trị org mở được trang này">
          Trang này dành cho quản trị của đơn vị gốc của org.
        </Alert>
      )}
    </>
  );
}
