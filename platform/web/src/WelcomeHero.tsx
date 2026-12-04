// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Bìa của trang chào (Welcome.tsx, ADR 0077): tên org, khẩu hiệu làm tiêu đề cấp 1 duy nhất của trang, giới thiệu, nút
// Đăng nhập. Hình minh họa do welcome.css vẽ theo data-illustration, nằm ngoài cột chữ nên chữ chỉ đứng trên nền trơn.

import { IconArrowRight } from "@tabler/icons-react";
import { useBranding } from "./branding";
import { roleLabel } from "./roleLabels";

export function WelcomeHero({ hasContacts, onSignIn }: { hasContacts: boolean; onSignIn: () => void }) {
  const { name, shortName, welcome } = useBranding();
  return (
    <section className="wa-cover" data-illustration={welcome?.illustration} aria-labelledby="welcome-title">
      <div className="w-container wa-hero">
        <div className="wa-hero-text">
          <p className="wa-eyebrow">{name}</p>
          <h1 id="welcome-title">{welcome?.tagline ?? `Chào mừng đến với ${shortName}`}</h1>
          <p className="wa-intro">{welcome?.intro ?? `${roleLabel("user")} đăng nhập bằng tài khoản do đơn vị cấp.`}</p>
          <div className="wa-actions">
            {/* Nút duy nhất mang chữ "Đăng nhập" trên trang: e2e (support.ts) tìm theo vai trò và tên, Playwright so
                tên theo chuỗi con nên nút thứ hai cùng chữ làm hỏng các bài đăng nhập. */}
            <button type="button" className="wa-signin" onClick={onSignIn}>
              Đăng nhập <IconArrowRight size={20} aria-hidden="true" />
            </button>
            {hasContacts && (
              <a href="#lien-he" className="wa-link">
                Liên hệ và giờ làm việc
              </a>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
