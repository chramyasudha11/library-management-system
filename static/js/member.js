document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("member-alert");
    const booksBody = document.getElementById("member-books-tbody");
    const borrowsList = document.getElementById("member-borrows-list");
    const notifList = document.getElementById("member-notifications-list");
    const searchInput = document.getElementById("member-catalog-search");
    const unreadOnly = document.getElementById("unread-notifications-only");

    function showAlert(msg, type = "success") {
        alertBox.className = `alert alert-${type}`;
        alertBox.textContent = msg;
        alertBox.classList.remove("d-none");
    }

    function esc(s) {
        return String(s ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    async function loadCatalog() {
        const q = searchInput.value.trim();
        const resp = await fetch(q ? `/api/books?q=${encodeURIComponent(q)}` : "/api/books");
        if (!resp.ok) {
            booksBody.innerHTML = '<tr><td colspan="4" class="text-muted text-center">Catalog unavailable.</td></tr>';
            return;
        }
        const { books } = await resp.json();
        if (!books.length) {
            booksBody.innerHTML = '<tr><td colspan="4" class="text-muted text-center">No books found.</td></tr>';
            return;
        }
        booksBody.innerHTML = books
            .map(
                (b) => `
            <tr>
                <td>${esc(b.title)}</td>
                <td>${esc(b.author)}</td>
                <td>${b.available_copies} / ${b.total_copies}</td>
                <td><button class="btn btn-sm btn-outline-primary reserve-btn" data-id="${b.id}">Reserve</button></td>
            </tr>`
            )
            .join("");
    }

    async function loadBorrows() {
        const resp = await fetch("/api/circulation/my-borrows");
        if (!resp.ok) {
            borrowsList.textContent = "Borrow history unavailable.";
            return;
        }
        const { records } = await resp.json();
        if (!records.length) {
            borrowsList.textContent = "You have no borrow records.";
            return;
        }
        borrowsList.innerHTML = records
            .map((r) => `<div class="border-bottom py-2"><strong>${esc(r.book_title)}</strong> &middot; Due ${esc(r.due_date)} (${esc(r.status)})</div>`)
            .join("");
    }

    async function loadNotifications() {
        const url = unreadOnly.checked ? "/api/notifications?unread_only=true" : "/api/notifications";
        const resp = await fetch(url);
        if (!resp.ok) {
            notifList.textContent = "Notifications unavailable.";
            return;
        }
        const { notifications } = await resp.json();
        if (!notifications.length) {
            notifList.textContent = "No notifications.";
            return;
        }
        notifList.innerHTML = notifications
            .map((n) => `<div class="border-bottom py-2 ${n.is_read ? "text-muted" : "fw-semibold"}">${esc(n.title)}: ${esc(n.message)}</div>`)
            .join("");
    }

    booksBody.addEventListener("click", async (e) => {
        const btn = e.target.closest(".reserve-btn");
        if (!btn) return;
        const resp = await fetch("/api/reservations", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ book_id: Number(btn.dataset.id) }),
        });
        const data = await resp.json();
        if (!resp.ok) return showAlert(data.message || "Reservation failed.", "danger");
        showAlert(`Reservation created (${data.reservation.status}).`);
    });

    document.getElementById("mark-all-read-btn").addEventListener("click", async () => {
        await fetch("/api/notifications/read-all", { method: "POST" });
        loadNotifications();
    });

    unreadOnly.addEventListener("change", loadNotifications);
    searchInput.addEventListener("input", loadCatalog);
    document.getElementById("member-refresh-btn").addEventListener("click", () => Promise.all([loadCatalog(), loadBorrows(), loadNotifications()]));

    Promise.all([loadCatalog(), loadBorrows(), loadNotifications()]);
});
