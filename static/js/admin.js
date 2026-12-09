document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("admin-alert");
    const usersBody = document.getElementById("admin-users-tbody");
    const roleFilter = document.getElementById("role-filter");
    const activeFilter = document.getElementById("active-filter");
    const reportsRefreshBtn = document.getElementById("reports-refresh-btn");
    const createForm = document.getElementById("create-user-form");
    const refreshBtn = document.getElementById("admin-refresh-btn");
    const activityPanel = document.getElementById("member-activity-panel");
    const activityBody = document.getElementById("member-activity-borrows");

    function showAlert(message, type = "success") {
        alertBox.className = `alert alert-${type}`;
        alertBox.textContent = message;
        alertBox.classList.remove("d-none");
    }

    async function loadStats() {
        const resp = await fetch("/api/admin/stats");
        if (!resp.ok) return;
        const data = await resp.json();
        document.getElementById("stat-users").textContent = data.users.total;
        document.getElementById("stat-books").textContent = data.books.total_titles;
        document.getElementById("stat-active").textContent = data.circulation.active_borrows;
        document.getElementById("stat-overdue").textContent = data.circulation.overdue_borrows;
    }

    async function loadUsers() {
        const role = roleFilter.value;
        const params = new URLSearchParams();
        if (role) params.set("role", role);
        if (activeFilter.value) params.set("active_only", activeFilter.value);
        const url = params.size ? `/api/admin/users?${params.toString()}` : "/api/admin/users";
        const resp = await fetch(url);
        if (!resp.ok) {
            usersBody.innerHTML = '<tr><td colspan="5" class="text-danger text-center">Failed to load users.</td></tr>';
            return;
        }
        const { users } = await resp.json();
        if (!users.length) {
            usersBody.innerHTML = '<tr><td colspan="5" class="text-muted text-center">No users found.</td></tr>';
            return;
        }
        usersBody.innerHTML = users
            .map(
                (u) => `
            <tr>
                <td>${escapeHtml(u.full_name)}</td>
                <td>${escapeHtml(u.email)}</td>
                <td><span class="badge text-bg-secondary">${escapeHtml(u.role)}</span></td>
                <td>${u.is_active ? '<span class="badge text-bg-success">Active</span>' : '<span class="badge text-bg-danger">Inactive</span>'}</td>
                <td>
                    <button class="btn btn-sm btn-outline-primary view-activity-btn me-1" data-id="${u.id}">Activity</button>
                    <button class="btn btn-sm btn-outline-secondary toggle-status-btn" data-id="${u.id}" data-active="${u.is_active}">
                        ${u.is_active ? "Deactivate" : "Activate"}
                    </button>
                </td>
            </tr>`
            )
            .join("");
    }

    function escapeHtml(str) {
        return String(str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    async function loadMemberActivity(userId) {
        activityPanel.classList.remove("d-none");
        activityBody.innerHTML = '<tr><td colspan="5" class="text-muted">Loading activity...</td></tr>';
        const resp = await fetch(`/api/admin/members/${userId}/activity`);
        const data = await resp.json();
        if (!resp.ok) {
            activityBody.innerHTML = `<tr><td colspan="5" class="text-danger">${escapeHtml(data.message || "Could not load activity.")}</td></tr>`;
            return;
        }
        document.getElementById("member-activity-title").textContent = data.member.full_name;
        document.getElementById("member-activity-email").textContent = data.member.email;
        document.getElementById("activity-borrows").textContent = data.borrowing.total;
        document.getElementById("activity-active").textContent = `${data.borrowing.active} / ${data.borrowing.overdue}`;
        document.getElementById("activity-reservations").textContent = `${data.reservations.active} / ${data.reservations.total}`;
        document.getElementById("activity-fines").textContent = `₹${Number(data.fines.unpaid_amount).toFixed(2)} (${data.fines.unpaid_count})`;
        document.getElementById("activity-unread").textContent = data.unread_notifications;
        activityBody.innerHTML = data.recent_borrows.length ? data.recent_borrows.map((record) => `
            <tr><td>${escapeHtml(record.book_title)}</td><td>${escapeHtml(record.borrowed_at)}</td><td>${escapeHtml(record.due_date)}</td><td>${escapeHtml(record.returned_at || "—")}</td><td>${escapeHtml(record.status)}</td></tr>`).join("") :
            '<tr><td colspan="5" class="text-muted">No borrowing history.</td></tr>';
        activityPanel.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    document.getElementById("close-member-activity").addEventListener("click", () => activityPanel.classList.add("d-none"));

    usersBody.addEventListener("click", async (event) => {
        const activityBtn = event.target.closest(".view-activity-btn");
        if (activityBtn) return loadMemberActivity(activityBtn.dataset.id);
        const btn = event.target.closest(".toggle-status-btn");
        if (!btn) return;
        const userId = btn.dataset.id;
        const currentActive = btn.dataset.active === "true";
        const resp = await fetch(`/api/admin/users/${userId}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ is_active: !currentActive }),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showAlert(data.message || "Update failed.", "danger");
            return;
        }
        showAlert(`Updated ${data.user.email}.`);
        await Promise.all([loadUsers(), loadStats()]);
    });

    createForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const payload = {
            full_name: document.getElementById("new-full-name").value,
            email: document.getElementById("new-email").value,
            password: document.getElementById("new-password").value,
            role: document.getElementById("new-role").value,
        };
        const resp = await fetch("/api/admin/users", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showAlert(data.message || "Could not create user.", "danger");
            return;
        }
        createForm.reset();
        showAlert(`Created ${data.user.role} account for ${data.user.email}.`);
        await Promise.all([loadUsers(), loadStats()]);
    });

    async function loadReports() {
            const [summaryResp, popularResp] = await Promise.all([
                fetch("/api/reports/summary"),
                fetch("/api/reports/popular-books?limit=8"),
            ]);
            if (!summaryResp.ok || !popularResp.ok) {
                document.getElementById("report-generated-at").textContent = "Report data is currently unavailable.";
                return;
            }
            const summary = await summaryResp.json();
            const popular = await popularResp.json();
            document.getElementById("report-generated-at").textContent = `Generated ${new Date(summary.generated_at).toLocaleString()}`;
            document.getElementById("report-total-copies").textContent = summary.catalog.total_copies;
            document.getElementById("report-available-copies").textContent = summary.catalog.available_copies;
            document.getElementById("report-active-borrows").textContent = summary.circulation.active_borrows;
            document.getElementById("report-overdue-borrows").textContent = summary.circulation.overdue_borrows;
            const popularBody = document.getElementById("popular-books-tbody");
            popularBody.innerHTML = popular.popular_books.length
                ? popular.popular_books.map((book) => `<tr><td>${escapeHtml(book.title)}<div class="text-muted small">${escapeHtml(book.author)}</div></td><td>${escapeHtml(book.category || "Uncategorized")}</td><td>${book.borrow_count}</td></tr>`).join("")
                : '<tr><td colspan="3" class="text-muted text-center">No borrowing activity yet.</td></tr>';
            const categoryList = document.getElementById("category-report-list");
            categoryList.innerHTML = summary.categories.length
                ? summary.categories.map((category) => `<div class="list-group-item d-flex justify-content-between align-items-center px-0"><span>${escapeHtml(category.category)}</span><span class="badge text-bg-light">${category.book_count} titles</span></div>`).join("")
                : '<p class="text-muted">No category data available.</p>';
        }

    roleFilter.addEventListener("change", loadUsers);
    activeFilter.addEventListener("change", loadUsers);
    refreshBtn.addEventListener("click", () => Promise.all([loadUsers(), loadStats(), loadReports()]));

    reportsRefreshBtn.addEventListener("click", loadReports);
    Promise.all([loadUsers(), loadStats(), loadReports()]);
});
