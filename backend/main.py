import base64
import hashlib
import hmac
import json
import os
import time
import threading
from typing import Dict, List, Literal, Optional

from cloud_storage import AzureCloudStorage
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from apscheduler.schedulers.background import BackgroundScheduler

load_dotenv()

app = FastAPI(
    title="Fed+ Portfolio RL API & Gemini Advisor",
    version="2.1.0",
)

cloud_store = AzureCloudStorage()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

AUTH_SECRET = os.getenv("AUTH_SECRET", "fedplus-cloud-rl-secret-key-2026")
BASE_DIR = os.path.dirname(__file__)
DATA_CSV_PATH = os.path.join(BASE_DIR, "data", "sp500_prices.csv")
RESULTS_FILE = os.path.join(BASE_DIR, "results", "training_results.json")
MODELS_DIR = os.path.join(BASE_DIR, "models")

# Demo accounts with 2 roles: admin & trader
USERS = {
    "admin": {
        "password": "admin123",
        "role": "admin",
        "display_name": "Quản trị viên (Central Server)",
        "node_id": None,
    },
    "trader": {
        "password": "123456",
        "role": "trader",
        "display_name": "Trader 1 (Client Node 1)",
        "node_id": "trader-node-1",
    },
    "trader2": {
        "password": "123456",
        "role": "trader",
        "display_name": "Trader 2 (Client Node 2)",
        "node_id": "trader-node-2",
    },
    "trader3": {
        "password": "123456",
        "role": "trader",
        "display_name": "Trader 3 (Client Node 3)",
        "node_id": "trader-node-3",
    },
}


def _make_clean_initial_state() -> dict:
    """Zero-mock clean state ready to receive real S&P 500 data from team members."""
    zero_metric = {"annual_return": 0.0, "sharpe_ratio": 0.0, "max_drawdown": 0.0}
    return {
        "has_real_data": False,
        "dataset_info": None,
        "algorithm": "Fed+",
        "current_round": 0,
        "total_rounds": 0,
        "mu_regularization": 0.05,
        "train_period": None,
        "test_period": None,
        "trained_at": None,
        "metrics": {
            "fed_plus": dict(zero_metric),
            "centralized": dict(zero_metric),
            "fed_avg": dict(zero_metric),
            "local_only": dict(zero_metric),
            "sp500_bh": dict(zero_metric),
        },
        "allocation": {},
        "stock_prices": {},
        "portfolios": {
            "trader-node-1": {"cash": 10000.0, "holdings": {}, "trades": []},
            "trader-node-2": {"cash": 10000.0, "holdings": {}, "trades": []},
            "trader-node-3": {"cash": 10000.0, "holdings": {}, "trades": []},
        },
        "nodes": [
            {
                "id": "trader-node-1",
                "owner": "trader",
                "sector": "Client Partition 1 (Chờ nạp dữ liệu)",
                "balance": 10000.0,
                "status": "Online",
                "round": "0/0",
                "loss": 0.0,
            },
            {
                "id": "trader-node-2",
                "owner": "trader2",
                "sector": "Client Partition 2 (Chờ nạp dữ liệu)",
                "balance": 10000.0,
                "status": "Online",
                "round": "0/0",
                "loss": 0.0,
            },
            {
                "id": "trader-node-3",
                "owner": "trader3",
                "sector": "Client Partition 3 (Chờ nạp dữ liệu)",
                "balance": 10000.0,
                "status": "Online",
                "round": "0/0",
                "loss": 0.0,
            },
        ],
        "equity_curve": [],
    }


STATE = _make_clean_initial_state()


def _refresh_dataset_info():
    if os.path.exists(DATA_CSV_PATH):
        try:
            from rl.data_loader import load_real_dataset

            df, tickers, bench = load_real_dataset(DATA_CSV_PATH)
            STATE["dataset_info"] = {
                "rows": len(df),
                "tickers": tickers,
                "benchmark": bench,
                "start_date": df.index[0].strftime("%Y-%m-%d"),
                "end_date": df.index[-1].strftime("%Y-%m-%d"),
            }
            STATE["stock_prices"] = {sym: round(float(df[sym].iloc[-1]), 2) for sym in tickers}
            for pf in STATE["portfolios"].values():
                for sym in tickers:
                    pf["holdings"].setdefault(sym, 0)
            return
        except Exception:
            pass
    STATE["dataset_info"] = None


def _apply_results_dict(res: dict):
    STATE["has_real_data"] = True
    STATE["current_round"] = res.get("federated_rounds", 0)
    STATE["total_rounds"] = STATE["current_round"]
    STATE["mu_regularization"] = res.get("mu_regularization", STATE["mu_regularization"])
    STATE["metrics"] = res.get("metrics", STATE["metrics"])
    STATE["allocation"] = res.get("allocation", {})
    STATE["stock_prices"] = res.get("stock_prices", STATE["stock_prices"])
    STATE["equity_curve"] = res.get("equity_curve", [])
    STATE["train_period"] = res.get("train_period")
    STATE["test_period"] = res.get("test_period")
    STATE["trained_at"] = res.get("trained_at")

    losses = res.get("node_losses", {})
    for node in STATE["nodes"]:
        nid = node["id"]
        node["round"] = f"{STATE['current_round']}/{STATE['total_rounds']}"
        if nid in losses:
            node["loss"] = losses[nid]

    for pf in STATE["portfolios"].values():
        for sym in STATE["stock_prices"]:
            pf["holdings"].setdefault(sym, 0)


ETL_STATUS = {"last_run": None, "status": "idle", "benchmark": None}

RUNTIME_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "runtime_state.json")
_LAST_SYNC_MTIME = 0.0

def save_runtime_state():
    """Lưu đồng thời STATE và ETL_STATUS ra volume dùng chung giữa Blue và Green."""
    global _LAST_SYNC_MTIME
    os.makedirs(os.path.dirname(RUNTIME_STATE_FILE), exist_ok=True)
    tmp_path = f"{RUNTIME_STATE_FILE}.{os.getpid()}.tmp"
    payload = {
        "STATE": STATE,
        "ETL_STATUS": ETL_STATUS,
        "saved_at": time.time(),
    }
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, default=str)
    os.replace(tmp_path, RUNTIME_STATE_FILE)
    _LAST_SYNC_MTIME = os.path.getmtime(RUNTIME_STATE_FILE)

def load_runtime_state():
    """Nạp trạng thái mới nhất từ file dùng chung nếu container kia vừa cập nhật."""
    global _LAST_SYNC_MTIME
    if not os.path.exists(RUNTIME_STATE_FILE):
        return
    mtime = os.path.getmtime(RUNTIME_STATE_FILE)
    if mtime > _LAST_SYNC_MTIME:
        try:
            with open(RUNTIME_STATE_FILE, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if "STATE" in payload and isinstance(payload["STATE"], dict):
                STATE.update(payload["STATE"])
            if "ETL_STATUS" in payload and isinstance(payload["ETL_STATUS"], dict):
                ETL_STATUS.update(payload["ETL_STATUS"])
                # Tự mở khóa nếu trạng thái running bị treo quá 3 phút
                if ETL_STATUS.get("status") == "running" and (time.time() - payload.get("saved_at", mtime) > 180):
                    ETL_STATUS["status"] = "success"
            _LAST_SYNC_MTIME = mtime
        except Exception:
            pass

def automated_etl_and_train(rounds: int = 10):
    """Tự động chạy scripts/etl.py (yfinance -> Azure Blob CSV/Parquet) -> Huấn luyện Fed+ -> Ghi log Azure Table."""
    load_runtime_state()
    ETL_STATUS["status"] = "running"
    save_runtime_state()
    try:
        from scripts.etl import run_etl
        from rl.federated import run_full_benchmark_training

        bench_res = run_etl()
        _refresh_dataset_info()

        online_ids = [n["id"] for n in STATE["nodes"] if n["status"] == "Online"] or [STATE["nodes"][0]["id"]]
        mu_val = STATE["mu_regularization"]
        summary = run_full_benchmark_training(
            federated_rounds=rounds,
            local_epochs=4,
            mu_proximal=mu_val,
            trader_ids=online_ids,
            csv_path=DATA_CSV_PATH,
        )
        _apply_results_dict(summary)
        _sync_cloud(summary, rounds, mu_val)

        ETL_STATUS["last_run"] = time.strftime("%Y-%m-%d %H:%M:%S")
        ETL_STATUS["status"] = "success"
        ETL_STATUS["benchmark"] = bench_res
        save_runtime_state()
        return {"etl": bench_res, "summary": summary}
    except Exception as exc:
        ETL_STATUS["status"] = f"error: {exc}"
        save_runtime_state()
        raise


scheduler = BackgroundScheduler(timezone="Asia/Ho_Chi_Minh")
scheduler.add_job(automated_etl_and_train, "cron", hour=0, minute=5, id="daily_sp500_etl", replace_existing=True)

def _run_startup_etl_safe():
    try:
        automated_etl_and_train(rounds=10)
    except Exception as exc:
        print(f"[startup] Auto-ETL skipped: {exc}")


def _load_startup_data():
    _refresh_dataset_info()
    if os.path.exists(RESULTS_FILE):
        try:
            with open(RESULTS_FILE, "r", encoding="utf-8") as f:
                _apply_results_dict(json.load(f))
        except Exception as exc:
            print(f"[startup] Warning loading {RESULTS_FILE}: {exc}")
    load_runtime_state()

    # Chỉ slot BLUE chạy Auto-ETL ở luồng nền (không chặn cổng Uvicorn và không đụng SQLite với GREEN)
    is_blue = "BLUE" in os.getenv("APP_VERSION", "v1.0-BLUE").upper()
    if is_blue and (not os.path.exists(DATA_CSV_PATH) or not os.path.exists(RESULTS_FILE)):
        threading.Thread(target=_run_startup_etl_safe, daemon=True).start()

    # Chỉ bật lịch chạy tự động hằng ngày trên slot BLUE để tránh 2 container Blue/Green chạy trùng giờ
    if is_blue and not scheduler.running:
        scheduler.start()


_load_startup_data()
# --- Simple HMAC Signed Token Helpers ---
def create_token(username: str, role: str) -> str:
    payload = json.dumps({"sub": username, "role": role, "exp": int(time.time()) + 86400}).encode()
    b64 = base64.urlsafe_b64encode(payload).decode()
    sig = hmac.new(AUTH_SECRET.encode(), b64.encode(), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_token(token: str) -> dict:
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(AUTH_SECRET.encode(), b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Invalid signature")
        data = json.loads(base64.urlsafe_b64decode(b64.encode()).decode())
        if data.get("exp", 0) < int(time.time()):
            raise ValueError("Token expired")
        return data
    except Exception:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn")


def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập trước")
    token = authorization.split(" ", 1)[1].strip()
    payload = verify_token(token)
    username = payload.get("sub")
    user_info = USERS.get(username)
    if not user_info:
        raise HTTPException(status_code=401, detail="Tài khoản không tồn tại")
    return {
        "username": username,
        "role": user_info["role"],
        "display_name": user_info["display_name"],
        "node_id": user_info["node_id"],
    }


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Chỉ tài khoản Admin mới có quyền thực hiện thao tác này")
    return user


# --- Request Schemas ---
class LoginRequest(BaseModel):
    username: str
    password: str


class ConfigUpdateRequest(BaseModel):
    algorithm: Literal["Fed+", "FedAvg"]
    mu_regularization: float


class NodeCreateRequest(BaseModel):
    id: Optional[str] = None
    username: Optional[str] = None
    password: str = "123456"
    sector: str
    balance: float = 10000.0
    status: Literal["Online", "Offline"] = "Online"
    loss: float = 0.0


class NodeUpdateRequest(BaseModel):
    sector: Optional[str] = None
    balance: Optional[float] = None
    status: Optional[Literal["Online", "Offline"]] = None
    loss: Optional[float] = None


class AllocationUpdateRequest(BaseModel):
    allocation: Dict[str, float]


class CsvUploadRequest(BaseModel):
    filename: str = "sp500_prices.csv"
    content: str


class ResultsUploadRequest(BaseModel):
    results: dict


class TrainTriggerRequest(BaseModel):
    federated_rounds: int = 10
    local_epochs: int = 4


class TradeRequest(BaseModel):
    ticker: str
    side: Literal["BUY", "SELL"]
    quantity: float


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str
    history: List[ChatMessage] = []


def build_portfolio_context() -> str:
    if not STATE["has_real_data"]:
        ds_msg = (
            f"Đã nạp CSV ({STATE['dataset_info']['rows']} phiên, mã: {', '.join(STATE['dataset_info']['tickers'])}), đang chờ bấm Huấn luyện."
            if STATE["dataset_info"]
            else "Hệ thống hiện đang ở trạng thái sạch (chưa nạp dữ liệu CSV / chưa chạy huấn luyện)."
        )
        return f"Trạng thái hệ thống Fed+ S&P 500: {ds_msg}"

    alloc_str = ", ".join(f"{k}: {v}%" for k, v in STATE["allocation"].items()) or "Chưa có"
    m = STATE["metrics"]
    nodes_str = "\n".join(
        f"- {n['id']} ({n['sector']}): Trạng thái={n['status']}, Số dư=${n['balance']:,.0f}, Loss={n['loss']}"
        for n in STATE["nodes"]
    )
    return f"""
Dữ liệu thực tế đã huấn luyện của hệ thống Quản lý Danh mục Đầu tư Liên hợp ({STATE['algorithm']} trên S&P 500):
- Giai đoạn Train: {STATE['train_period']} | Giai đoạn Backtest Out-of-Sample: {STATE['test_period']}
- Thuật toán: {STATE['algorithm']} | Vòng huấn luyện: Round {STATE['current_round']}/{STATE['total_rounds']} | Hệ số Regularization mu = {STATE['mu_regularization']}
- Tỷ trọng phân bổ tài sản: {alloc_str}
- Chỉ số hiệu suất Out-of-Sample:
  + Centralized: Annual Return = {m.get('centralized', {}).get('annual_return', 0)}%, Sharpe = {m.get('centralized', {}).get('sharpe_ratio', 0)}, Max Drawdown = {m.get('centralized', {}).get('max_drawdown', 0)}%
  + Fed+: Annual Return = {m['fed_plus']['annual_return']}%, Sharpe = {m['fed_plus']['sharpe_ratio']}, Max Drawdown = {m['fed_plus']['max_drawdown']}%
  + FedAvg: Annual Return = {m['fed_avg']['annual_return']}%, Sharpe = {m['fed_avg']['sharpe_ratio']}, Max Drawdown = {m['fed_avg']['max_drawdown']}%
  + Local Only: Annual Return = {m['local_only']['annual_return']}%, Sharpe = {m['local_only']['sharpe_ratio']}, Max Drawdown = {m['local_only']['max_drawdown']}%
  + S&P 500 Buy & Hold: Annual Return = {m['sp500_bh']['annual_return']}%, Sharpe = {m['sp500_bh']['sharpe_ratio']}, Max Drawdown = {m['sp500_bh']['max_drawdown']}%
- Các Trader Nodes:
{nodes_str}
""".strip()


def fallback_advisor(user_message: str) -> str:
    if not STATE["has_real_data"]:
        return (
            "Hệ thống hiện đã được làm sạch toàn bộ dữ liệu giả định. "
            "Hãy đăng nhập quyền Admin để tải lên file CSV dữ liệu S&P 500 thật của nhóm (hoặc file JSON kết quả huấn luyện) nhé!"
        )
    alloc_str = ", ".join(f"{k}: {v}%" for k, v in STATE["allocation"].items())
    return f"Tỷ trọng tối ưu hiện tại từ dữ liệu thật ({STATE['algorithm']}): {alloc_str}."


# --- Auth Endpoints ---
@app.post("/api/auth/login")
def login(req: LoginRequest):
    user_info = USERS.get(req.username.strip())
    if not user_info or user_info["password"] != req.password:
        raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu")
    token = create_token(req.username.strip(), user_info["role"])
    return {
        "token": token,
        "user": {
            "username": req.username.strip(),
            "role": user_info["role"],
            "display_name": user_info["display_name"],
            "node_id": user_info["node_id"],
        },
    }

@app.get("/api/health")
def health_check():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_ready = bool(api_key and api_key != "your_gemini_api_key_here")
    return {
        "status": "healthy",
        "deployment_slot": os.getenv("APP_VERSION", "v1.0-BLUE"),
        "cloud_storage_connected": cloud_store.enabled,
        "gemini_configured": gemini_ready,
        "has_real_data": STATE["has_real_data"],
        "has_csv": STATE["dataset_info"] is not None,
    }


@app.get("/api/auth/me")
def auth_me(user: dict = Depends(get_current_user)):
    return {"user": user}


@app.get("/api/history")
def get_cloud_history(_admin: dict = Depends(require_admin)):
    try:
        return {"logs": cloud_store.get_training_logs(limit=20)}
    except Exception as exc:
        return {"logs": [], "error": str(exc)}


@app.get("/api/etl/status")
def get_etl_status():
    load_runtime_state()
    return {
        "etl": ETL_STATUS,
        "dataset_info": STATE["dataset_info"],
        "trained_at": STATE["trained_at"],
    }


@app.post("/api/etl/trigger")
def trigger_etl_now(rounds: int = 10):
    """Kích hoạt ngay quy trình tự động kéo yfinance -> Azure Blob (CSV/Parquet) -> Huấn luyện Fed+."""
    res = automated_etl_and_train(rounds=max(1, min(30, rounds)))
    return {
        "message": "Đã tự động chạy ETL (yfinance -> Azure Blob) và phân tích Fed+!",
        **res,
    }

def _get_or_init_portfolio(node_id: str, initial_cash: float = 10000.0) -> dict:
    if node_id not in STATE["portfolios"]:
        STATE["portfolios"][node_id] = {
            "cash": round(max(0.0, initial_cash), 2),
            "holdings": {t: 0 for t in STATE["stock_prices"]},
            "trades": [],
        }
    return STATE["portfolios"][node_id]


@app.get("/api/dashboard")
def get_dashboard(user: dict = Depends(get_current_user)):
    load_runtime_state()
    node_id = user.get("node_id") or "trader-node-1"
    node_obj = next((n for n in STATE["nodes"] if n["id"] == node_id), STATE["nodes"][0])
    pf = _get_or_init_portfolio(node_obj["id"], node_obj["balance"])
    return {
        "has_real_data": STATE["has_real_data"],
        "dataset_info": STATE["dataset_info"],
        "algorithm": STATE["algorithm"],
        "current_round": STATE["current_round"],
        "total_rounds": STATE["total_rounds"],
        "mu_regularization": STATE["mu_regularization"],
        "train_period": STATE["train_period"],
        "test_period": STATE["test_period"],
        "trained_at": STATE["trained_at"],
        "metrics": STATE["metrics"],
        "allocation": STATE["allocation"],
        "stock_prices": STATE["stock_prices"],
        "trader_portfolio": pf,
        "equity_curve": STATE["equity_curve"],
        "nodes": STATE["nodes"],
    }


# --- Real Data Ingestion & Training Endpoints (Admin) ---
@app.post("/api/admin/upload-csv")
def upload_real_csv(req: CsvUploadRequest, _admin: dict = Depends(require_admin)):
    os.makedirs(os.path.dirname(DATA_CSV_PATH), exist_ok=True)
    with open(DATA_CSV_PATH, "w", encoding="utf-8") as f:
        f.write(req.content.strip() + "\n")
    try:
        from rl.data_loader import load_real_dataset

        df, tickers, bench = load_real_dataset(DATA_CSV_PATH)
    except Exception as exc:
        if os.path.exists(DATA_CSV_PATH):
            os.remove(DATA_CSV_PATH)
        _refresh_dataset_info()
        raise HTTPException(status_code=400, detail=f"File CSV không hợp lệ: {exc}")

    _refresh_dataset_info()
    save_runtime_state()
    return {
        "message": f"Đã nạp file CSV thật ({len(df)} phiên, các mã: {', '.join(tickers)})! Bấm 'Huấn luyện từ CSV' để chạy thuật toán.",
        "dataset_info": STATE["dataset_info"],
    }


@app.post("/api/admin/upload-results")
def upload_trained_results(req: ResultsUploadRequest, _admin: dict = Depends(require_admin)):
    res = req.results
    if "metrics" not in res or "equity_curve" not in res:
        raise HTTPException(status_code=400, detail="File JSON cần có trường 'metrics' và 'equity_curve'.")
    os.makedirs(os.path.dirname(RESULTS_FILE), exist_ok=True)
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    _apply_results_dict(res)
    save_runtime_state()
    return {"message": "Đã nạp kết quả huấn luyện thật (JSON) vào toàn hệ thống!"}

def _sync_cloud(summary: dict, rounds: int, mu: float):
    if not cloud_store.enabled:
        return
    try:
        labels = {"fed_plus": "Fed+", "fed_avg": "FedAvg", "centralized": "Centralized",
                  "local_only": "Local only", "sp500_bh": "S&P500 B&H"}
        for key, label in labels.items():
            m = summary["metrics"][key]
            cloud_store.log_training_run(label, mu, rounds,
                                         m["annual_return"], m["sharpe_ratio"], m["max_drawdown"])
        cloud_store.upload_file(RESULTS_FILE, "results", "training_results.json")
        models_dir = os.path.join(BASE_DIR, "models")
        if os.path.isdir(models_dir):
            for fname in os.listdir(models_dir):
                if fname.endswith(".pt"):
                    cloud_store.upload_file(os.path.join(models_dir, fname), "models", fname)
    except Exception as exc:
        print(f"[cloud] đồng bộ thất bại: {exc}")

@app.post("/api/admin/train")
def trigger_full_training(req: TrainTriggerRequest, _admin: dict = Depends(require_admin)):
    if not os.path.exists(DATA_CSV_PATH):
        raise HTTPException(
            status_code=400,
            detail="Chưa có dữ liệu thật! Hãy tải lên file CSV giá cổ phiếu S&P 500 (hoặc đặt vào backend/data/sp500_prices.csv) trước.",
        )
    try:
        from rl.federated import run_full_benchmark_training

        online_ids = [n["id"] for n in STATE["nodes"] if n["status"] == "Online"] or [STATE["nodes"][0]["id"]]
        rounds_val = max(1, min(50, req.federated_rounds))
        mu_val = STATE["mu_regularization"]

        summary = run_full_benchmark_training(
            federated_rounds=rounds_val,
            local_epochs=max(1, min(10, req.local_epochs)),
            mu_proximal=mu_val,
            trader_ids=online_ids,
            csv_path=DATA_CSV_PATH,
        )
        _apply_results_dict(summary)

        _sync_cloud(summary, rounds_val, mu_val)
        save_runtime_state()

        return {"message": f"Huấn luyện hoàn tất sau {summary['elapsed_seconds']}s!", "summary": summary}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi huấn luyện dữ liệu thật: {exc}")


@app.post("/api/admin/reset-data")
def reset_all_data(_admin: dict = Depends(require_admin)):
    for p in [DATA_CSV_PATH, RESULTS_FILE, os.path.join(BASE_DIR, "results", "equity_curve.png")]:
        if os.path.exists(p):
            os.remove(p)
    if os.path.exists(MODELS_DIR):
        for fname in os.listdir(MODELS_DIR):
            if fname.endswith(".pt"):
                os.remove(os.path.join(MODELS_DIR, fname))

    fresh = _make_clean_initial_state()
    STATE.clear()
    STATE.update(fresh)
    save_runtime_state()
    return {"message": "Đã làm sạch toàn bộ dữ liệu về trạng thái khởi đầu!"}


@app.post("/api/federated/start-round")
def start_federated_round(_admin: dict = Depends(require_admin)):
    if not os.path.exists(DATA_CSV_PATH):
        raise HTTPException(
            status_code=400,
            detail="Chưa có file dữ liệu S&P 500 thật (CSV). Vui lòng tải file CSV của nhóm lên trước khi chạy Round!",
        )
    from rl.federated import run_incremental_round

    online_ids = [n["id"] for n in STATE["nodes"] if n["status"] == "Online"]
    if not online_ids:
        raise HTTPException(status_code=400, detail="Không có Trader Node nào đang Online")

    inc = run_incremental_round(
        algorithm=STATE["algorithm"],
        mu_proximal=STATE["mu_regularization"],
        trader_ids=online_ids,
    )
    STATE["has_real_data"] = True
    STATE["current_round"] += 1
    STATE["total_rounds"] = max(STATE["total_rounds"], STATE["current_round"])
    STATE["allocation"] = inc["allocation"]
    STATE["metrics"]["fed_plus"] = inc["updated_metric"]

    for node in STATE["nodes"]:
        if node["id"] in inc["node_losses"]:
            node["round"] = f"{STATE['current_round']}/{STATE['total_rounds']}"
            node["loss"] = inc["node_losses"][node["id"]]

    save_runtime_state()
    return {
        "message": f"Hoàn tất {STATE['algorithm']} Round {STATE['current_round']} trên dữ liệu thật",
        "current_round": STATE["current_round"],
        "allocation": STATE["allocation"],
        "nodes": STATE["nodes"],
    }


@app.put("/api/admin/config")
def update_config(req: ConfigUpdateRequest, _admin: dict = Depends(require_admin)):
    if not (0.0 <= req.mu_regularization <= 1.0):
        raise HTTPException(status_code=400, detail="Hệ số mu phải nằm trong khoảng 0.0 đến 1.0")
    STATE["algorithm"] = req.algorithm
    STATE["mu_regularization"] = round(req.mu_regularization, 4)
    save_runtime_state()
    return {
        "message": "Đã cập nhật cấu hình thuật toán",
        "algorithm": STATE["algorithm"],
        "mu_regularization": STATE["mu_regularization"],
    }


@app.post("/api/admin/nodes")
def create_node(req: NodeCreateRequest, _admin: dict = Depends(require_admin)):
    sector = req.sector.strip()
    if not sector:
        raise HTTPException(status_code=400, detail="Vui lòng nhập phân vùng dữ liệu (Sector)")

    node_id = (req.id or "").strip()
    if not node_id:
        existing_ids = {n["id"] for n in STATE["nodes"]}
        idx = len(STATE["nodes"]) + 1
        while f"trader-node-{idx}" in existing_ids:
            idx += 1
        node_id = f"trader-node-{idx}"
    elif any(n["id"] == node_id for n in STATE["nodes"]):
        raise HTTPException(status_code=400, detail=f"Node ID '{node_id}' đã tồn tại")

    raw_user = (req.username or "").strip().lower()
    if not raw_user:
        suffix = node_id.replace("trader-node-", "")
        raw_user = f"trader{suffix}"
    if raw_user in USERS:
        raise HTTPException(status_code=400, detail=f"Tài khoản '{raw_user}' đã tồn tại")

    password = (req.password or "123456").strip() or "123456"
    init_balance = round(max(0.0, req.balance), 2)

    USERS[raw_user] = {
        "password": password,
        "role": "trader",
        "display_name": f"{raw_user} ({node_id})",
        "node_id": node_id,
    }
    STATE["portfolios"][node_id] = {
        "cash": init_balance,
        "holdings": {t: 0 for t in STATE["stock_prices"]},
        "trades": [],
    }

    new_node = {
        "id": node_id,
        "owner": raw_user,
        "sector": sector,
        "balance": init_balance,
        "status": req.status,
        "round": f"{STATE['current_round']}/{STATE['total_rounds']}",
        "loss": round(max(0.0, req.loss), 4),
    }
    STATE["nodes"].append(new_node)
    save_runtime_state()
    return {
        "message": f"Đã tạo {node_id} kèm tài khoản đăng nhập riêng: {raw_user} / {password}",
        "node": new_node,
        "nodes": STATE["nodes"],
    }


@app.delete("/api/admin/nodes/{node_id}")
def delete_node(node_id: str, _admin: dict = Depends(require_admin)):
    if len(STATE["nodes"]) <= 1:
        raise HTTPException(status_code=400, detail="Hệ thống cần giữ lại ít nhất 1 Trader Node")
    for idx, node in enumerate(STATE["nodes"]):
        if node["id"] == node_id:
            removed = STATE["nodes"].pop(idx)
            owner = removed.get("owner")
            if owner and owner != "admin" and owner in USERS:
                del USERS[owner]
            STATE["portfolios"].pop(node_id, None)
            save_runtime_state()
            return {"message": f"Đã xóa {node_id} và dữ liệu cục bộ của tài khoản {owner}", "nodes": STATE["nodes"]}
    raise HTTPException(status_code=404, detail=f"Không tìm thấy node {node_id}")


@app.put("/api/admin/nodes/{node_id}")
def update_node_data(node_id: str, req: NodeUpdateRequest, _admin: dict = Depends(require_admin)):
    for node in STATE["nodes"]:
        if node["id"] == node_id:
            if req.sector is not None:
                node["sector"] = req.sector.strip()
            if req.balance is not None:
                node["balance"] = round(max(0.0, req.balance), 2)
                if node_id in STATE["portfolios"] and not STATE["portfolios"][node_id]["trades"]:
                    STATE["portfolios"][node_id]["cash"] = node["balance"]
            if req.status is not None:
                node["status"] = req.status
            if req.loss is not None:
                node["loss"] = round(max(0.0, req.loss), 4)
            save_runtime_state()
            return {"message": f"Đã cập nhật dữ liệu cho {node_id}", "node": node, "nodes": STATE["nodes"]}
    raise HTTPException(status_code=404, detail=f"Không tìm thấy node {node_id}")


@app.put("/api/admin/allocation")
def update_allocation(req: AllocationUpdateRequest, _admin: dict = Depends(require_admin)):
    total = sum(req.allocation.values())
    if abs(total - 100) > 0.5:
        raise HTTPException(status_code=400, detail=f"Tổng tỷ trọng cổ phiếu phải bằng 100% (hiện tại: {total:.1f}%)")
    STATE["allocation"] = {k.upper(): round(v, 1) for k, v in req.allocation.items()}
    save_runtime_state()
    return {"message": "Đã cập nhật tỷ trọng danh mục", "allocation": STATE["allocation"]}


def _sync_trader_balance(node_id: str):
    pf = _get_or_init_portfolio(node_id)
    prices = STATE["stock_prices"]
    equity = pf["cash"] + sum(pf["holdings"].get(t, 0) * p for t, p in prices.items())
    for node in STATE["nodes"]:
        if node["id"] == node_id:
            node["balance"] = round(equity, 2)
            break


@app.post("/api/trader/trade")
def place_trade(req: TradeRequest, user: dict = Depends(get_current_user)):
    if not STATE["stock_prices"]:
        raise HTTPException(status_code=400, detail="Chưa nạp bảng giá cổ phiếu thật từ file CSV.")
    node_id = user.get("node_id") or "trader-node-1"
    ticker = req.ticker.upper().strip()
    prices = STATE["stock_prices"]
    if ticker not in prices:
        raise HTTPException(status_code=400, detail=f"Mã cổ phiếu '{ticker}' không nằm trong dữ liệu đã nạp")
    if req.quantity <= 0:
        raise HTTPException(status_code=400, detail="Số lượng giao dịch phải lớn hơn 0")

    price = prices[ticker]
    subtotal = round(req.quantity * price, 2)
    fee = round(subtotal * 0.001, 2)
    pf = _get_or_init_portfolio(node_id)

    if req.side == "BUY":
        total_cost = round(subtotal + fee, 2)
        if pf["cash"] < total_cost:
            raise HTTPException(status_code=400, detail=f"Không đủ tiền mặt! Cần ${total_cost:,.2f}, hiện có ${pf['cash']:,.2f}")
        pf["cash"] = round(pf["cash"] - total_cost, 2)
        pf["holdings"][ticker] = round(pf["holdings"].get(ticker, 0) + req.quantity, 4)
        total_record = total_cost
    else:
        current_qty = pf["holdings"].get(ticker, 0)
        if current_qty < req.quantity:
            raise HTTPException(status_code=400, detail=f"Không đủ cổ phiếu {ticker} để bán! Hiện đang giữ {current_qty} cp")
        net_proceeds = round(subtotal - fee, 2)
        pf["holdings"][ticker] = round(current_qty - req.quantity, 4)
        pf["cash"] = round(pf["cash"] + net_proceeds, 2)
        total_record = net_proceeds

    trade_record = {
        "id": f"TRD-{len(pf['trades']) + 1001}",
        "time": time.strftime("%H:%M:%S"),
        "side": req.side,
        "ticker": ticker,
        "quantity": round(req.quantity, 4),
        "price": price,
        "fee": fee,
        "total": total_record,
    }
    pf["trades"].insert(0, trade_record)
    pf["trades"] = pf["trades"][:20]
    _sync_trader_balance(node_id)
    save_runtime_state()

    faas_note = ""
    try:
        import urllib.request
        prices = STATE.get("stock_prices", {})
        total_val = pf["cash"] + sum(pf["holdings"].get(t, 0) * prices.get(t, 0) for t in prices)
        if total_val > 0:
            weights = {t: round((pf["holdings"].get(t, 0) * prices.get(t, 0)) / total_val, 4) for t in prices if pf["holdings"].get(t, 0) > 0}
            if weights:
                req_faas = urllib.request.Request(
                    "https://function-ggfhe6cxgwduccdw.eastasia-01.azurewebsites.net/api/RiskCheck",
                    data=json.dumps({"weights": weights}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_faas, timeout=15) as resp:
                    faas_res = json.loads(resp.read().decode("utf-8"))
                    faas_note = f" | FaaS RiskCheck: {faas_res.get('risk_status')} ({faas_res.get('max_weight_asset')}: {faas_res.get('max_weight')*100:.1f}%)"
    except Exception as e:
        faas_note = f" | FaaS Error: {e}"

    action_label = "Mua" if req.side == "BUY" else "Bán"
    return {
        "message": f"[{user['username']}] Khớp lệnh {action_label} {req.quantity:g} cp {ticker} giá ${price} (Phí 0.1%: ${fee}){faas_note}",
        "trade": trade_record,
        "trader_portfolio": pf,
    }


@app.post("/api/trader/rebalance")
def auto_rebalance_fedplus(user: dict = Depends(get_current_user)):
    if not STATE["stock_prices"] or not STATE["allocation"]:
        raise HTTPException(status_code=400, detail="Chưa có dữ liệu tỷ trọng tối ưu từ mô hình thật.")
    node_id = user.get("node_id") or "trader-node-1"
    pf = _get_or_init_portfolio(node_id)
    prices = STATE["stock_prices"]
    alloc = STATE["allocation"]

    total_value = pf["cash"] + sum(pf["holdings"].get(t, 0) * p for t, p in prices.items())
    new_holdings = {}
    spent = 0.0
    for ticker, price in prices.items():
        pct = alloc.get(ticker, 0)
        target_usd = total_value * (pct / 100.0)
        qty = int(target_usd // price) if price > 0 else 0
        new_holdings[ticker] = qty
        spent += qty * price

    pf["holdings"] = new_holdings
    pf["cash"] = round(max(0.0, total_value - spent), 2)
    pf["trades"].insert(
        0,
        {
            "id": f"TRD-{len(pf['trades']) + 1001}",
            "time": time.strftime("%H:%M:%S"),
            "side": "REBALANCE",
            "ticker": STATE["algorithm"],
            "quantity": len(prices),
            "price": 0,
            "fee": 0,
            "total": round(spent, 2),
        },
    )
    pf["trades"] = pf["trades"][:20]
    _sync_trader_balance(node_id)
    save_runtime_state()
    faas_note = ""
    try:
        import urllib.request
        weights = {t: round(pct / 100.0, 4) for t, pct in alloc.items() if pct > 0}
        req_faas = urllib.request.Request(
            "https://function-ggfhe6cxgwduccdw.eastasia-01.azurewebsites.net/api/RiskCheck",
            data=json.dumps({"weights": weights}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_faas, timeout=15) as resp:
            faas_res = json.loads(resp.read().decode("utf-8"))
            faas_note = f" | FaaS RiskCheck: {faas_res.get('risk_status')} ({faas_res.get('max_weight_asset')}: {faas_res.get('max_weight')*100:.1f}%)"
    except Exception as e:
        faas_note = f" | FaaS Error: {e}"

    return {
        "message": f"[{user['username']}] Đã tự động tái cân bằng danh mục theo tỷ trọng tối ưu {STATE['algorithm']}!{faas_note}",
        "trader_portfolio": pf,
    }


@app.post("/api/trader/local-update")
def trader_local_update(user: dict = Depends(get_current_user)):
    if not os.path.exists(DATA_CSV_PATH):
        raise HTTPException(status_code=400, detail="Chưa có file dữ liệu S&P 500 thật (CSV) trên hệ thống.")
    target_id = user.get("node_id") or "trader-node-1"
    from rl.federated import run_incremental_round

    inc = run_incremental_round(
        algorithm=STATE["algorithm"],
        mu_proximal=STATE["mu_regularization"],
        trader_ids=[target_id],
    )
    for node in STATE["nodes"]:
        if node["id"] == target_id and target_id in inc["node_losses"]:
            node["loss"] = inc["node_losses"][target_id]
            return {
                "message": f"Đã huấn luyện PPO cục bộ trên dữ liệu thật cho {target_id} (Loss: {node['loss']})",
                "node": node,
                "nodes": STATE["nodes"],
            }
    save_runtime_state()
    raise HTTPException(status_code=404, detail="Không tìm thấy Trader Node")


@app.post("/api/advisor/chat")
def advisor_chat(req: ChatRequest):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    primary_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

    if not api_key or api_key == "your_gemini_api_key_here":
        return {
            "reply": fallback_advisor(req.message),
            "mode": "fallback",
            "note": "Chưa cấu hình GEMINI_API_KEY trong backend/.env — đang chạy chế độ tư vấn dự phòng.",
        }

    from google import genai
    from google.genai import types

    base_url = os.getenv("GEMINI_BASE_URL", "").strip().rstrip("/")
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(base_url=base_url) if base_url else None,
    )
    system_instruction = (
        "Bạn là Trợ lý AI thông minh, thân thiện và trò chuyện tự nhiên như một người bạn (giống ChatGPT / Gemini). "
        "Bạn có thể thoải mái chào hỏi, trả lời mọi câu hỏi tự do về đời sống, công nghệ, lập trình, tài chính, chứng khoán. "
        "ĐỒNG THỜI, bạn kết nối trực tiếp với hệ thống Quản lý Danh mục Đầu tư Liên hợp (Federated RL - Fed+ trên S&P 500). "
        "TUYỆT ĐỐI không tự bịa số liệu giả định nếu hệ thống báo chưa nạp dữ liệu thật:\n\n"
        + build_portfolio_context()
        + "\n\nQUY TẮC ĐỊNH DẠNG: Tuyệt đối KHÔNG dùng ký hiệu markdown hai dấu sao (**) hoặc gạch dưới (__). "
        "Chỉ viết văn bản thuần túy, dùng dấu gạch ngang (-) khi liệt kê."
    )

    history_lines = []
    for m in req.history[-6:]:
        prefix = "Người dùng" if m.role == "user" else "Trợ lý"
        history_lines.append(f"{prefix}: {m.content}")
    history_text = "\n".join(history_lines)
    prompt = f"{history_text}\nNgười dùng: {req.message}" if history_text else req.message

    models_to_try = [primary_model, "gemini-3.5-flash-lite", "gemini-3.6-flash"]
    seen = set()
    candidate_models = [m for m in models_to_try if not (m in seen or seen.add(m))]

    last_exc = None
    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.7,
                ),
            )
            raw_text = (response.text or "").strip()
            if raw_text:
                clean_reply = raw_text.replace("**", "").replace("__", "").replace("### ", "").replace("## ", "")
                return {"reply": clean_reply, "mode": "gemini", "model": model_name}
        except Exception as exc:
            last_exc = exc
            continue

    fallback_text = fallback_advisor(req.message).replace("**", "")
    return {
        "reply": fallback_text,
        "mode": "fallback",
        "note": f"Không gọi được Gemini API ({type(last_exc).__name__ if last_exc else 'Error'}), đã tự động chuyển sang chế độ dự phòng.",
    }
