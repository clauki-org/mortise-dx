<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0088. Mô hình dữ liệu khai báo: bộ sinh ghi tệp của gói, quyền từ mẫu đã review

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Viết một gói khai báo ([ADR 0022](0022-declarative-packages.md)) vẫn cần người viết SQL và quyền Hasura: bảng có
`tenant_id`, khóa ngoại ghép, nhật ký ([ADR 0009](0009-tamper-evident-audit-log.md)), quyền lọc theo tenant và theo
người tạo. Người không lập trình chỉ mô tả được đối tượng, trường, quan hệ và ai được xem, sửa (#331).

Ba điều quyết định cách làm:

- **Ai chạy DDL.** Cài gói là lệnh của người vận hành (`make app-install`). [ADR 0059](0059-custom-fields.md) đã loại
  DDL lúc chạy cho trường tùy chỉnh: vai trò Hasura của người dùng không được có quyền đó, và cột thêm ngoài migration
  làm lệch lịch sử migration của gói. Một dịch vụ web chạy DDL sẽ giữ quyền chủ CSDL và khóa quản trị Hasura; chiếm
  được tài khoản quản trị org là có đường tới DDL.
- **Lỗi của bộ sinh mở mọi gói sinh ra.** Lint hiện có chỉ đòi `filter`, `check` có điều kiện tenant. Cột người tạo cho
  client ghi, điều kiện "của tôi" bị bỏ, khóa ngoại một cột trỏ sang dòng của tenant khác, bảng thiếu nhật ký, migration
  có `GRANT` hay `DROP` đều qua được.
- **Đổi tên.** Nhật ký thay đổi lưu dòng theo tên cột; đổi tên cột làm dòng nhật ký cũ trỏ sai.

## Quyết định

- **Mô hình là tệp `apps/<gói>/model.yaml`** theo `contracts/model.schema.json`. `make model-gen APP=<gói>`
  (`scripts/model_gen.py`) ghi các tệp của một gói thường: migration tạo bảng và view số đo, `hasura/tables.yaml`,
  danh mục, biểu mẫu, `app.yaml`. Người vận hành cài bằng `make app-install` như mọi gói. Không đường web nào chạy DDL
  hay đổi metadata Hasura; giao diện hay trợ lý soạn mô hình về sau chỉ ra được tệp này.
- **Mã ASCII không đổi, nhãn đổi tự do.** Mã thực thể, trường, lựa chọn (`[a-z][a-z0-9_]*`, tối đa 40 ký tự) thành tên
  bảng, cột, giá trị trong CSDL; bộ sinh từ chối từ khóa của PostgreSQL và cột hệ thống. Đổi nhãn không sinh DDL.
- **Danh sách đóng.**
  - Tám kiểu trường: `text` (200 ký tự), `long_text` (4000), `integer` (`bigint`), `decimal` (`numeric(14, 2)`),
    `boolean` (luôn có giá trị, mặc định không), `date`, `choice` (`CHECK ... IN`), `code` (bắt buộc, duy nhất theo
    tenant).
  - Hai loại quan hệ: `belongs_to` (thuộc về) và `part_of` (là một phần của, quyền đi theo dòng cha). Cả hai là cột
    `<quan hệ>_id` với khóa ngoại ghép `(tenant_id, <quan hệ>_id)` tới `(tenant_id, id)` của bảng đích, `RESTRICT`. Đích
    chỉ là thực thể khai trước trong cùng mô hình.
  - Quyền của `user` và `manager`: đọc và ghi, mỗi thứ `none`, `own` (dòng do chính mình tạo) hay `unit` (cả đơn vị);
    ghi không rộng hơn đọc. `tenant_admin` luôn đọc, ghi cả đơn vị và là vai trò duy nhất được xóa.
  - Số đo: `count`, `sum`, `avg`, không nhóm (mỗi tenant một dòng), theo một trường `choice` bắt buộc (mỗi cặp tenant
    và lựa chọn một dòng, xem phần bổ sung về bảng điều hành) hay theo tháng của một trường `date`. Mỗi số đo là một
    view; chỉ vai trò đọc được cả đơn vị mới đọc view.
- **Mọi bảng sinh ra có** `tenant_id NOT NULL` trỏ `core.tenants`, `created_by`, `created_by_name`, `created_at`,
  `updated_at`, `UNIQUE (tenant_id, id)`, và gọi `core.audit_attach`, `platform.row_version_attach`,
  `platform.custom_fields_attach`.
- **Quyền từ mẫu đã review** (`scripts/model-templates.yaml`). Mỗi tổ hợp thao tác và mức có một đoạn YAML viết tay;
  bộ sinh chỉ thay tên bảng, cột, quan hệ. `tenant_id` và người tạo đặt từ token (`set`), không nằm trong cột ghi được.
  Mẫu SQL nằm cùng tệp.
- **Kết quả xác định và có dấu.** Mỗi tệp sinh mang dòng "Sinh bởi scripts/model_gen.py" kèm phiên bản bộ sinh, phiên
  bản mẫu và `model_version`. Dấu thời gian của migration lấy lại từ tên tệp đã có. Bộ sinh không ghi đè tệp viết tay.
  `make model-check`, chạy trong `make check-fast`, sinh lại mọi gói có `model.yaml` và so từng byte.
- **Bộ kiểm độc lập** `scripts/check-model-package.py`, không dùng chung mã hay mẫu với bộ sinh, chạy cho mọi gói trong
  `make check-fast`:
  - mọi gói: cột tenant và người tạo không ghi được từ client, người tạo đặt từ token; khóa ngoại tới bảng khác có
    `tenant_id` ở cả hai phía; bảng tạo ra có `core.audit_attach`; phần up của migration không `GRANT`, `REVOKE`,
    `DROP`, `OWNER TO`;
  - gói có `model.yaml`: quyền từng vai trò đúng mức trong mô hình, điều kiện "của tôi" còn nguyên kể cả qua dòng cha,
    chỉ `tenant_admin` xóa, view số đo chỉ cho vai trò đọc cả đơn vị, khóa ngoại chỉ tới `core.tenants` và bảng của
    gói, mỗi quan hệ có khóa ngoại ghép và quan hệ Hasura trỏ đúng bảng, đúng cột.
  Lỗi đã có của gói viết tay ghi nguyên văn trong danh sách `KNOWN` của bộ kiểm; lỗi mới thì dừng.
  `scripts/test_model_check.py` cố ý làm hỏng từng mẫu và đòi bộ kiểm báo đúng lỗi.
- Gói có `model.yaml` luôn qua `scripts/check-declarative.sh`, không cần ghi tên vào `DECLARATIVE_APPS`.

## Hệ quả

- Người viết gói có bảng, quyền, danh mục, biểu mẫu mà không viết SQL hay quyền. Gói mẫu `apps/equipment-register`
  (phòng, thiết bị, phiếu báo hỏng, lần sửa chữa) sinh từ mô hình; chưa nằm trong mẫu cài hay `make smoke`.
- Đổi mô hình khi đã có dữ liệu: xem phần bổ sung ngày 2026-12-02.
- Danh mục đọc bằng vai trò `user`, nên mô hình đòi `user` đọc được mọi thực thể; `none` chỉ dùng cho quyền ghi của
  `user` và cho `manager`.
- Chưa có: "giao cho người khác" (cần nối danh bạ của [ADR 0097](0097-unit-user-admin.md)), tệp đính kèm (`core.files`
  chưa có `UNIQUE (tenant_id, id)`), nhiều với nhiều, tham chiếu bảng của gói khác. Thẻ số trên bảng điều hành từ view
  số đo và lớp ngữ nghĩa cho trợ lý: phần bổ sung về bảng điều hành và lớp ngữ nghĩa.
- Bộ kiểm đọc SQL bằng biểu thức chính quy, không phân tích cú pháp; đủ cho dạng lệnh của gói khai báo.
- Migration và quyền sinh ra chưa được cài thử trên PostgreSQL và Hasura; chỉ mới qua `make check-fast`. Bài kiểm cách
  ly hai tenant trên CSDL thật đã viết (`apps/equipment-register/tests/smoke.sh`), chưa chạy, chưa nằm trong CI.
- Chưa làm so với thiết kế đầy đủ: "của tôi" theo người tự nhận dòng (`claimer`).
- Với gói viết tay, khóa ngoại một cột tới `core.tenants` được nhận ở mọi cột (cột đó là mã một tenant, như tenant
  đăng tin của `facilities-commune`); gói sinh chỉ có `tenant_id` trỏ `core.tenants`.
- Bộ kiểm độc lập báo tám lỗi đã biết của gói viết tay (khóa ngoại một cột tới `core.files` ở `drive`, `field-ops`,
  `facilities-commune`; bảng dữ liệu chung và đăng ký nhận liên xã của `facilities-commune`); chúng nằm trong `KNOWN`.

## Bổ sung 2026-12-02 (#331): đổi mô hình khi đã có dữ liệu

- **Bản chụp theo phiên bản.** Mỗi lần sinh để lại `schema/model/v<N>.yaml`: mô hình N, phiên bản bộ sinh và mẫu lúc
  sinh, tên và băm sha256 của migration sinh từ nó. Migration đầu tạo bảng; migration N sau đó sinh từ hiệu của bản
  chụp N-1 và N (`scripts/model_snapshot.py`, `scripts/model_evolve.py`). Đổi chỉ nhãn hay quyền thì bản chụp không có
  migration. `make model-check` sinh lại cả chuỗi từ bản chụp; bộ sinh không ghi lại migration hay bản chụp đã có.
  Gói sinh trước bổ sung này nhận bản chụp v1 khi migration sinh lại trùng từng byte tệp đã có.
- **Loại thay đổi.**
  - Sinh luôn: thêm thực thể, trường không bắt buộc (hay có giá trị sẵn: `boolean`, `choice` có `default`), lựa chọn,
    quan hệ `belongs_to` không bắt buộc, số đo; bỏ bắt buộc; `text` sang `long_text`; đổi `default`.
  - Cần kế hoạch: thêm trường hay quan hệ bắt buộc vào bảng đã có, trường `code` mới, đổi sang bắt buộc, bỏ lựa chọn,
    `long_text` sang `text`. `make model-gen ... PLAN=1` in SQL và câu đếm dòng làm migration dừng, nhắc `make backup`;
    chỉ ghi khi có thêm `CONFIRM=yes`, và header migration ghi thay đổi đã xác nhận. Migration không sửa dữ liệu: dòng
    vi phạm làm cả migration dừng trong giao dịch của dbmate.
  - Từ chối: đổi mã gói, thực thể, trường, quan hệ, lựa chọn; đổi kiểu khác `text` và `long_text`; bỏ thực thể, trường,
    quan hệ, số đo; đổi cách tính số đo; thêm `part_of` cho thực thể đã có. Thông báo nói cách làm thay.
  - Mô hình không khai giới hạn độ dài riêng (giới hạn cố định theo kiểu), nên "nới giới hạn" chỉ là `text` sang
    `long_text`.
- **Hai dạng DROP được nhận** trong phần up: `ALTER COLUMN ... DROP NOT NULL` và thay CHECK bằng chính tên đó trong một
  câu (`DROP CONSTRAINT x, ADD CONSTRAINT x`), chỉ ở gói sinh từ mô hình, nơi bộ kiểm đối chiếu từng câu với bản chụp;
  gói viết tay chỉ được `DROP VIEW <tên>;` để dựng lại view (ADR 0110), mọi DROP khác vẫn bị cấm. Tên CHECK là tên PostgreSQL tự đặt `<bảng>_<cột>_check`;
  tên quá 63 ký tự thì bộ sinh từ chối đổi ràng buộc đó. Phần down của migration nối tiếp chỉ gỡ cái đã thêm; ràng buộc
  đã nới hay siết không lùi, để gỡ gói không kẹt vì dữ liệu ghi sau.
- **Bộ kiểm độc lập** (`scripts/check_model_chain.py`, không dùng chung mã với bộ sinh): bản chụp liền nhau, bản cuối
  trùng `model.yaml`; băm của mọi migration đúng như bản chụp ghi; mỗi câu của migration nối tiếp thuộc danh sách dạng
  câu đóng và ứng với một mục của hiệu hai bản chụp, đủ cả hai chiều; hiệu không có thay đổi bị từ chối.
- **Giới hạn.** "Migration đã áp" kiểm bằng băm ghi trong repo, không đối chiếu git hay CSDL đang chạy: sửa cả
  migration lẫn bản chụp thì chỉ người review thấy. Đổi mẫu SQL làm đổi migration cũ thì `make model-check` báo, nên
  mẫu SQL hiện có không đổi được với gói đã sinh. Cài lại gói sau migration nối tiếp nạp lại lược đồ của Hasura trước
  khi áp quyền (`scripts/hasura-metadata.py apply` với tệp của gói); `make seed` không làm bước này.
- Gói mẫu: mô hình 2 thêm trường "Hạn bảo hành" (`han_bao_hanh`, `date`, không bắt buộc) của thiết bị. Trường "Ngày mua"
  mà #331 lấy làm ví dụ đã có từ mô hình 1.

## Bổ sung 2026-12-02 (#331): bảng điều hành và lớp ngữ nghĩa từ số đo

Bản đầu chỉ sinh view số đo; chưa có thẻ số trên bảng điều hành và chưa có lớp ngữ nghĩa cho trợ lý. Bổ sung:

- **View theo lựa chọn có đủ nhóm.** View nhóm theo trường `choice` có một dòng cho mọi cặp tenant và lựa chọn, kể cả
  khi bằng 0, theo quy ước của [ADR 0033](0033-dashboard-component.md). Trường nhóm phải bắt buộc (`required: true`):
  dòng để trống không thuộc lựa chọn nào nên sẽ không được đếm. View theo tháng chỉ có tháng có dữ liệu.
  Đây là đổi mẫu SQL đã có; gói mẫu chưa phát hành nên migration và bản chụp v1, v2 của nó được sinh lại (băm mới)
  thay vì thêm mô hình 3. Gói đã cài ở đâu đó thì không đổi được như vậy (xem "Giới hạn" ở phần bổ sung trên).
  Khi đổi mô hình: thêm số đo có nhóm là cộng thêm; đổi `group_by` là đổi cách tính, bị từ chối. Thêm hay bỏ lựa chọn
  của trường nhóm thì migration nối tiếp thay view bằng `CREATE OR REPLACE VIEW` (cùng tên, cùng cột) với danh sách
  lựa chọn mới; `scripts/check_model_chain.py` đòi câu đó và đòi danh sách `VALUES` của view đúng các lựa chọn của
  mô hình.
- **Bảng điều hành** (`dashboards/overview.yaml`, mục menu `dashboard`, chỉ khi mô hình có số đo;
  `scripts/model_dashboard.py`): số không nhóm thành một khối thẻ số, số nhóm thành biểu đồ cột ngang kèm bảng số
  liệu (theo tháng: 24 tháng mới nhất). Nhãn và lời mô tả ghép từ nhãn tiếng Việt của mô hình; tên view, cột chỉ ở
  "Xem cách tính". Vai trò của khối là mọi vai trò đọc được view, từ thấp lên (`user`, rồi `manager`, rồi
  `tenant_admin`), không khai khi `user` đọc được; `user` không đọc được view nào thì mục menu chỉ hiện cho các vai
  trò có khối. Từ 2026-12-04 khối khai danh sách vai trò ([ADR 0030](0030-form-component.md)), nên tài khoản chỉ có
  `tenant_admin` cũng thấy khối của `manager`; biểu mẫu sinh ra khai vai trò ghi theo cùng cách.
- **Lớp ngữ nghĩa** (`assistant/semantics.yaml`, khóa `semantics` của `app.yaml`, [ADR 0084](0084-data-assistant-intents.md);
  `scripts/model_assistant.py`): mỗi thực thể một mục, đọc "của tôi" là `assigned_to_me` (dòng do chính người hỏi
  tạo), "cả đơn vị" là `whole_unit`, `none` thì vai trò không có trong `rowsets`; chiều lọc từ trường `choice`, trường
  thời gian từ trường `date`, số đo là số dòng. Mỗi view số đo một mục chỉ trả số, chỉ cho vai trò đọc cả đơn vị;
  số nhóm theo đếm hay tổng thì cộng được giữa các nhóm, trung bình thì không. Chưa sinh `joins`.
- **Mục "Hỏi dữ liệu"** (`assistant/ask.yaml`, mục `ask`, [ADR 0027](0027-data-assistant-guarded-graphql.md)): nguồn là
  mọi bảng và các view số đo mà `user` đọc được, vì mục `data` chạy bằng vai trò `user`; mỗi nguồn một câu mẫu. Gói
  không có văn bản nên mục chỉ hỏi dữ liệu; với `ASSISTANT_DATA_MODE=intents` trợ lý trả lời theo lớp ngữ nghĩa.
- **Bộ kiểm độc lập** thêm `scripts/check_model_outputs.py`: suy từ `model.yaml` ai đọc được bảng, view nào, rồi đòi
  khối của bảng điều hành, nguồn của mục trợ lý và tập dòng của lớp ngữ nghĩa không đưa bảng, view hay cột tới vai
  trò mà mô hình không cho đọc, và mục bảng điều hành không hiện cho vai trò không có khối nào đọc được.

Công thức nghiệp vụ phức tạp (như diện tích được phép theo biên chế) vẫn là view viết tay trong migration của một gói
thường; số đo khai báo chỉ có đếm, tổng, trung bình trên một bảng. Bảng điều hành, mục trợ lý và lớp ngữ nghĩa sinh ra
mới qua các bước của `make check-fast`; bộ nạp lớp ngữ nghĩa của trợ lý (`semantic_layer.package`,
`semantic_view.askable`) đã chạy tay trên tệp sinh ra ngày 2026-12-02. Chưa mở trên bản cài thật.
Soạn mô hình trên giao diện hay qua trợ lý vẫn ngoài phạm vi: chỉ bộ sinh ghi tệp, không đường web nào chạy DDL.

## Bổ sung 2026-12-05: vai trò rộng trước, `write` của trường, biểu tượng riêng

- **Danh mục và biểu mẫu sửa** khai mọi vai trò có quyền, vai trò thấy cả đơn vị trước: `role: [manager,
  tenant_admin, user]` (chỉ các vai trò đọc được bảng, bảng của cột quan hệ và mọi bảng con). Giao diện chạy bằng vai
  trò đầu tiên mà token có, nên người duyệt và quản trị đơn vị đọc, sửa mọi dòng của đơn vị; cán bộ chạy bằng `user`,
  Hasura chỉ trả dòng mình tạo. Trước đó danh mục đọc bằng `user` cho mọi người, nên người duyệt chỉ thấy, sửa phiếu
  mình lập. Biểu mẫu thêm giữ như cũ: chạy bằng `user` khi `user` ghi được.
- **`write` của trường** (`write: [manager]`) hẹp lại vai trò được đặt giá trị trường khi thêm và sửa, `tenant_admin`
  luôn được. Dùng cho trạng thái duyệt: không có nó, cán bộ sửa phiếu của mình thành "Đã duyệt". Bộ sinh bỏ cột khỏi
  `columns` của quyền thêm và sửa của vai trò ngoài danh sách, biểu mẫu thêm bỏ trường, biểu mẫu sửa ghi `roles` của
  trường ([ADR 0030](0030-form-component.md)). Dòng cán bộ thêm lấy `default` của CSDL, nên trường bắt buộc phải có
  `default`; trường `code` không hạn chế được. Bỏ trống là mọi vai trò ghi được thực thể, như trước. Đổi `write` không
  có SQL. Bộ kiểm độc lập đòi cột không có trong quyền thêm, sửa của vai trò ngoài danh sách.
- **Biểu tượng của gói** không trùng gói khác: `make model-gen` so với `icon` của các `apps/*/app.yaml` khác, báo các
  biểu tượng còn trống; `make app-install` so với `platform.apps` của bản cài (`scripts/app-deploy.py`). Danh mục biểu
  tượng có thêm tám nghĩa ([ADR 0077](0077-public-welcome-page.md)), vì tám gói trong `apps/` đã dùng hết tám nghĩa cũ.
- `apps/equipment-register` lên mô hình 5: trạng thái phiếu báo hỏng chỉ lãnh đạo đặt. `docs/examples/meeting-rooms`
  dùng `write: [manager]` cho trạng thái lượt đặt và biểu tượng lịch.
