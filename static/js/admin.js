document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("admin-alert");
    const usersBody = document.getElementById("admin-users-tbody");
    const roleFilter = document.getElementById("role-filter");
    const activeFilter = document.getElementById("active-filter");
    const createForm = document.getElementById("create-user-form");
    const refreshBtn = document.getElementById("admin-refresh-btn");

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

    usersBody.addEventListener("click", async (event) => {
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

    roleFilter.addEventListener("change", loadUsers);
    activeFilter.addEventListener("change", loadUsers);
    refreshBtn.addEventListener("click", () => Promise.all([loadUsers(), loadStats()]));

    Promise.all([loadUsers(), loadStats()]);
});
