import azure.functions as func
import json

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)

@app.route(route="RiskCheck")
def RiskCheck(req: func.HttpRequest) -> func.HttpResponse:
    try:
        data = req.get_json()
        weights = data.get("weights", {})
    except Exception:
        weights = {"NVDA": 0.45, "AAPL": 0.30, "MSFT": 0.25}

    max_asset = max(weights, key=weights.get) if weights else "N/A"
    max_w = weights.get(max_asset, 0)
    status = "WARNING: High Concentration" if max_w > 0.35 else "OK: Diversified"

    result = {
        "service": "Azure Functions (FaaS)",
        "max_weight_asset": max_asset,
        "max_weight": max_w,
        "risk_status": status
    }
    return func.HttpResponse(json.dumps(result), mimetype="application/json", status_code=200)