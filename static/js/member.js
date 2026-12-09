document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("member-alert");
    const booksBody = document.getElementById("member-books-tbody");
    const reservationsBody = document.getElementById("member-reservations-tbody");
    const borrowsList = document.getElementById("member-borrows-list");
    const notifList = document.getElementById("member-notifications-list");
    const searchInput = document.getElementById("member-catalog-search");
    const unreadBadge = document.getElementById("member-unread-count");
    const unreadOnly = document.getElementById("unread-notifications-only");
    const categoryFilter = document.getElementById("member-category-filter");
    const sortFilter = document.getElementById("member-sort-filter");
    const availableOnly = document.getElementById("member-available-only");
    const catalogCount = document.getElementById("member-catalog-count");
    const catalogPrev = document.getElementById("member-catalog-prev");
    const catalogNext = document.getElementById("member-catalog-next");
    let catalogPage = 1;
    const catalogPageSize = 8;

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

    async function loadCategories() {
        const resp = await fetch("/api/books/categories");
        if (!resp.ok) return;
        const { categories } = await resp.json();
        categoryFilter.innerHTML = '<option value="">All categories</option>' +
            categories.map((category) => `<option value="${esc(category)}">${esc(category)}</option>`).join("");
    }

    async function loadCatalog() {
        const params = new URLSearchParams({ page: String(catalogPage), per_page: String(catalogPageSize) });
        if (searchInput.value.trim()) params.set("q", searchInput.value.trim());
        if (categoryFilter.value) params.set("category", categoryFilter.value);
        if (availableOnly.checked) params.set("available_only", "true");
        const [sortBy, sortOrder] = sortFilter.value.split(":");
        params.set("sort_by", sortBy);
        params.set("sort_order", sortOrder);
        const resp = await fetch(`/api/books?${params.toString()}`);
        if (!resp.ok) {
            booksBody.innerHTML = '<tr><td colspan="4" class="text-muted text-center">Catalog unavailable.</td></tr>';
            return;
        }
        const data = await resp.json();
        const { books } = data;
        catalogCount.textContent = `Showing ${books.length ? ((data.page - 1) * data.per_page + 1) : 0}–${Math.min(data.page * data.per_page, data.total)} of ${data.total} books`;
        catalogPrev.disabled = data.page <= 1;
        catalogNext.disabled = data.page >= data.pages;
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

    async function loadReservations() {
            const resp = await fetch("/api/reservations/my");
            if (!resp.ok) {
                reservationsBody.innerHTML = '<tr><td colspan="4" class="text-danger text-center">Reservations unavailable.</td></tr>';
                return;
            }
            const { reservations } = await resp.json();
            if (!reservations.length) {
                reservationsBody.innerHTML = '<tr><td colspan="4" class="text-muted text-center">You have no reservations.</td></tr>';
                return;
            }
            reservationsBody.innerHTML = reservations.map((r) => {
                const active = ["pending", "ready"].includes(r.status);
                const queue = r.queue_position ? `#${r.queue_position}` : "-";
                return `<tr>
                    <td>${esc(r.book_title)}</td>
                    <td><span class="badge text-bg-secondary">${esc(r.status)}</span></td>
                    <td>${esc(queue)}</td>
                    <td>${active ? `<button class="btn btn-sm btn-outline-danger cancel-reservation-btn" data-id="${r.id}">Cancel</button>` : '<span class="text-muted">—</span>'}</td>
                </tr>`;
            }).join("");
        }

    async function loadNotifications() {
        const url = unreadOnly.checked ? "/api/notifications?unread_only=true" : "/api/notifications";
        const resp = await fetch(url);
        if (!resp.ok) {
            notifList.textContent = "Notifications unavailable.";
            return;
        }
        const { notifications, unread_count: unreadCount = 0 } = await resp.json();
        unreadBadge.textContent = `${unreadCount} unread`;
        unreadBadge.classList.toggle("d-none", unreadCount === 0);
        if (!notifications.length) {
            notifList.textContent = "No notifications.";
            return;
        }
        notifList.innerHTML = notifications
            .map((n) => `
                <div class="border-bottom py-2 d-flex justify-content-between align-items-start gap-2 ${n.is_read ? "text-muted" : "fw-semibold"}">
                    <div><span>${esc(n.title)}:</span> ${esc(n.message)}</div>
                    ${n.is_read ? "" : `<button type="button" class="btn btn-sm btn-outline-secondary mark-read-btn" data-id="${n.id}">Mark read</button>`}
                </div>`)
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

    reservationsBody.addEventListener("click", async (event) => {
        const btn = event.target.closest(".cancel-reservation-btn");
        if (!btn) return;
        btn.disabled = true;
        const resp = await fetch(`/api/reservations/${btn.dataset.id}/cancel`, { method: "POST" });
        const data = await resp.json();
        if (!resp.ok) {
            btn.disabled = false;
            return showAlert(data.message || "Could not cancel reservation.", "danger");
        }
        showAlert("Reservation cancelled.");
        await loadReservations();
    });


    notifList.addEventListener("click", async (e) => {
        const btn = e.target.closest(".mark-read-btn");
        if (!btn) return;
        btn.disabled = true;
        const resp = await fetch(`/api/notifications/${Number(btn.dataset.id)}/read`, { method: "POST" });
        if (!resp.ok) {
            btn.disabled = false;
            showAlert("Could not update notification. Please try again.", "danger");
            return;
        }
        await loadNotifications();
    });

    document.getElementById("mark-all-read-btn").addEventListener("click", async () => {
        const resp = await fetch("/api/notifications/read-all", { method: "POST" });
        if (!resp.ok) {
            showAlert("Could not mark notifications as read.", "danger");
            return;
        }
        await loadNotifications();
    });

    document.getElementById("member-reservations-refresh").addEventListener("click", loadReservations);
    unreadOnly.addEventListener("change", loadNotifications);
    searchInput.addEventListener("input", () => { catalogPage = 1; loadCatalog(); });
    categoryFilter.addEventListener("change", () => { catalogPage = 1; loadCatalog(); });
    sortFilter.addEventListener("change", () => { catalogPage = 1; loadCatalog(); });
    availableOnly.addEventListener("change", () => { catalogPage = 1; loadCatalog(); });
    catalogPrev.addEventListener("click", () => { if (catalogPage > 1) { catalogPage--; loadCatalog(); } });
    catalogNext.addEventListener("click", () => { catalogPage++; loadCatalog(); });
    document.getElementById("member-refresh-btn").addEventListener("click", () => Promise.all([loadCatalog(), loadBorrows(), loadNotifications(), loadReservations()]));

    Promise.all([loadCategories(), loadCatalog(), loadBorrows(), loadNotifications(), loadReservations()]);
});
