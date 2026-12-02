// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang thiết lập lần đầu /setup (ADR 0109), mở trước khi có tài khoản nào: App.tsx vẽ trang này thay cho đăng nhập khi
// địa chỉ là /setup. Ba bước: mã thiết lập (máy chủ trả danh sách gói khi mã đúng), tên org và gói, tài khoản quản trị;
// bước cuối gửi tất cả trong một lần. Mã chỉ giữ trong bộ nhớ của trang, không ghi vào localStorage hay địa chỉ. Lỗi
// hiện bằng lời của máy chủ (mã sai còn mấy lượt, hết hạn, đã khóa); 410 ở bất kỳ bước nào chuyển sang màn hình khóa.

import { Center, Loader, Paper, Stack } from "@mantine/core";
import { type ReactNode, useEffect, useState } from "react";
import { type AdminFields, AdminStep, ClosedView, CodeStep, DoneView, OrgStep, StepHeader } from "./SetupParts";
import { ErrorNotice } from "./States";
import {
  checkCode,
  completeSetup,
  fetchGate,
  isClosed,
  orgProblem,
  type SetupApp,
  type SetupDone,
  type SetupGate,
  toggleApp,
  usernameProblem,
} from "./setup";

function Frame({ children }: { children: ReactNode }) {
  return (
    <Center mih="100vh" bg="var(--mortise-page-background)" p="md">
      <Paper withBorder shadow="sm" radius="md" p="xl" w={520} maw="100%" component="main">
        <Stack>{children}</Stack>
      </Paper>
    </Center>
  );
}

const goHome = () => window.location.assign("/");

export function SetupPage() {
  const [gate, setGate] = useState<SetupGate | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [step, setStep] = useState(0);
  const [code, setCode] = useState("");
  const [apps, setApps] = useState<SetupApp[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [orgName, setOrgName] = useState("");
  const [orgError, setOrgError] = useState<string | null>(null);
  const [admin, setAdmin] = useState<AdminFields>({ username: "", displayName: "", email: "" });
  const [usernameError, setUsernameError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState<SetupDone | null>(null);

  useEffect(() => {
    fetchGate().then(setGate, setLoadError);
  }, []);

  // Lỗi 410 nghĩa là bản cài đã thiết lập (có thể ở thẻ khác): khóa trang thay vì để người dùng thử tiếp.
  const fail = (failure: unknown) => {
    if (isClosed(failure)) setGate({ open: false, done: true, message: (failure as Error).message });
    else setError(failure);
  };

  const submitCode = async () => {
    setBusy(true);
    setError(null);
    try {
      const found = await checkCode(code.trim());
      setApps(found.apps);
      setChosen(found.apps.filter((a) => a.enabled).map((a) => a.app));
      setStep(1);
    } catch (failure) {
      fail(failure);
    } finally {
      setBusy(false);
    }
  };

  const submitOrg = () => {
    const problem = orgProblem(orgName);
    setOrgError(problem);
    if (!problem) {
      setError(null);
      setStep(2);
    }
  };

  const finish = async () => {
    const problem = usernameProblem(admin.username);
    setUsernameError(problem);
    if (problem) return;
    setBusy(true);
    setError(null);
    try {
      setDone(
        await completeSetup({
          code: code.trim(),
          org_name: orgName.trim(),
          apps: chosen,
          admin: {
            username: admin.username.trim().toLowerCase(),
            display_name: admin.displayName.trim() || admin.username.trim(),
            email: admin.email.trim() || null,
          },
        }),
      );
      // Mã đã dùng xong; không giữ lại trong bộ nhớ của trang.
      setCode("");
    } catch (failure) {
      fail(failure);
    } finally {
      setBusy(false);
    }
  };

  if (loadError) {
    return (
      <Frame>
        <ErrorNotice title="Không mở được trang thiết lập" error={loadError} onRetry={() => window.location.reload()} />
      </Frame>
    );
  }
  if (gate === null) {
    return (
      <Center h="100vh">
        <Loader aria-label="Đang tải" />
      </Center>
    );
  }
  if (done) {
    return (
      <Frame>
        <DoneView done={done} onSignIn={goHome} />
      </Frame>
    );
  }
  if (!gate.open) {
    return (
      <Frame>
        <ClosedView done={gate.done} message={gate.message} onHome={goHome} />
      </Frame>
    );
  }
  return (
    <Frame>
      <StepHeader step={step} />
      {error !== null && <ErrorNotice title="Chưa làm được" error={error} />}
      {step === 0 && <CodeStep code={code} busy={busy} onCode={setCode} onNext={submitCode} />}
      {step === 1 && (
        <OrgStep
          orgName={orgName}
          orgError={orgError}
          apps={apps}
          chosen={chosen}
          onOrgName={setOrgName}
          onToggle={(app, on) => setChosen(toggleApp(apps, chosen, app, on))}
          onBack={() => setStep(0)}
          onNext={submitOrg}
        />
      )}
      {step === 2 && (
        <AdminStep
          admin={admin}
          usernameError={usernameError}
          busy={busy}
          onAdmin={setAdmin}
          onBack={() => setStep(1)}
          onFinish={finish}
        />
      )}
    </Frame>
  );
}
