import base64
import hashlib
import hmac
import json
import os
import random
import time
from typing import Dict, List, Literal, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

app = FastAPI(
    title="Fed+ Portfolio RL API & Gemini Advisor",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

AUTH_SECRET = os.getenv("AUTH_SECRET", "fedplus-cloud-rl-secret-key-2026")

# Demo accounts with 2 roles only: admin & trader (supports multiple isolated traders)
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
        "display_name": "Trader 1 (Tech Node)",
        "node_id": "trader-node-1",
    },
    "trader2": {
        "password": "123456",
        "role": "trader",
        "display_name": "Trader 2 (Finance Node)",
        "node_id": "trader-node-2",
    },
    "trader3": {
        "password": "123456",
        "role": "trader",
        "display_name": "Trader 3 (Energy & Health Node)",
        "node_id": "trader-node-3",
    },
}

# In-memory state (shared between Admin, Trader, and Gemini Advisor)
STATE = {
    "algorithm": "Fed+",
    "current_round": 10,
    "total_rounds": 10,
    "mu_regularization": 0.05,
    "metrics": {
        "fed_plus": {"annual_return": 24.5, "sharpe_ratio": 1.86, "max_drawdown": -6.8},
        "fed_avg": {"annual_return": 16.2, "sharpe_ratio": 1.42, "max_drawdown": -10.4},
        "local_only": {"annual_return": 11.4, "sharpe_ratio": 1.15, "max_drawdown": -13.2},
        "sp500_bh": {"annual_return": 15.4, "sharpe_ratio": 1.28, "max_drawdown": -11.5},
    },
    "allocation": {
        "NVDA": 24,
        "MSFT": 22,
        "AAPL": 18,
        "JPM": 14,
        "JNJ": 12,
        "CASH": 10,
    },
    "stock_prices": {
        "NVDA": 142.5,
        "MSFT": 425.0,
        "AAPL": 228.5,
        "JPM": 240.0,
        "JNJ": 155.0,
    },
    "portfolios": {
        "trader-node-1": {
            "cash": 2584.5,
            "holdings": {"NVDA": 20, "MSFT": 6, "AAPL": 10, "JPM": 7, "JNJ": 8},
            "trades": [
                {
                    "id": "TRD-1001",
                    "time": "10:15:00",
                    "side": "BUY",
                    "ticker": "NVDA",
                    "quantity": 10,
                    "price": 142.5,
                    "fee": 1.43,
                    "total": 1426.43,
                },
                {
                    "id": "TRD-1002",
                    "time": "11:05:00",
                    "side": "BUY",
                    "ticker": "MSFT",
                    "quantity": 3,
                    "price": 425.0,
                    "fee": 1.28,
                    "total": 1276.28,
                },
            ],
        },
        "trader-node-2": {
            "cash": 3420.0,
            "holdings": {"NVDA": 8, "MSFT": 4, "AAPL": 6, "JPM": 16, "JNJ": 4},
            "trades": [
                {
                    "id": "TRD-2001",
                    "time": "09:45:00",
                    "side": "BUY",
                    "ticker": "JPM",
                    "quantity": 10,
                    "price": 240.0,
                    "fee": 2.4,
                    "total": 2402.4,
                },
            ],
        },
        "trader-node-3": {
            "cash": 4125.0,
            "holdings": {"NVDA": 5, "MSFT": 3, "AAPL": 5, "JPM": 5, "JNJ": 18},
            "trades": [
                {
                    "id": "TRD-3001",
                    "time": "10:30:00",
                    "side": "BUY",
                    "ticker": "JNJ",
                    "quantity": 12,
                    "price": 155.0,
                    "fee": 1.86,
                    "total": 1861.86,
                },
            ],
        },
    },
    "nodes": [
        {
            "id": "trader-node-1",
            "owner": "trader",
            "sector": "Tech (AAPL, MSFT, NVDA)",
            "balance": 12450,
            "status": "Online",
            "round": "10/10",
            "loss": 0.042,
        },
        {
            "id": "trader-node-2",
            "owner": "trader2",
            "sector": "Finance (JPM, BAC, GS)",
            "balance": 11820,
            "status": "Online",
            "round": "10/10",
            "loss": 0.051,
        },
        {
            "id": "trader-node-3",
            "owner": "trader3",
            "sector": "Energy & Health (XOM, JNJ)",
            "balance": 11340,
            "status": "Online",
            "round": "10/10",
            "loss": 0.047,
        },
    ],
    "equity_curve": [
        {"month": "T1", "fedPlus": 10000, "fedAvg": 10000, "localOnly": 10000, "sp500": 10000},
        {"month": "T2", "fedPlus": 10420, "fedAvg": 10210, "localOnly": 10150, "sp500": 10180},
        {"month": "T3", "fedPlus": 10890, "fedAvg": 10380, "localOnly": 9980, "sp500": 10290},
        {"month": "T4", "fedPlus": 11250, "fedAvg": 10610, "localOnly": 10240, "sp500": 10450},
        {"month": "T5", "fedPlus": 11780, "fedAvg": 10890, "localOnly": 10410, "sp500": 10620},
        {"month": "T6", "fedPlus": 12450, "fedAvg": 11240, "localOnly": 10590, "sp500": 10910},
    ],
}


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
    loss: float = 0.055


class NodeUpdateRequest(BaseModel):
    sector: Optional[str] = None
    balance: Optional[float] = None
    status: Optional[Literal["Online", "Offline"]] = None
    loss: Optional[float] = None


class AllocationUpdateRequest(BaseModel):
    allocation: Dict[str, float]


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
    alloc_str = ", ".join(f"{k}: {v}%" for k, v in STATE["allocation"].items())
    m = STATE["metrics"]
    nodes_str = "\n".join(
        f"- {n['id']} ({n['sector']}): Trạng thái={n['status']}, Số dư=${n['balance']:,.0f}, Loss={n['loss']}"
        for n in STATE["nodes"]
    )
    return f"""
Dữ liệu hiện tại của hệ thống Quản lý Danh mục Đầu tư Liên hợp ({STATE['algorithm']} trên S&P 500):
- Thuật toán đang chọn: {STATE['algorithm']} | Vòng huấn luyện: Round {STATE['current_round']}/{STATE['total_rounds']} | Hệ số Regularization mu = {STATE['mu_regularization']}
- Tỷ trọng phân bổ tài sản khuyến nghị: {alloc_str}
- Chỉ số hiệu suất:
  + Fed+ (Đề xuất): Annual Return = {m['fed_plus']['annual_return']}%, Sharpe Ratio = {m['fed_plus']['sharpe_ratio']}, Max Drawdown = {m['fed_plus']['max_drawdown']}%
  + FedAvg: Annual Return = {m['fed_avg']['annual_return']}%, Sharpe Ratio = {m['fed_avg']['sharpe_ratio']}, Max Drawdown = {m['fed_avg']['max_drawdown']}%
  + Local Only: Annual Return = {m['local_only']['annual_return']}%, Sharpe Ratio = {m['local_only']['sharpe_ratio']}, Max Drawdown = {m['local_only']['max_drawdown']}%
  + S&P 500 Buy & Hold: Annual Return = {m['sp500_bh']['annual_return']}%, Sharpe Ratio = {m['sp500_bh']['sharpe_ratio']}, Max Drawdown = {m['sp500_bh']['max_drawdown']}%
- Trạng thái các Trader Nodes (Non-IID):
{nodes_str}
""".strip()


def fallback_advisor(user_message: str) -> str:
    msg = user_message.lower()
    alloc = STATE["allocation"]
    m = STATE["metrics"]

    if any(k in msg for k in ["xin chào", "chào", "hello", "hi", "hey"]):
        return (
            "Chào bạn! Mình là Trợ lý AI của hệ thống Quản lý Danh mục Đầu tư Liên hợp (Fed+ S&P 500). "
            "Bạn có thể hỏi mình bất kỳ điều gì về chứng khoán S&P 500, cách chia vốn, thuật toán Fed+ hoặc rủi ro danh mục nhé!"
        )

    if any(k in msg for k in ["chia", "vốn", "10000", "10.000", "phân bổ", "mua"]):
        lines = [f"- {ticker}: {pct}% (~${pct * 100:,.0f} nếu vốn $10,000)" for ticker, pct in alloc.items()]
        return (
            f"Dựa trên tỷ trọng tối ưu mới nhất từ mô hình {STATE['algorithm']}, khuyến nghị phân bổ danh mục như sau:\n\n"
            + "\n".join(lines)
        )

    if any(k in msg for k in ["so sánh", "fedavg", "hơn", "tại sao"]):
        return (
            f"Fed+ đang vượt trội hơn FedAvg trên cả 3 chỉ số:\n"
            f"- Annual Return: {m['fed_plus']['annual_return']}% vs {m['fed_avg']['annual_return']}%\n"
            f"- Sharpe Ratio: {m['fed_plus']['sharpe_ratio']} vs {m['fed_avg']['sharpe_ratio']}\n"
            f"- Max Drawdown: {m['fed_plus']['max_drawdown']}% vs {m['fed_avg']['max_drawdown']}%\n\n"
            "Nguyên nhân là Fed+ bổ sung thành phần phạt Proximal Regularization giúp tránh hiện tượng Client Drift trên dữ liệu tài chính Non-IID."
        )

    return (
        "Mình là Trợ lý Tư vấn Danh mục Fed+. Bạn có thể hỏi mình về cách chia vốn, "
        "so sánh Fed+ vs FedAvg vs S&P 500, hoặc đánh giá rủi ro và trạng thái các Trader Nodes."
    )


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


@app.get("/api/auth/me")
def auth_me(user: dict = Depends(get_current_user)):
    return {"user": user}


# --- System & Dashboard Endpoints ---
@app.get("/api/health")
def health_check():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_ready = bool(api_key and api_key != "your_gemini_api_key_here")
    return {"status": "ok", "gemini_configured": gemini_ready}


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
    node_id = user.get("node_id") or "trader-node-1"
    node_obj = next((n for n in STATE["nodes"] if n["id"] == node_id), STATE["nodes"][0])
    pf = _get_or_init_portfolio(node_obj["id"], node_obj["balance"])
    return {
        "algorithm": STATE["algorithm"],
        "current_round": STATE["current_round"],
        "total_rounds": STATE["total_rounds"],
        "mu_regularization": STATE["mu_regularization"],
        "metrics": STATE["metrics"],
        "allocation": STATE["allocation"],
        "stock_prices": STATE["stock_prices"],
        "trader_portfolio": pf,
        "equity_curve": STATE["equity_curve"],
        "nodes": STATE["nodes"],
    }


@app.get("/api/cluster/status")
def get_cluster_status():
    return {
        "current_round": STATE["current_round"],
        "total_rounds": STATE["total_rounds"],
        "nodes": STATE["nodes"],
    }


# --- Admin Only Endpoints ---
@app.post("/api/federated/start-round")
def start_federated_round(_admin: dict = Depends(require_admin)):
    STATE["current_round"] += 1
    STATE["total_rounds"] = max(STATE["total_rounds"], STATE["current_round"])
    for node in STATE["nodes"]:
        if node["status"] == "Online":
            node["round"] = f"{STATE['current_round']}/{STATE['total_rounds']}"
            node["loss"] = round(max(0.012, node["loss"] - random.uniform(0.001, 0.004)), 4)
            node["balance"] = round(node["balance"] * (1 + random.uniform(0.002, 0.012)), 2)
    return {
        "message": f"Hoàn tất {STATE['algorithm']} Round {STATE['current_round']}",
        "current_round": STATE["current_round"],
        "nodes": STATE["nodes"],
    }


@app.put("/api/admin/config")
def update_config(req: ConfigUpdateRequest, _admin: dict = Depends(require_admin)):
    if not (0.0 <= req.mu_regularization <= 1.0):
        raise HTTPException(status_code=400, detail="Hệ số mu phải nằm trong khoảng 0.0 đến 1.0")
    STATE["algorithm"] = req.algorithm
    STATE["mu_regularization"] = round(req.mu_regularization, 4)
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

    # Auto-create isolated trader login account for this node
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

    # Create strictly isolated private portfolio & trade history for this trader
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
            if req.status is not None:
                node["status"] = req.status
            if req.loss is not None:
                node["loss"] = round(max(0.0, req.loss), 4)
            return {"message": f"Đã cập nhật dữ liệu cho {node_id}", "node": node, "nodes": STATE["nodes"]}
    raise HTTPException(status_code=404, detail=f"Không tìm thấy node {node_id}")


@app.put("/api/admin/allocation")
def update_allocation(req: AllocationUpdateRequest, _admin: dict = Depends(require_admin)):
    total = sum(req.allocation.values())
    if abs(total - 100) > 0.5:
        raise HTTPException(status_code=400, detail=f"Tổng tỷ trọng cổ phiếu phải bằng 100% (hiện tại: {total:.1f}%)")
    STATE["allocation"] = {k.upper(): round(v, 1) for k, v in req.allocation.items()}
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
    node_id = user.get("node_id") or "trader-node-1"
    ticker = req.ticker.upper().strip()
    prices = STATE["stock_prices"]
    if ticker not in prices:
        raise HTTPException(status_code=400, detail=f"Mã cổ phiếu '{ticker}' không nằm trong danh sách hỗ trợ")
    if req.quantity <= 0:
        raise HTTPException(status_code=400, detail="Số lượng giao dịch phải lớn hơn 0")

    price = prices[ticker]
    subtotal = round(req.quantity * price, 2)
    fee = round(subtotal * 0.001, 2)  # 0.1% transaction cost
    pf = _get_or_init_portfolio(node_id)

    if req.side == "BUY":
        total_cost = round(subtotal + fee, 2)
        if pf["cash"] < total_cost:
            raise HTTPException(
                status_code=400,
                detail=f"Không đủ tiền mặt! Cần ${total_cost:,.2f}, hiện có ${pf['cash']:,.2f}",
            )
        pf["cash"] = round(pf["cash"] - total_cost, 2)
        pf["holdings"][ticker] = round(pf["holdings"].get(ticker, 0) + req.quantity, 4)
        total_record = total_cost
    else:
        current_qty = pf["holdings"].get(ticker, 0)
        if current_qty < req.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Không đủ cổ phiếu {ticker} để bán! Hiện đang nắm giữ {current_qty} cp",
            )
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

    action_label = "Mua" if req.side == "BUY" else "Bán"
    return {
        "message": f"[{user['username']}] Khớp lệnh {action_label} {req.quantity:g} cp {ticker} giá ${price} (Phí 0.1%: ${fee})",
        "trade": trade_record,
        "trader_portfolio": pf,
    }


@app.post("/api/trader/rebalance")
def auto_rebalance_fedplus(user: dict = Depends(get_current_user)):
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
        qty = int(target_usd // price)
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
    return {
        "message": f"[{user['username']}] Đã tự động tái cân bằng danh mục theo tỷ trọng tối ưu {STATE['algorithm']}!",
        "trader_portfolio": pf,
    }


# --- Trader Endpoint ---
@app.post("/api/trader/local-update")
def trader_local_update(user: dict = Depends(get_current_user)):
    target_id = user.get("node_id") or "trader-node-1"
    for node in STATE["nodes"]:
        if node["id"] == target_id:
            node["loss"] = round(max(0.012, node["loss"] - random.uniform(0.001, 0.003)), 4)
            return {
                "message": f"Đã huấn luyện cục bộ PPO và gửi trọng số từ {target_id} lên Server",
                "node": node,
                "nodes": STATE["nodes"],
            }
    raise HTTPException(status_code=404, detail="Không tìm thấy Trader Node")


# --- Gemini Advisor Chat Endpoint ---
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

    client = genai.Client(api_key=api_key)
    system_instruction = (
        "Bạn là Trợ lý AI thông minh, thân thiện và trò chuyện tự nhiên như một người bạn (giống ChatGPT / Gemini). "
        "Bạn có thể thoải mái chào hỏi (như 'xin chào', 'bạn là ai'), trả lời mọi câu hỏi tự do "
        "về đời sống, công nghệ, lập trình, tài chính, chứng khoán hoặc bất kỳ chủ đề gì người dùng muốn chat. "
        "ĐỒNG THỜI, bạn am hiểu hệ thống Quản lý Danh mục Đầu tư Liên hợp (Federated RL - Fed+ trên S&P 500) của đồ án này. "
        "Khi người dùng hỏi về phân bổ vốn, tỷ trọng cổ phiếu, số dư các Trader Node, Fed+ vs FedAvg hay rủi ro, "
        "hãy dùng dữ liệu mới nhất sau để giải đáp chính xác:\n\n"
        + build_portfolio_context()
        + "\n\nQUY TẮC BẮT BUỘC VỀ ĐỊNH DẠNG: Tuyệt đối KHÔNG sử dụng ký hiệu markdown hai dấu sao (**) hoặc gạch dưới (__) "
        "để in đậm. Chỉ viết văn bản thuần túy, dùng dấu gạch ngang (-) khi liệt kê, câu văn tự nhiên, ngắt dòng dễ đọc."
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
