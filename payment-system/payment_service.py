# Distributed Payment Service sederhana dengan mekanisme leader election (Hirschberg-Sinclair) dan RPC untuk proses pembayaran.
import os, time, uuid, threading, logging
from typing import Dict, Optional

import requests
from flask import Flask, request, jsonify

# Inisialisasi Flask app untuk payment service
app = Flask(__name__)

# Konfigurasi logging agar output log lebih bersih
log_werkzeug = logging.getLogger('werkzeug')
log_werkzeug.setLevel(logging.ERROR)

NODE_NAME = os.getenv("NODE_NAME", "payment-1")
NODE_ID = int(os.getenv("NODE_ID", "1"))
ALL_NODES_RAW = os.getenv("ALL_NODES", "payment-1:1,payment-2:2,payment-3:3")

NODES: Dict[int, str] = {}
for item in [x.strip() for x in ALL_NODES_RAW.split(",") if x.strip()]:
    host, sid = item.split(":")
    NODES[int(sid)] = host

SELF_URL = f"http://{NODE_NAME}:9000"

# --- TOPOLOGI CINCIN (RING) UNTUK HIRSCHBERG-SINCLAIR ---
# Kalkulasi siapa tetangga Kiri dan Kanan dari node ini secara sirkular
sorted_nids = sorted(list(NODES.keys()))
my_idx = sorted_nids.index(NODE_ID)
LEFT_ID = sorted_nids[(my_idx - 1) % len(sorted_nids)]
RIGHT_ID = sorted_nids[(my_idx + 1) % len(sorted_nids)]
# --------------------------------------------------------

# Variabel global state
state_lock = threading.Lock()
leader_id: Optional[int] = None
leader_url: Optional[str] = None
is_leader = False
election_in_progress = False
last_heartbeat = time.time()

# State tambahan khusus untuk Hirschberg-Sinclair
k_phase = 0
replies_received = 0

# Dictionary untuk menyimpan data pembayaran (idempotent)
PAYMENTS: Dict[str, dict] = {} 

def log(msg: str):
    print(f"[{NODE_NAME} id={NODE_ID}] {msg}", flush=True)

def rpc_call(url: str, method: str, params: dict, timeout=1.0):
    r = requests.post(f"{url}/rpc", json={"method": method, "params": params}, timeout=timeout)
    r.raise_for_status()
    return r.json()

def broadcast(method: str, params: dict):
    for nid, host in NODES.items():
        if nid == NODE_ID:
            continue
        try:
            rpc_call(f"http://{host}:9000", method, params, timeout=0.8)
        except Exception:
            pass

def become_leader():
    global leader_id, leader_url, is_leader, election_in_progress, last_heartbeat
    with state_lock:
        leader_id = NODE_ID
        leader_url = SELF_URL
        is_leader = True
        election_in_progress = False
        last_heartbeat = time.time()
    log("BECOME LEADER -> broadcast coordinator")
    broadcast("coordinator", {"leader_id": leader_id, "leader_url": leader_url})


# ----------------------------------------------------
# FUNGSI START ELECTION - HIRSCHBERG-SINCLAIR
# ----------------------------------------------------
def start_election():
    global election_in_progress, k_phase, replies_received
    
    # Jika hanya ada 1 node, otomatis jadi leader
    if LEFT_ID == NODE_ID:
        become_leader()
        return

    with state_lock:
        if election_in_progress and k_phase > 0:
            return  # Jangan ulangi jika sudah masuk fase lanjutan
        election_in_progress = True
        k_phase = 0
        replies_received = 0

    log(f"ELECTION started (Hirschberg-Sinclair) - Phase {k_phase}")
    hop = 2 ** k_phase

    # Kirim pesan secara asinkron ke Kiri dan Kanan
    def send_out(h=hop):
        try:
            rpc_call(f"http://{NODES[LEFT_ID]}:9000", "hs_election", {
                "initiator": NODE_ID, "direction": "left", "hop": h
            }, timeout=1.0)
        except Exception: pass
            
        try:
            rpc_call(f"http://{NODES[RIGHT_ID]}:9000", "hs_election", {
                "initiator": NODE_ID, "direction": "right", "hop": h
            }, timeout=1.0)
        except Exception: pass

    threading.Thread(target=send_out, daemon=True).start()

    # Timeout recovery: Jika dalam 5 detik tidak ada konfirmasi leader, ulangi election
    def wait_and_retry():
        global election_in_progress, leader_id  # <--- TAMBAHKAN BARIS INI
        time.sleep(5.0)
        with state_lock:
            still_waiting = election_in_progress and (leader_id is None)
        if still_waiting:
            log("Election timeout, retrying...")
            with state_lock:
                election_in_progress = False
            start_election()

    threading.Thread(target=wait_and_retry, daemon=True).start()

    threading.Thread(target=wait_and_retry, daemon=True).start()


@app.post("/rpc")
def rpc():
    global last_heartbeat, leader_id, leader_url, is_leader, election_in_progress

    body = request.get_json(force=True, silent=True) or {}
    method = body.get("method")
    params = body.get("params") or {}

    if method == "who_is_leader":
        with state_lock:
            return jsonify({"result": {"leader_id": leader_id, "leader_url": leader_url, "i_am_leader": is_leader}})

    if method == "heartbeat":        
        with state_lock:
            leader_id = int(params.get("leader_id"))
            leader_url = params.get("leader_url")
            is_leader = (leader_id == NODE_ID)
            last_heartbeat = time.time()
            election_in_progress = False
        return jsonify({"result": "OK"})

    if method == "coordinator":
        with state_lock:
            leader_id = int(params.get("leader_id"))
            leader_url = params.get("leader_url")
            is_leader = (leader_id == NODE_ID)
            last_heartbeat = time.time()
            election_in_progress = False
        log(f"COORDINATOR received: leader_id={leader_id}")
        return jsonify({"result": "OK"})

    # ----------------------------------------------------
    # HANDLER HIRSCHBERG-SINCLAIR ELECTION
    # ----------------------------------------------------
    if method == "hs_election":
        initiator = int(params.get("initiator"))
        direction = params.get("direction")
        hop = int(params.get("hop"))

        # Jika pesan memutari cincin penuh, inisiator sah jadi leader
        if initiator == NODE_ID:
            become_leader()
            return jsonify({"result": "OK"})

        # Jika ID inisiator lebih besar dari ID kita
        if initiator > NODE_ID:
            if hop > 1:
                # Teruskan (Forward) ke arah yang sama
                next_node_id = LEFT_ID if direction == "left" else RIGHT_ID
                def forward(ini=initiator, d=direction, h=hop, nxt=next_node_id):
                    try:
                        rpc_call(f"http://{NODES[nxt]}:9000", "hs_election", {
                            "initiator": ini, "direction": d, "hop": h - 1
                        }, timeout=1.0)
                    except: pass
                threading.Thread(target=forward, daemon=True).start()
            else:
                # Batas jarak tercapai, kirim balasan (Reply) putar balik
                reply_dir = "right" if direction == "left" else "left"
                next_node_id = RIGHT_ID if direction == "left" else LEFT_ID
                def reply(ini=initiator, d=reply_dir, nxt=next_node_id):
                    try:
                        rpc_call(f"http://{NODES[nxt]}:9000", "hs_reply", {
                            "initiator": ini, "direction": d
                        }, timeout=1.0)
                    except: pass
                threading.Thread(target=reply, daemon=True).start()
            return jsonify({"result": "OK"})

        # Jika ID inisiator lebih kecil, telan (swallow) pesannya karena inisiator kalah
        if initiator < NODE_ID:
            log(f"Swallowed message from {initiator} (We are stronger)")
            return jsonify({"result": "IGNORED"})

    if method == "hs_reply":
        initiator = int(params.get("initiator"))
        direction = params.get("direction")

        if initiator == NODE_ID:
            # Pesan reply kembali ke inisiator
            global k_phase, replies_received
            with state_lock:
                replies_received += 1
                local_replies = replies_received
                local_k = k_phase

            # Jika dapat balasan selamat dari dua sisi (Kiri & Kanan), lanjut fase berikutnya
            if local_replies == 2:
                with state_lock:
                    k_phase += 1
                    replies_received = 0
                    new_k = k_phase
                
                log(f"Phase {local_k} complete. Advancing to Phase {new_k}")
                new_hop = 2 ** new_k
                
                def send_next_phase(h=new_hop):
                    try:
                        rpc_call(f"http://{NODES[LEFT_ID]}:9000", "hs_election", {
                            "initiator": NODE_ID, "direction": "left", "hop": h
                        }, timeout=1.0)
                    except: pass
                    try:
                        rpc_call(f"http://{NODES[RIGHT_ID]}:9000", "hs_election", {
                            "initiator": NODE_ID, "direction": "right", "hop": h
                        }, timeout=1.0)
                    except: pass
                threading.Thread(target=send_next_phase, daemon=True).start()
            return jsonify({"result": "OK"})
        else:
            # Node perantara: teruskan pesan reply ini searah jarum jam atau sebaliknya
            next_node_id = LEFT_ID if direction == "left" else RIGHT_ID
            def fwd_reply(ini=initiator, d=direction, nxt=next_node_id):
                try:
                    rpc_call(f"http://{NODES[nxt]}:9000", "hs_reply", {
                        "initiator": ini, "direction": d
                    }, timeout=1.0)
                except: pass
            threading.Thread(target=fwd_reply, daemon=True).start()
            return jsonify({"result": "OK"})
    # ----------------------------------------------------

    if method == "pay":
        order_id = str(params.get("order_id"))
        amount = int(params.get("amount", 0))
        corr = str(params.get("correlation_id", ""))

        with state_lock:
            local_is_leader = is_leader
            l_id = leader_id
            l_url = leader_url

        if not local_is_leader:
            return jsonify({"error": {"code": "NOT_LEADER", "leader_id": l_id, "leader_url": l_url}}), 409

        if order_id in PAYMENTS:  
            return jsonify({"result": PAYMENTS[order_id]})

        time.sleep(0.12)  # Simulasi proses synchronous untuk sekarang

        receipt = {
            "order_id": order_id,
            "amount": amount,
            "charged_by": NODE_NAME,
            "leader_id": NODE_ID,
            "correlation_id": corr,
            "receipt_id": str(uuid.uuid4())[:8],
            "charged_at": time.time(),
        }
        PAYMENTS[order_id] = receipt
        log(f"I am the leader processing the payment={leader_id}")
        return jsonify({"result": receipt})

    return jsonify({"error": {"code": "NO_SUCH_METHOD"}}), 400


def heartbeat_loop():
    while True:
        time.sleep(1.0)
        with state_lock:
            if not is_leader:
                continue
            hb = {"leader_id": leader_id, "leader_url": leader_url}
        for nid, host in NODES.items():
            if nid == NODE_ID:
                continue
            try:
                rpc_call(f"http://{host}:9000", "heartbeat", hb, timeout=2.0)
            except Exception:
                pass


def monitor_loop():
    while True:
        time.sleep(0.5)
        with state_lock:
            if is_leader:
                continue
            lh = last_heartbeat
        if (time.time() - lh) > 10:
            start_election()


def bootstrap():
    time.sleep(1.0 + 0.5 * NODE_ID)
    start_election()

if __name__ == "__main__":
    threading.Thread(target=heartbeat_loop, daemon=True).start()
    threading.Thread(target=monitor_loop, daemon=True).start()
    threading.Thread(target=bootstrap, daemon=True).start()

    log("starting payment service on :9000")
    app.run(host="0.0.0.0", port=9000, threaded=True)