import os, time, uuid, json
from flask import Flask, request, jsonify
import requests
import pika

app = Flask(__name__)

# Konfigurasi RabbitMQ
RABBIT_HOST = os.getenv("RABBIT_HOST", "rabbitmq")
REQ_QUEUE = "payment_requests"

ORDERS = {}

@app.post("/orders")
def create_order():
    body = request.get_json(force=True, silent=True) or {}
    amount = int(body.get("amount", 0))

    if amount <= 0:
        return jsonify({"error": "amount must be > 0"}), 400

    order_id = str(uuid.uuid4())[:8]
    ORDERS[order_id] = {"order_id": order_id, "amount": amount, "status": "PENDING", "receipt": None}
    return jsonify(ORDERS[order_id]), 201

@app.get("/orders/<order_id>")
def get_order(order_id):
    o = ORDERS.get(order_id)
    if not o:
        return jsonify({"error": "not found"}), 404
    return jsonify(o)

@app.post("/orders/<order_id>/pay")
def pay(order_id):
    o = ORDERS.get(order_id)
    if not o:
        return jsonify({"error": "not found"}), 404
    
    # Jika sudah diproses atau sedang diproses, jangan dikirim lagi ke antrean
    if o["status"] in ["PAID", "PROCESSING"]:
        return jsonify(o)

    corr_id = request.headers.get("X-Correlation-Id") or str(uuid.uuid4())

    try:
        # Kirim pesan ke RabbitMQ secara asinkron (Publish)
        connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBIT_HOST))
        channel = connection.channel()
        channel.queue_declare(queue=REQ_QUEUE, durable=True)
        
        payload = {
            "order_id": order_id,
            "amount": o["amount"],
            "correlation_id": corr_id
        }
        
        channel.basic_publish(
            exchange="",
            routing_key=REQ_QUEUE,
            body=json.dumps(payload).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2)
        )
        connection.close()

        # Update status menjadi PROCESSING, respons langsung dikembalikan ke client
        o["status"] = "PROCESSING"
        
        return jsonify({
            "order": o,
            "message": "Payment request queued asynchronously via RabbitMQ",
            "correlation_id": corr_id
        }), 202

    except Exception as e:
        return jsonify({"error": "Failed to queue payment", "detail": str(e)}), 503

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, threaded=True)