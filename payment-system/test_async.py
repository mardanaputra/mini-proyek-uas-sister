import requests
import time

# Ingat, kita menggunakan port 8080 sekarang!
BASE_URL = "http://localhost:8080"

print("1. Membuat Order Baru...")
order_res = requests.post(f"{BASE_URL}/orders", json={"amount": 150000})
order_data = order_res.json()
order_id = order_data['order_id']
print(f"   [OK] Order terbuat dengan ID: {order_id}\n")

print("2. Meminta Pembayaran (Asynchronous)...")
pay_res = requests.post(f"{BASE_URL}/orders/{order_id}/pay")
print(f"   [Respons Cepat dari Order Service]:")
print(f"   {pay_res.json()}\n")

print("3. Menunggu 2 detik agar RabbitMQ & Leader memproses...")
time.sleep(2)

print("4. Mengecek Status Order Terakhir...")
check_res = requests.get(f"{BASE_URL}/orders/{order_id}")
print(f"   [Status Saat Ini]: {check_res.json()['status']}")
if check_res.json().get('receipt'):
    print(f"   [Bukti Pembayaran]: {check_res.json()['receipt']}")