// --- STATE MANAGEMENT ---
let paymentNodes = [];
let bookingsList = [];

// --- CONSTANTS ---
const NODES_POLL_INTERVAL = 2000; // 2 seconds
const BOOKINGS_POLL_INTERVAL = 5000; // 5 seconds

// --- DOM ELEMENTS ---
const nodesGrid = document.getElementById("nodes-grid");
const bookingsListTbody = document.getElementById("bookings-list");
const bookingForm = document.getElementById("booking-form");
const receiptModal = document.getElementById("receipt-modal");
const toastContainer = document.getElementById("toast-container");

// --- INITIALIZATION ---
document.addEventListener("DOMContentLoaded", () => {
    // Initial fetch
    fetchNodesStatus();
    fetchBookings();

    // Start Polling Loops
    setInterval(fetchNodesStatus, NODES_POLL_INTERVAL);
    setInterval(fetchBookings, BOOKINGS_POLL_INTERVAL);

    // Form Event Listener
    bookingForm.addEventListener("submit", handleBookingSubmit);

    // Modal Close Listeners
    document.getElementById("btn-close-modal").addEventListener("click", closeModal);
    document.getElementById("btn-close-modal-footer").addEventListener("click", closeModal);
    receiptModal.addEventListener("click", (e) => {
        if (e.target === receiptModal) closeModal();
    });
});

// --- API FETCH FUNCTIONS ---

// 1. Fetch Payment Nodes status
async function fetchNodesStatus() {
    try {
        const response = await fetch("/api/nodes-status");
        if (!response.ok) throw new Error("Gagal mengambil status node");
        paymentNodes = await response.json();
        renderNodes(paymentNodes);
        
        // Update header connection status
        updateHeaderStatus(true);
    } catch (error) {
        console.error(error);
        updateHeaderStatus(false);
    }
}

// 2. Fetch bookings history
async function fetchBookings() {
    try {
        const response = await fetch("/api/bookings");
        if (!response.ok) throw new Error("Gagal mengambil data booking");
        bookingsList = await response.json();
        renderBookings(bookingsList);
    } catch (error) {
        console.error(error);
    }
}

// --- RENDERING FUNCTIONS ---

function updateHeaderStatus(isOnline) {
    const pulse = document.getElementById("main-status-pulse");
    const text = document.getElementById("main-status-text");
    
    if (isOnline) {
        pulse.className = "pulse-dot green";
        text.innerText = "Terhubung ke Booking Service";
    } else {
        pulse.className = "pulse-dot red";
        text.innerText = "Koneksi terputus ke Booking Service";
    }
}

// Render Node cards
function renderNodes(nodes) {
    if (!nodes || nodes.length === 0) {
        nodesGrid.innerHTML = `<p class="empty-state">Tidak ada node terkonfigurasi.</p>`;
        return;
    }

    nodesGrid.innerHTML = nodes.map(node => {
        const isOnline = node.status === "online";
        const isLeader = node.is_leader && isOnline;
        
        let roleText = "Follower";
        let roleClass = "follower";
        
        if (!isOnline) {
            roleText = "Offline";
            roleClass = "offline";
        } else if (isLeader) {
            roleText = "Leader";
            roleClass = "leader";
        }

        const cardClass = `node-card ${isOnline ? 'online' : 'offline'} ${isLeader ? 'leader' : ''}`;
        const pulseClass = `pulse-dot ${isOnline ? 'green' : 'red'}`;

        return `
            <div class="node-card ${cardClass}" id="node-${node.name}">
                <div class="node-header">
                    <div class="node-title-group">
                        <h3>${node.name.toUpperCase()} <span class="node-id">ID: ${node.id}</span></h3>
                    </div>
                    <span class="node-status-badge">
                        <span class="${pulseClass}"></span>
                        ${node.status}
                    </span>
                </div>
                <div>
                    <span class="badge-role ${roleClass}">${roleText}</span>
                </div>
                <div class="node-details">
                    <div class="node-detail-row">
                        <span>Alamat Node RPC</span>
                        <span class="val font-semibold">${node.url}</span>
                    </div>
                    <div class="node-detail-row">
                        <span>Klaim Pemimpin</span>
                        <span class="val font-semibold">${node.leader_id ? 'Node ' + node.leader_id : '--'}</span>
                    </div>
                </div>
            </div>
        `;
    }).join("");
}

// Render Bookings list table
function renderBookings(bookings) {
    if (!bookings || bookings.length === 0) {
        bookingsListTbody.innerHTML = `
            <tr class="empty-state">
                <td colspan="7">Belum ada transaksi. Silakan buat booking baru!</td>
            </tr>
        `;
        return;
    }

    bookingsListTbody.innerHTML = bookings.map(b => {
        let statusBadge = "";
        let actionButton = "";
        let metricsInfo = "";

        if (b.status === "PENDING") {
            statusBadge = `<span class="badge badge-pending">PENDING</span>`;
            actionButton = `
                <button class="btn btn-primary btn-sm" id="btn-pay-${b.id}" onclick="payBooking('${b.id}')">
                    <i class="fa-solid fa-credit-card"></i> Bayar
                </button>
            `;
            metricsInfo = `<span class="text-muted">Menunggu pembayaran</span>`;
        } else if (b.status === "PAID") {
            statusBadge = `<span class="badge badge-paid"><i class="fa-solid fa-check"></i> PAID</span>`;
            
            // Generate clean string representation for viewing
            const escapedReceipt = JSON.stringify(b).replace(/'/g, "&#39;");
            actionButton = `
                <button class="btn btn-secondary btn-sm" onclick='viewReceipt(${escapedReceipt})'>
                    <i class="fa-solid fa-receipt"></i> Detail Resi
                </button>
            `;
            
            // Build metrics info pill
            if (b.receipt) {
                const chargedBy = b.receipt.charged_by || `Node ${b.receipt.leader_id}`;
                const correlationId = b.receipt.correlation_id ? b.receipt.correlation_id.substring(0, 8) + "..." : "--";
                
                metricsInfo = `
                    <div class="metric-pills">
                        <span class="metric-pill" title="Prosesor Pembayaran">Oleh: <strong>${chargedBy}</strong></span>
                        <span class="metric-pill" title="Correlation ID">Corr: <strong>${correlationId}</strong></span>
                    </div>
                `;
            } else {
                metricsInfo = `<span class="text-success font-semibold">Sukses</span>`;
            }
        } else {
            statusBadge = `<span class="badge badge-failed">FAILED</span>`;
            actionButton = `<span class="text-muted">--</span>`;
            metricsInfo = `<span class="color-danger">Gagal diproses</span>`;
        }

        // Format amount to Rupiah
        const formattedAmount = new Intl.NumberFormat('id-ID', {
            style: 'currency',
            currency: 'IDR',
            minimumFractionDigits: 0
        }).format(b.amount);

        return `
            <tr id="booking-row-${b.id}">
                <td class="code-text font-semibold">${b.id.substring(0, 8)}...</td>
                <td>${b.email}</td>
                <td><span class="code-text">${b.service_id}</span></td>
                <td class="font-semibold">${formattedAmount}</td>
                <td>${statusBadge}</td>
                <td>${metricsInfo}</td>
                <td class="text-right">${actionButton}</td>
            </tr>
        `;
    }).join("");
}

// --- EVENT HANDLERS ---

// Handle Booking Form Submit
async function handleBookingSubmit(e) {
    e.preventDefault();

    const email = document.getElementById("input-email").value;
    const service_id = document.getElementById("input-service").value;
    const amount = parseInt(document.getElementById("input-amount").value);

    const btnSubmit = document.getElementById("btn-submit-booking");
    const originalText = btnSubmit.innerHTML;
    
    // Set loading
    btnSubmit.disabled = true;
    btnSubmit.innerHTML = `<i class="fa-solid fa-circle-notch spinner"></i> Menyimpan...`;

    try {
        const response = await fetch("/bookings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, service_id, amount })
        });

        if (!response.ok) {
            const errBody = await response.json();
            throw new Error(errBody.error || "Gagal membuat booking");
        }

        const newBooking = await response.json();
        showToast(`Booking berhasil dibuat untuk ${newBooking.email}!`, "success");
        
        // Reset form
        bookingForm.reset();
        
        // Refresh bookings
        await fetchBookings();
    } catch (error) {
        showToast(error.message, "error");
    } finally {
        btnSubmit.disabled = false;
        btnSubmit.innerHTML = originalText;
    }
}

// Trigger payment for a booking
async function payBooking(bookingId) {
    const btnPay = document.getElementById(`btn-pay-${bookingId}`);
    if (!btnPay) return;

    const originalHTML = btnPay.innerHTML;
    btnPay.disabled = true;
    btnPay.innerHTML = `<i class="fa-solid fa-circle-notch spinner"></i>`;

    const correlationId = generateUUID();

    try {
        const response = await fetch(`/bookings/${bookingId}/pay`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-Correlation-Id": correlationId
            }
        });

        if (!response.ok) {
            const errBody = await response.json();
            throw new Error(errBody.error || "Gagal memproses pembayaran");
        }

        const resData = await response.json();
        
        const chargedBy = resData.booking?.receipt?.charged_by || "Node RPC";
        const latency = resData.metrics?.rpc_total_ms || 0;
        
        showToast(`Pembayaran Sukses! Diproses oleh: ${chargedBy} (${latency}ms)`, "success");
        
        // Immediately fetch data
        await fetchBookings();
        await fetchNodesStatus(); // updates states in case leader changes during RPC check
    } catch (error) {
        showToast(`Pembayaran Gagal: ${error.message}`, "error");
        // Immediately fetch data to update status to FAILED or sync if it was already processed
        await fetchBookings();
    }
}

// --- MODAL CONTROLS ---

function viewReceipt(booking) {
    if (!booking || !booking.receipt) return;
    
    const r = booking.receipt;
    
    // Format amount to Rupiah
    const formattedAmount = new Intl.NumberFormat('id-ID', {
        style: 'currency',
        currency: 'IDR',
        minimumFractionDigits: 0
    }).format(booking.amount);

    // Populate data
    document.getElementById("modal-amount").innerText = formattedAmount;
    document.getElementById("modal-booking-id").innerText = `Booking ID: ${booking.id}`;
    document.getElementById("modal-node").innerText = r.charged_by || `Node ${r.leader_id}`;
    document.getElementById("modal-leader").innerText = `payment-${r.leader_id} (ID: ${r.leader_id})`;
    document.getElementById("modal-correlation").innerText = r.correlation_id || "--";
    document.getElementById("modal-receipt-id").innerText = r.receipt_id || "--";
    
    // Convert epoch to readable date
    const dateStr = r.charged_at ? new Date(r.charged_at * 1000).toLocaleString("id-ID") : "--";
    document.getElementById("modal-time").innerText = dateStr;

    // Show modal
    receiptModal.classList.add("active");
}

function closeModal() {
    receiptModal.classList.remove("active");
}

// --- UTILITY FUNCTIONS ---

// Generates simple unique Correlation ID
function generateUUID() {
    return 'xxxx-4xxx-yxxx'.replace(/[xy]/g, function(c) {
        var r = Math.random() * 16 | 0, v = c == 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}

// Show Toast Alerts
function showToast(message, type = "info") {
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    
    let iconClass = "fa-solid fa-circle-info";
    if (type === "success") iconClass = "fa-solid fa-circle-check";
    if (type === "error") iconClass = "fa-solid fa-circle-exclamation";
    
    toast.innerHTML = `
        <i class="${iconClass}"></i>
        <div class="toast-message">${message}</div>
    `;
    
    toastContainer.appendChild(toast);
    
    // Auto-remove after 4 seconds
    setTimeout(() => {
        toast.style.animation = "toast-slide-in 0.3s cubic-bezier(0.16, 1, 0.3, 1) reverse forwards";
        setTimeout(() => {
            if (toastContainer.contains(toast)) {
                toastContainer.removeChild(toast);
            }
        }, 300);
    }, 4000);
}

// Copy Text Command to Clipboard
function copyText(elementId) {
    const codeElem = document.getElementById(elementId);
    if (!codeElem) return;
    
    const textToCopy = codeElem.innerText;
    
    navigator.clipboard.writeText(textToCopy)
        .then(() => {
            showToast("Perintah berhasil disalin ke papan klip!", "success");
        })
        .catch(err => {
            console.error("Gagal menyalin text: ", err);
            showToast("Gagal menyalin ke papan klip", "error");
        });
}
