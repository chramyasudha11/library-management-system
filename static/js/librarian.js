document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("lib-alert");
    const booksBody = document.getElementById("lib-books-tbody");
    const circBody = document.getElementById("circulation-tbody");
    const searchInput = document.getElementById("lib-book-search");
    const categoriesBody = document.getElementById("staff-categories-tbody");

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
        const resp = await fetch("/api/categories");
        if (!resp.ok) {
            categoriesBody.innerHTML = '<tr><td colspan="4" class="text-danger text-center">Categories unavailable.</td></tr>';
            return;
        }
        const { categories } = await resp.json();
        categoriesBody.innerHTML = categories.length ? categories.map((c) => `
            <tr>
                <td><strong>${esc(c.name)}</strong></td>
                <td>${esc(c.description || "—")}</td>
                <td>${c.book_count}</td>
                <td><button class="btn btn-sm btn-outline-primary edit-category-btn me-1" data-id="${c.id}" data-name="${esc(c.name)}" data-description="${esc(c.description || "")}">Edit</button>
                <button class="btn btn-sm btn-outline-danger delete-category-btn" data-id="${c.id}" data-name="${esc(c.name)}">Delete</button></td>
            </tr>`).join("") : '<tr><td colspan="4" class="text-muted text-center">No categories created.</td></tr>';
    }

    async function loadBooks() {
        const q = searchInput.value.trim();
        const resp = await fetch(q ? `/api/books?q=${encodeURIComponent(q)}` : "/api/books");
        if (!resp.ok) {
            booksBody.innerHTML = '<tr><td colspan="5" class="text-muted text-center">Catalog API unavailable.</td></tr>';
            return;
        }
        const { books } = await resp.json();
        if (!books.length) {
            booksBody.innerHTML = '<tr><td colspan="5" class="text-muted text-center">No matching books.</td></tr>';
            return;
        }
        booksBody.innerHTML = books
            .map(
                (b) => `
            <tr>
                <td>${b.id}</td>
                <td>${esc(b.title)}</td>
                <td>${esc(b.author)}</td>
                <td>${esc(b.category || "-")}</td>
                <td>${b.available_copies} / ${b.total_copies}</td>
            </tr>`
            )
            .join("");
    }

    async function loadCirculation() {
        const resp = await fetch("/api/circulation/records");
        if (!resp.ok) {
            circBody.innerHTML = '<tr><td colspan="6" class="text-muted text-center">Circulation API unavailable.</td></tr>';
            return;
        }
        const { records } = await resp.json();
        const active = records.filter((r) => r.status !== "returned");
        if (!active.length) {
            circBody.innerHTML = '<tr><td colspan="6" class="text-muted text-center">No active borrows.</td></tr>';
            return;
        }
        circBody.innerHTML = active
            .map(
                (r) => `
            <tr>
                <td>${r.id}</td>
                <td>${esc(r.user_name)}</td>
                <td>${esc(r.book_title)}</td>
                <td>${esc(r.due_date)}</td>
                <td><span class="badge text-bg-${r.status === "overdue" ? "danger" : "primary"}">${esc(r.status)}</span></td>
                <td><button class="btn btn-sm btn-outline-success return-btn" data-id="${r.id}">Return</button></td>
            </tr>`
            )
            .join("");
    }

    document.getElementById("category-create-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const resp = await fetch("/api/categories", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: document.getElementById("category-name").value, description: document.getElementById("category-description").value }),
        });
        const data = await resp.json();
        if (!resp.ok) return showAlert(data.message || "Could not create category.", "danger");
        event.target.reset();
        showAlert("Category created.");
        await Promise.all([loadCategories(), loadBooks()]);
    });

    categoriesBody.addEventListener("click", async (event) => {
        const edit = event.target.closest(".edit-category-btn");
        const remove = event.target.closest(".delete-category-btn");
        if (!edit && !remove) return;
        if (edit) {
            const name = window.prompt("Category name:", edit.dataset.name);
            if (name === null) return;
            const description = window.prompt("Category description:", edit.dataset.description);
            if (description === null) return;
            const resp = await fetch(`/api/categories/${edit.dataset.id}`, {
                method: "PUT", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ name, description }),
            });
            const data = await resp.json();
            if (!resp.ok) return showAlert(data.message || "Could not update category.", "danger");
            showAlert("Category updated.");
        } else {
            if (!window.confirm(`Delete category "${remove.dataset.name}"? Books will remain uncategorized.`)) return;
            const resp = await fetch(`/api/categories/${remove.dataset.id}`, { method: "DELETE" });
            const data = await resp.json();
            if (!resp.ok) return showAlert(data.message || "Could not delete category.", "danger");
            showAlert("Category deleted.");
        }
        await Promise.all([loadCategories(), loadBooks()]);
    });

    document.getElementById("add-book-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const yearRaw = document.getElementById("book-year").value;
        const payload = {
            title: document.getElementById("book-title").value,
            author: document.getElementById("book-author").value,
            isbn: document.getElementById("book-isbn").value || null,
            category: document.getElementById("book-category").value || null,
            published_year: yearRaw ? Number(yearRaw) : null,
            total_copies: Number(document.getElementById("book-copies").value || 1),
        };
        const resp = await fetch("/api/books", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) return showAlert(data.message || "Failed to add book.", "danger");
        e.target.reset();
        showAlert(`Added "${data.book.title}".`);
        loadBooks();
    });

    document.getElementById("issue-book-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const payload = {
            user_id: Number(document.getElementById("issue-user-id").value),
            book_id: Number(document.getElementById("issue-book-id").value),
            loan_days: Number(document.getElementById("issue-days").value || 14),
        };
        const resp = await fetch("/api/circulation/issue", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) return showAlert(data.message || "Failed to issue book.", "danger");
        e.target.reset();
        showAlert(`Issued "${data.record.book_title}" to ${data.record.user_name}.`);
        Promise.all([loadBooks(), loadCirculation(), loadCategories()]);
    });

    circBody.addEventListener("click", async (e) => {
        const btn = e.target.closest(".return-btn");
        if (!btn) return;
        const resp = await fetch(`/api/circulation/return/${btn.dataset.id}`, { method: "POST" });
        const data = await resp.json();
        if (!resp.ok) return showAlert(data.message || "Return failed.", "danger");
        showAlert(`Returned "${data.record.book_title}".`);
        Promise.all([loadBooks(), loadCirculation(), loadCategories()]);
    });

    searchInput.addEventListener("input", loadBooks);
    document.getElementById("lib-refresh-btn").addEventListener("click", () => Promise.all([loadBooks(), loadCirculation(), loadCategories()]));

    Promise.all([loadBooks(), loadCirculation()]);
});
