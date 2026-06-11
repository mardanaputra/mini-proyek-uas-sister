import os, time, uuid
from flask import Flask, request, jsonify
import requests
from supabase import create_client, Client

app = Flask(__name__, static_folder="static", static_url_path="")

# Konfigurasi Supabase
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://xnaqushologntgglmsfz.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InhuYXF1c2hvbG9nbnRnZ2xtc2Z6Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODAzMTMxMTgsImV4cCI6MjA5NTg4OTExOH0.N8zQ8WhSP1UvYsKwOy7BMzO0H5EGPHno7VTJsWRO_gk")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Konfigurasi node payment service untuk RPC
PAYMENT_NODES = [x.strip() for x in os.getenv(
    "PAYMENT_NODES",
    "http://payment-1:9000,http://payment-2:9000,http://payment-3:9000"
).split(",") if x.strip()]

_rr = 0

# Fungsi RPC dasar (sama seperti order_service.py bawaan)
def rpc_call(base_url: str, method: str, params: dict, timeout=1.5):
    payload = {"method": method, "params": params}
    r = requests.post(f"{base_url}/rpc", json=payload, timeout=timeout)
    r.raise_for_status()
    return r.json()

def pick_node():
    global _rr
    _rr = (_rr + 1) % len(PAYMENT_NODES)
    return PAYMENT_NODES[_rr]

def find_leader():
    best = None
    for n in PAYMENT_NODES:
        try:
            out = rpc_call(n, "who_is_leader", {}, timeout=0.8).get("result") or {}
            if not out.get("leader_id"): continue
            if (best is None) or int(out["leader_id"]) > int(best["leader_id"]):
                best = out
        except Exception:
            continue
    return best

# UI & Api Status Endpoints
@app.route("/")
def index():
    return app.send_static_file("index.html")

@app.get("/api/bookings")
def get_bookings():
    try:
        try:
            response = supabase.table("bookings").select("*").order("id", desc=True).limit(50).execute()
        except Exception:
            try:
                response = supabase.table("bookings").select("*").order("created_at", desc=True).limit(50).execute()
            except Exception:
                response = supabase.table("bookings").select("*").execute()
        return jsonify(response.data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.get("/api/nodes-status")
def nodes_status():
    status_list = []
    for node in PAYMENT_NODES:
        name = node.replace("http://", "").split(":")[0]
        try:
            node_id = int(name.split("-")[-1])
        except Exception:
            node_id = 0
            
        try:
            out = rpc_call(node, "who_is_leader", {}, timeout=0.6).get("result") or {}
            status_list.append({
                "name": name,
                "id": node_id,
                "url": node,
                "status": "online",
                "leader_id": out.get("leader_id"),
                "is_leader": out.get("i_am_leader", False)
            })
        except Exception:
            status_list.append({
                "name": name,
                "id": node_id,
                "url": node,
                "status": "offline",
                "leader_id": None,
                "is_leader": False
            })
    return jsonify(status_list)

# ENDPOINT 1: Membuat Booking Baru
@app.post("/bookings")
def create_booking():
    body = request.get_json(force=True, silent=True) or {}
    amount = int(body.get("amount", 0))
    email = body.get("email", "")
    service_id = body.get("service_id", "")

    if amount <= 0 or not email or not service_id:
        return jsonify({"error": "Data tidak lengkap atau amount <= 0"}), 400

    # Insert data ke Supabase
    response = supabase.table("bookings").insert({
        "email": email,
        "service_id": service_id,
        "amount": amount,
        "status": "PENDING"
    }).execute()
    
    data = response.data[0]
    return jsonify(data), 201

# ENDPOINT 2: Mengecek Status Booking
@app.get("/bookings/<booking_id>")
def get_booking(booking_id):
    response = supabase.table("bookings").select("*").eq("id", booking_id).execute()
    if not response.data:
        return jsonify({"error": "not found"}), 404
    return jsonify(response.data[0])

# ENDPOINT 3: Membayar Booking (Komunikasi RPC ke Payment Service)
@app.post("/bookings/<booking_id>/pay")
def pay(booking_id):
    # 1. Ambil data booking dari Supabase
    response = supabase.table("bookings").select("*").eq("id", booking_id).execute()
    if not response.data:
        return jsonify({"error": "not found"}), 404
    
    b = response.data[0]
    if b["status"] == "PAID":
        return jsonify(b)

    corr_id = request.headers.get("X-Correlation-Id") or str(uuid.uuid4())
    t0 = time.time()
    chosen = pick_node()

    def try_pay(base_url: str):
        t_rpc0 = time.time()
        resp = rpc_call(base_url, "pay", {
            "order_id": booking_id, # Parameter di payment_service tetap order_id
            "amount": b["amount"],
            "correlation_id": corr_id
        })
        return resp, int((time.time() - t_rpc0) * 1000)

    try:
        resp, rpc_ms = try_pay(chosen)
    except Exception as e:
        return jsonify({"error": "payment node unreachable", "detail": str(e)}), 503

    # Logika Leader Election: Redirect ke Leader jika salah sasaran
    if resp.get("error", {}).get("code") == "NOT_LEADER":
        leader_url = resp["error"].get("leader_url")
        if not leader_url:
            leader = find_leader()
            leader_url = leader["leader_url"] if leader else None

        if not leader_url:
            return jsonify({"error": "no leader known yet, retry in a moment"}), 503

        resp2, rpc_ms2 = try_pay(leader_url)
        rpc_ms += rpc_ms2
        resp = resp2
        chosen = f"leader node"

    # 2. Update status ke Supabase jika pembayaran sukses
    if "result" in resp:
        updated = supabase.table("bookings").update({
            "status": "PAID",
            "receipt": resp["result"]
        }).eq("id", booking_id).execute()
        b = updated.data[0]
    else:
        b["status"] = "FAILED"

    total_ms = int((time.time() - t0) * 1000)

    return jsonify({
        "booking": b,
        "metrics": {"rpc_total_ms": rpc_ms, "end_to_end_ms": total_ms}
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, threaded=True)