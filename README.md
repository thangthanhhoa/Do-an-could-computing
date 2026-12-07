# Hệ thống Quản lý Danh mục Đầu tư Liên hợp Fed+ trên S&P 500 (Microsoft Azure)

Đồ án môn **Điện toán đám mây (IS402)** — **Đề tài 17**: Hệ thống quản lý danh mục đầu tư chứng khoán S&P 500 bảo vệ quyền riêng tư bằng thuật toán **Federated Reinforcement Learning (Fed+)**, triển khai kiến trúc đa dịch vụ trên **Microsoft Azure** (IaaS – PaaS – FaaS – SaaS).

## Kiến trúc hệ thống & Dịch vụ Cloud

- **IaaS (`Azure VM` – Ubuntu 24.04 LTS):** Vận hành cụm microservice container hóa bằng Docker & Docker Compose trên mạng nội bộ `cloud-net`, tích hợp chuyển mạch **Blue/Green Deployment** qua Nginx Gateway (`fedplus-gateway`).
- **PaaS (`Azure Blob Storage` & `Azure Table Storage`):**
  - **Blob Storage:** Lưu trữ phân tầng dữ liệu thị trường và đặc trưng kỹ thuật dưới định dạng CSV và nén cột **Parquet (Snappy)** (`raw-data`, `processed-data`, `results`).
  - **Table Storage:** Lưu nhật ký lịch sử huấn luyện và đối chiếu các phương pháp trong bảng `TrainingLogs`.
- **FaaS (`Azure Functions` – Python V2):** Microservice HTTP Trigger `/api/RiskCheck` đánh giá tự động rủi ro tập trung danh mục (`> 35%`) theo thời gian thực khi Trader tái cân bằng.
- **Backend (`backend/`):** FastAPI + PyTorch (PPO, FedAvg, Fed+) + Google GenAI SDK (`gemini-3.5-flash-lite`), phân quyền 2 vai trò `admin` & `trader`, tích hợp ETL tự động (`scripts/etl.py`) và API đồng bộ tức thời (`POST /api/etl/trigger`).
- **Frontend (`frontend/`):** React (Vite) + Tailwind CSS v4 + Recharts (AdminDashboard, TraderDashboard, AdvisorChatBot).

## Hướng dẫn triển khai nhanh bằng Docker Compose

1. Tạo tệp cấu hình môi trường `backend/.env` từ `backend/.env.example` và điền các khóa dịch vụ:
```env
AUTH_SECRET=your_secret_key
AZURE_STORAGE_CONNECTION_STRING=your_azure_storage_connection_string
AZURE_RISKCHECK_URL=https://function-ggfhe6cxgwduccdw.eastasia-01.azurewebsites.net/api/RiskCheck
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

2. Khởi chạy cụm container Blue/Green và Nginx Gateway:
```bash
docker compose up -d --build
```

3. Chuyển đổi phiên bản không gián đoạn (Blue <-> Green):
```bash
./switch_slot.sh green
```
