# Hệ thống Quản lý Danh mục Đầu tư Liên hợp (Federated RL - Fed+)

Đồ án môn **Điện toán đám mây (Cloud Computing)** — Bài tập 17: Quản lý danh mục đầu tư S&P 500 bảo vệ quyền riêng tư bằng thuật toán **Federated Reinforcement Learning (Fed+)**, tích hợp Dashboard quản trị, đa Trader tách biệt dữ liệu và Trợ lý AI tư vấn **Gemini**.

## Kiến trúc hệ thống
- **Backend (`backend/`):** FastAPI + Google GenAI SDK (`gemini-3.5-flash-lite`), xác thực 2 quyền (`admin` & `trader`), hỗ trợ thêm/sửa/xóa Trader Nodes, đặt lệnh Mua/Bán và tự động tái cân bằng theo Fed+.
- **Frontend (`frontend/`):** React (Vite) + Tailwind CSS v4 + Recharts + Nginx reverse proxy.
- **Containerization:** Đóng gói hoàn chỉnh bằng `Dockerfile` và `docker-compose.yml` trên mạng cầu nối nội bộ `fedplus-net`.

## Chạy nhanh bằng Docker Compose

1. Tạo file `backend/.env` từ `backend/.env.example` và điền `GEMINI_API_KEY` của bạn:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
2. Khởi chạy toàn bộ cụm container:
   ```bash
   docker compose up --build -d
   ```
3. Truy cập ứng dụng tại: **http://localhost:5173** (API Swagger tại **http://localhost:8000/docs**).

## Tài khoản Demo
- **Admin (Central Server):** `admin` / `admin123`
- **Trader 1 (Tech):** `trader` / `123456`
- **Trader 2 (Finance):** `trader2` / `123456`
- **Trader 3 (Energy & Health):** `trader3` / `123456`
