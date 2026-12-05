// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Điểm vào sau khi khởi động: /setup là trang thiết lập lần đầu (SetupPage.tsx), không cần đăng nhập; chưa đăng nhập
// thì hiện trang chào của bản cài (Welcome.tsx), có nút đăng nhập qua Keycloak; đã đăng nhập thì dựng các màn hình
// theo đường dẫn (React Router) trong khung trang, với client GraphQL và bộ nhớ đệm REST dùng chung.

import { Button, Center, Loader, Paper, Stack } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { User } from "oidc-client-ts";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { createBrowserRouter, RouterProvider } from "react-router";
import { Provider } from "urql";
import { AppsPage } from "./AppsPage";
import { AssistantRunsPage } from "./AssistantRunsPage";
import { AuditPage } from "./AuditPage";
import { AuthoritiesPage } from "./AuthoritiesPage";
import { ApiError } from "./api";
import { CALLBACK_PATH, userManager } from "./auth";
import { BrandingPage } from "./BrandingPage";
import { DevicesPage } from "./DevicesPage";
import { NotFound, RouteError } from "./Errors";
import { createGraphqlClient } from "./graphql";
import { Home } from "./Home";
import { LakePage } from "./LakePage";
import { LoginPolicyPage } from "./LoginPolicyPage";
import { NoticeOpen } from "./NoticeOpen";
import { NotificationSettingsPage } from "./NotificationSettingsPage";
import { PackageDraftPage } from "./PackageDraftPage";
import { PackagePage } from "./PackagePage";
import { ProcessDesignerPage } from "./ProcessDesignerPage";
import { SearchPage } from "./SearchPage";
import { SetupPage } from "./SetupPage";
import { Shell } from "./Shell";
import { SimulatorPage } from "./SimulatorPage";
import { ErrorNotice } from "./States";
import { type Session, SessionContext } from "./session";
import { SETUP_PATH } from "./setup";
import { TaskList } from "./TaskList";
import { TaskScreen } from "./TaskScreen";
import { UnitDocumentsPage } from "./UnitDocumentsPage";
import { UsersPage } from "./UsersPage";
import { useAuth } from "./useAuth";
import { WelcomePage } from "./Welcome";

// Nhớ trang đang mở (ví dụ đường dẫn tới một việc được gửi qua tin nhắn) để đăng nhập xong quay lại đúng trang đó.
// Đang ở /callback (đăng nhập vừa lỗi) thì không nhớ: quay lại đó sẽ xử lý lại mã đăng nhập đã dùng.
const signIn = () =>
  userManager.signinRedirect(
    window.location.pathname === CALLBACK_PATH
      ? {}
      : { url_state: `${window.location.pathname}${window.location.search}` },
  );

// Tạo router sau khi đăng nhập xong, không tạo lúc nạp module: lúc đó địa chỉ còn là /callback, và router đọc địa chỉ
// một lần khi tạo nên không thấy lần useAuth thay địa chỉ thành /.
const createRouter = () =>
  createBrowserRouter([
    {
      path: "/",
      element: <Shell />,
      errorElement: <RouteError />,
      children: [
        {
          // Lỗi của một màn hình hiện trong khung trang, menu vẫn dùng được.
          errorElement: <RouteError />,
          children: [
            // Trang chủ là điểm vào sau khi đăng nhập: việc đang chờ rồi lối tắt theo gói (ADR 0051).
            { index: true, element: <Home /> },
            { path: "tasks", element: <TaskList /> },
            { path: "tasks/:taskId", element: <TaskScreen /> },
            { path: "devices", element: <DevicesPage /> },
            // Bật, tắt gói của org (ADR 0065); không nằm dưới apps/ để không trùng địa chỉ của mục menu của gói.
            { path: "packages", element: <AppsPage /> },
            // Cách đăng nhập của từng đơn vị trong org (ADR 0079).
            { path: "login-policy", element: <LoginPolicyPage /> },
            { path: "branding", element: <BrandingPage /> },
            { path: "users", element: <UsersPage /> },
            { path: "process-designer", element: <ProcessDesignerPage /> },
            // Bảng phân cấp thẩm quyền của các đơn vị con (ADR 0086).
            { path: "authorities", element: <AuthoritiesPage /> },
            // Soạn bản nháp cấu hình gói của quản trị đơn vị (ADR 0071), cũng ngoài apps/ vì không thuộc gói nào.
            { path: "package-drafts", element: <PackageDraftPage /> },
            // Nhật ký thay đổi của đơn vị (ADR 0089).
            { path: "audit", element: <AuditPage /> },
            // Giám sát trợ lý của đơn vị (ADR 0091).
            { path: "assistant-runs", element: <AssistantRunsPage /> },
            // Văn bản của trợ lý do quản trị đơn vị tải lên và quản lý (ADR 0118).
            { path: "assistant-documents", element: <UnitDocumentsPage /> },
            // Kho dữ liệu: bảng tổng hợp và dòng gốc đã lưu trữ (ADR 0095).
            { path: "lake", element: <LakePage /> },
            // Giả lập thiết bị cho bản demo (ADR 0104); trang tự báo khi bản cài không bật.
            { path: "device-simulator", element: <SimulatorPage /> },
            // Email và thông báo đẩy (ADR 0085): trang cài đặt của từng người, và đích của liên kết trong thư và tin đẩy.
            { path: "notification-settings", element: <NotificationSettingsPage /> },
            { path: "notices/:noticeId", element: <NoticeOpen /> },
            // Kết quả của ô tìm kiếm chung trên thanh trên cùng (ADR 0093), ngoài apps/ vì gom nhiều gói.
            { path: "search", element: <SearchPage /> },
            // Mục menu của gói; phần đường dẫn sau mục do thành phần của mục tự đọc (ví dụ dòng chi tiết của danh mục).
            { path: "apps/:app/:item/*", element: <PackagePage /> },
            { path: "*", element: <NotFound /> },
          ],
        },
      ],
    },
  ]);

// Chỉ lỗi mạng (status 0) và lỗi 5xx có thể tự hết khi gửi lại. Lỗi 4xx (token hết hạn, thiếu quyền) và dữ liệu
// không đọc được không đổi; thử lại chỉ làm người dùng chờ vài giây mới thấy lý do.
const retry = (failures: number, error: Error) =>
  failures < 3 && (!(error instanceof ApiError) || error.status === 0 || error.status >= 500);

// Khung của màn hình lỗi đăng nhập: một thẻ giữa nền trang của bản cài.
function Gate({ children }: { children: ReactNode }) {
  return (
    <Center mih="100vh" bg="var(--mortise-page-background)" p="md">
      <Paper withBorder shadow="sm" radius="md" p="xl" w={400} maw="100%">
        <Stack>{children}</Stack>
      </Paper>
    </Center>
  );
}

export function App() {
  // Trang thiết lập lần đầu (ADR 0109) mở khi bản cài chưa có tài khoản nào, nên chọn trước khi useAuth chạy: không
  // chuyển sang Keycloak, không đọc phiên đăng nhập.
  if (window.location.pathname === SETUP_PATH) return <SetupPage />;
  return <SignedApp />;
}

function SignedApp() {
  const auth = useAuth();
  switch (auth.status) {
    case "loading":
      return (
        <Center h="100vh">
          <Loader aria-label="Đang tải" />
        </Center>
      );
    case "error":
      return (
        <Gate>
          <ErrorNotice title="Không đăng nhập được" error={new Error(auth.message)}>
            Thử lại sau ít phút; nếu vẫn lỗi, báo bộ phận kỹ thuật.
          </ErrorNotice>
          <Button onClick={signIn}>Đăng nhập lại</Button>
        </Gate>
      );
    case "signed-out":
      return <WelcomePage onSignIn={signIn} />;
    case "signed-in":
      return <SignedIn user={auth.user} />;
  }
}

function SignedIn({ user }: { user: User }) {
  // Token được làm mới thì oidc-client-ts phát đối tượng user mới. Các client đọc token qua ref lúc gửi yêu cầu, nên
  // không phải tạo lại client và dữ liệu đã tải không bị xóa mỗi lần làm mới. Ref được ghi ngay khi vẽ thay vì trong
  // useEffect, để yêu cầu gửi trong lần vẽ đầu sau khi làm mới đã dùng token mới; giá trị ghi chỉ phụ thuộc props.
  const latest = useRef(user);
  latest.current = user;
  const [queryClient] = useState(() => new QueryClient({ defaultOptions: { queries: { retry } } }));
  const [router] = useState(createRouter);
  // Router nghe sự kiện điều hướng của trình duyệt; gỡ khi phiên kết thúc để không còn router cũ chạy ngầm.
  useEffect(() => () => router.dispose(), [router]);
  const graphql = useMemo(() => createGraphqlClient(() => latest.current.access_token), []);
  const session = useMemo<Session>(() => ({ user, getToken: () => latest.current.access_token }), [user]);
  return (
    <SessionContext value={session}>
      <QueryClientProvider client={queryClient}>
        <Provider value={graphql}>
          <RouterProvider router={router} />
        </Provider>
      </QueryClientProvider>
    </SessionContext>
  );
}
