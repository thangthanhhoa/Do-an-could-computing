import io
import os
import json
import uuid
from datetime import datetime, timezone
import pandas as pd
from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from azure.data.tables import TableServiceClient
from azure.core.exceptions import ResourceExistsError

# Tự động nạp file backend/.env dù chạy script từ bất kỳ thư mục nào
ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(ENV_PATH)

AZURE_CONN_STR = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "")

class AzureCloudStorage:
    def __init__(self, conn_str: str = AZURE_CONN_STR):
        self.conn_str = conn_str
        self.enabled = bool(conn_str and "AccountName=" in conn_str)
        if self.enabled:
            try:
                self.blob_service = BlobServiceClient.from_connection_string(conn_str)
                self.table_service = TableServiceClient.from_connection_string(conn_str)
                for name in ("raw-data", "processed-data", "models", "results"):
                    try:
                        self.blob_service.create_container(name)
                    except ResourceExistsError:
                        pass
                self.table_service.create_table_if_not_exists("TrainingLogs")
            except Exception as exc:
                print(f"[cloud] không kết nối được Azure Storage: {exc}")
                self.enabled = False

    # 1. Lưu DataFrame dưới dạng CSV hoặc Parquet nén Snappy lên Blob Storage
    def upload_dataframe(self, df: pd.DataFrame, container: str, blob_name: str, fmt: str = "parquet") -> dict:
        buf = io.BytesIO()
        if fmt == "parquet":
            df.to_parquet(buf, engine="pyarrow", compression="snappy", index=True)
        else:
            df.to_csv(buf, index=True)
        data_bytes = buf.getvalue()
        size_kb = round(len(data_bytes) / 1024, 2)

        if self.enabled:
            blob_client = self.blob_service.get_blob_client(container=container, blob=blob_name)
            blob_client.upload_blob(data_bytes, overwrite=True)

        return {"blob": f"{container}/{blob_name}", "format": fmt, "size_kb": size_kb}

    # 2. Đọc DataFrame từ Blob Storage
    def download_dataframe(self, container: str, blob_name: str, fmt: str = "parquet") -> pd.DataFrame:
        if not self.enabled:
            raise RuntimeError("Azure Storage chưa được cấu hình.")
        blob_client = self.blob_service.get_blob_client(container=container, blob=blob_name)
        data_bytes = blob_client.download_blob().readall()
        buf = io.BytesIO(data_bytes)
        if fmt == "parquet":
            return pd.read_parquet(buf, engine="pyarrow")
        return pd.read_csv(buf, index_col=0, parse_dates=True)

    # 3. Upload file bất kỳ (ví dụ model .pt) lên Blob Storage
    def upload_file(self, local_path: str, container: str, blob_name: str):
        if self.enabled and os.path.exists(local_path):
            blob_client = self.blob_service.get_blob_client(container=container, blob=blob_name)
            with open(local_path, "rb") as f:
                blob_client.upload_blob(f, overwrite=True)

    # 4. Ghi log huấn luyện vào Azure Table Storage (NoSQL Database)
    def log_training_run(self, method: str, mu: float, rounds: int, annual_return: float, sharpe: float, max_dd: float):
        if not self.enabled:
            return
        table_client = self.table_service.get_table_client("TrainingLogs")
        entity = {
            "PartitionKey": method,
            "RowKey": f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
            "Mu": float(mu),
            "Rounds": int(rounds),
            "AnnualReturn": float(annual_return),
            "SharpeRatio": float(sharpe),
            "MaxDrawdown": float(max_dd),
            "LoggedAt": datetime.now(timezone.utc).isoformat()
        }
        table_client.upsert_entity(entity)

    # 5. Lấy lịch sử huấn luyện từ Azure Table Storage
    def get_training_logs(self, limit: int = 20) -> list:
        if not self.enabled:
            return []
        table_client = self.table_service.get_table_client("TrainingLogs")
        entities = list(table_client.list_entities())
        entities.sort(key=lambda x: x["RowKey"], reverse=True)
        return [dict(e) for e in entities[:limit]]