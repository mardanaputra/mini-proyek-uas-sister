# Panduan Menjalankan Layanan & Web UI Dashboard (Payment System)

Proyek ini telah dilengkapi dengan **Web UI Dashboard modern** untuk memantau status Node Payment Service secara langsung, melakukan simulasi kegagalan (*fault tolerance*), membuat data booking baru, dan mengeksekusi pembayaran secara interaktif.

---

## 🚀 Cara Menjalankan Layanan

### 1. Prasyarat
- Pastikan **Docker Desktop** telah berjalan di sistem Anda. Jika belum, unduh di [Docker Desktop](https://www.docker.com/get-started/).

### 2. Jalankan Seluruh Kontainer (Build & Start)
Buka terminal/command prompt di dalam direktori `payment-system` lalu jalankan perintah berikut:
```bash
docker compose up -d --build
```
*Perintah ini akan menyusun image Docker berdasarkan file requirements yang sudah diperbaiki dan mengaktifkan 4 layanan:*
- `order` (Booking/Order Service) di port **8000**
- `payment-1` di port **9001** (internal 9000)
- `payment-2` di port **9002** (internal 9000)
- `payment-3` di port **9003** (internal 9000)

### 3. Akses Web UI Dashboard
Buka browser Anda dan akses alamat berikut:
👉 **[http://localhost:8000](http://localhost:8000)**

---

## 🎨 Fitur Web UI Dashboard

1. **Node Payment Service Monitor (Live Polling 2s)**
   - Menampilkan status setiap node (`online` atau `offline`).
   - Visualisasi peran node (`LEADER` dengan efek menyala emas, atau `FOLLOWER`).
   - Menampilkan alamat internal RPC dan klaim Pemimpin (*leader claim*) dari sudut pandang masing-masing node.
2. **Form Pembuatan Booking Interaktif**
   - Masukkan email, ID layanan, dan jumlah pembayaran untuk membuat data transaksi baru yang disimpan langsung ke database Supabase.
3. **Daftar Booking & Riwayat Transaksi**
   - Menampilkan seluruh transaksi terbaru beserta statusnya (`PENDING`, `PAID`, `FAILED`).
   - Menyediakan tombol **Bayar** interaktif pada status `PENDING` yang akan memicu proses pembayaran melalui RPC terdistribusi.
   - Menunjukkan metrik latensi proses serta informasi node mana yang menangani transaksi tersebut.
   - Tombol **Detail Resi** untuk melihat bukti transaksi dalam bentuk data terstruktur yang lengkap.
4. **Panduan Simulasi Terintegrasi**
   - Perintah siap salin untuk menguji keandalan sistem terdistribusi (Fault Tolerance).

---

## 🔬 Skenario Uji Coba Keandalan (Fault Tolerance)

Anda dapat menguji bagaimana algoritma pemilihan pemimpin (**Hirschberg-Sinclair**) bekerja saat terjadi kegagalan sistem langsung dari terminal dan melihat visualisasinya berubah di Web UI:

1. **Buka Web UI Dashboard** di browser. Perhatikan node mana yang bertindak sebagai pemimpin saat awal dinyalakan (biasanya `payment-3` karena memiliki ID tertinggi).
2. **Matikan Node Pemimpin (Leader)** tersebut dengan menjalankan perintah terminal:
   ```bash
   docker compose stop payment-3
   ```
3. **Amati Web UI Dashboard**:
   - Status `payment-3` akan berubah menjadi **Offline** (merah).
   - Node-node lain (`payment-1` dan `payment-2`) akan mendeteksi hilangnya detak jantung (*heartbeat*) dari pemimpin sebelumnya.
   - Proses pemilihan pemimpin baru akan otomatis dijalankan dan diselesaikan dalam ±3 detik.
   - Salah satu node aktif (misal `payment-2`) akan otomatis dipromosikan menjadi **Leader** baru di layar dashboard.
4. **Lakukan Pembayaran**:
   - Tekan tombol **Bayar** pada salah satu booking berstatus `PENDING` di tabel.
   - Pembayaran akan tetap berhasil diproses oleh Leader yang baru (`payment-2`), membuktikan sistem tetap berjalan secara toleran terhadap kegagalan (*fault tolerant*).
5. **Nyalakan kembali Node yang mati**:
   ```bash
   docker compose start payment-3
   ```
6. **Amati Web UI Dashboard**:
   - Node `payment-3` akan kembali menyala (**Online**).
   - Node `payment-3` akan memulai inisiasi pemilihan pemimpin baru karena ID-nya lebih besar, dan akan mengambil alih kembali posisi **Leader** (atau menyesuaikan status konsensusnya).
