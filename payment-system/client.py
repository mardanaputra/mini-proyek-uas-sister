import time, requests, uuid

BASE = "http://localhost:8000"

def create_booking(email, service_id, amount):
    r = requests.post(f"{BASE}/bookings", json={
        "email": email, 
        "service_id": service_id, 
        "amount": amount
    })
    r.raise_for_status()
    return r.json()

def pay(booking_id):
    corr = str(uuid.uuid4())
    print(f"[*] Memproses pembayaran untuk Booking ID: {booking_id}...")
    r = requests.post(f"{BASE}/bookings/{booking_id}/pay", headers={"X-Correlation-Id": corr})
    
    # Tambahan: Tangkap pesan error spesifik dari backend jika gagal
    if r.status_code != 200:
        print("INFO ERROR DARI SERVER:", r.json())
        
    r.raise_for_status()
    return r.json()

if __name__ == "__main__":
    b = create_booking("test@mail.com", "SVC-01", 50000)
    print("Berhasil Dibuat:", b)

    # Ubah jeda menjadi 5 detik agar Payment Service selesai Leader Election
    print("Menunggu sistem Payment siap (5 detik)...")
    time.sleep(5) 
    
    out = pay(b["id"]) 
    print("Hasil Pembayaran:", out)