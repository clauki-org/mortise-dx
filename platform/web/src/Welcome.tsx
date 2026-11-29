// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang chào cho khách chưa đăng nhập (ADR 0077), thay màn chờ đăng nhập trong App.tsx: bìa mang tên, khẩu hiệu, nút
// Đăng nhập và hình minh họa của org, ba điểm nổi bật, ứng dụng đang mở, chân trang có liên hệ. Mọi nội dung đến từ
// tệp tĩnh công khai (welcome.ts), không gọi API dưới /v1, nên trang không bao giờ có dữ liệu nghiệp vụ. Bìa ở
// WelcomeHero.tsx, các phần dưới ở WelcomeSections.tsx, kiểu ở welcome.css.

import { type CSSProperties, useEffect, useState } from "react";
import { useBranding } from "./branding";
import { CUSTOM_SECONDARY } from "./theme";
import { WelcomeHero } from "./WelcomeHero";
import { AppList, Highlights, WelcomeFooter, WelcomeLogo } from "./WelcomeSections";
import { loadPublicApps, type PublicApp } from "./welcome";
import "./welcome.css";

// Màu nhấn của hình và vạch trang trí là sắc 4 của màu phụ. Không khai màu phụ thì không đặt biến, welcome.css dùng
// sắc 0 của màu chính. Màu nhấn không bao giờ là màu chữ: vàng trên trắng dưới 3:1.
function useAccentStyle(): CSSProperties | undefined {
  const { secondaryColor } = useBranding().theme;
  if (!secondaryColor) return undefined;
  const name = typeof secondaryColor === "string" ? secondaryColor : CUSTOM_SECONDARY;
  return { "--welcome-accent": `var(--mantine-color-${name}-4)` } as CSSProperties;
}

function Header({ hasApps, hasContacts }: { hasApps: boolean; hasContacts: boolean }) {
  const { shortName, logo } = useBranding();
  return (
    <header className="wa-top">
      <div className="w-container wa-top-row">
        <span className="w-brand">
          <WelcomeLogo logo={logo} />
          <span className="w-brand-name">{shortName}</span>
        </span>
        {(hasApps || hasContacts) && (
          <nav className="wa-nav" aria-label="Trong trang">
            {hasApps && <a href="#ung-dung">Ứng dụng</a>}
            {hasContacts && <a href="#lien-he">Liên hệ</a>}
          </nav>
        )}
      </div>
    </header>
  );
}

// Phần vẽ tách khỏi phần tải để kiểm thử dựng bằng react-dom/server, nơi useEffect không chạy.
export function Welcome({ apps, onSignIn }: { apps: PublicApp[]; onSignIn: () => void }) {
  const { welcome } = useBranding();
  const accent = useAccentStyle();
  const hasContacts = !!welcome && welcome.contacts.length + welcome.hours.length + welcome.links.length > 0;
  return (
    <div className="welcome welcome-a" style={accent}>
      <Header hasApps={apps.length > 0} hasContacts={hasContacts} />
      <main>
        <WelcomeHero hasContacts={hasContacts} onSignIn={onSignIn} />
        <Highlights />
        <AppList apps={apps} />
      </main>
      <WelcomeFooter />
    </div>
  );
}

// Danh sách ứng dụng tải sau lần vẽ đầu: tên, khẩu hiệu và nút Đăng nhập không phải chờ tệp này.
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
