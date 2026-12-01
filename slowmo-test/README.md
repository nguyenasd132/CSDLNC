# TechToYou — Báo cáo & Bộ Kiểm thử Tự động (Slow-Mo QA Suite)

Thư mục này chứa toàn bộ mã nguồn kiểm thử tự động Playwright ở chế độ quay chậm (`headless: false`, `slowMo: 800`, độ phân giải `1280x720`), benchmark hiệu năng thực tế (không bật `slowMo`), ảnh chụp minh chứng DB/Terminal, biểu đồ hiệu năng và trang trình chiếu kết quả HTML.

## Cách xem báo cáo & video

1. **Mở trực tiếp trên máy:**
   - Mở tệp `slowmo-test/index.html` bằng trình duyệt (Chrome / Safari / Edge) hoặc phục vụ qua HTTP:
     ```bash
     python3 -m http.server 8090 --directory slowmo-test
     # Truy cập: http://localhost:8090/index.html
     ```
2. **Xem trên GitHub / GitHub Pages:**
   - Toàn bộ đường dẫn trong `slowmo-test/index.html` sử dụng đường dẫn tương đối (`./videos/...`, `./screenshots/...`), tương thích khi triển khai tĩnh trên nhánh `feat`.

## Cấu trúc thư mục

```text
slowmo-test/
├── index.html                      # Trang trình chiếu báo cáo kiểm thử & video (4 mục)
├── README.md                       # Hướng dẫn mở xem & cấu trúc thư mục
├── videos/                         # 5 video quay Slow-Mo 1280x720 (.webm, < 25MB/file)
│   ├── 01-he-thong-phan-tan.webm
│   ├── 02-du-lieu-phi-cau-truc.webm
│   ├── 03-quan-ly-du-lieu-hop-nhat.webm
│   ├── 04-chuc-nang-web-va-tach-giao-dien.webm
│   └── 05-phan-quyen-3-vai-tro.webm
├── screenshots/                    # Ảnh minh chứng Terminal/DB/UI & biểu đồ SVG
└── scripts/                        # Script Playwright Slow-Mo, benchmark & dữ liệu JSON
    ├── package.json
    ├── helpers.js
    ├── run-slowmo-suite.js
    ├── benchmark.py
    ├── build-report.py
    ├── test-results.json
    ├── demo-stats.json
    └── benchmark-results.json
```

## Chạy lại kiểm thử & benchmark (tùy chọn)

Đảm bảo cụm Docker (`docker compose up -d`) đang chạy (`Storefront` ở `:8080`, `Admin ERP` ở `:8081`), sau đó:

```bash
cd slowmo-test/scripts
npm install
npx playwright install chromium

# Chạy toàn bộ 5 kịch bản Slow-Mo & quay video (workers: 1)
node run-slowmo-suite.js

# Chạy benchmark hiệu năng thực tế (không bật slowMo) & xuất biểu đồ
python3 benchmark.py

# Cập nhật lại trang báo cáo HTML từ số liệu mới
python3 build-report.py
```
