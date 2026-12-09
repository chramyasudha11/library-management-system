document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("lib-alert");
    const booksBody = document.getElementById("lib-books-tbody");
    const circBody = document.getElementById("circulation-tbody");
    const searchInput = document.getElementById("lib-book-search");
    const categoriesBody = document.getElementById("staff-categories-tbody");
    const finesBody = document.getElementById("staff-fines-tbody");
    const fineFilter = document.getElementById("fine-status-filter");
    const fineSummary = document.getElementById("fine-summary");
    const circulationSearch = document.getElementById("circulation-search");
    const circulationStatus = document.getElementById("circulation-status-filter");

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

    async function loadFines() {
        const status = fineFilter.value;
        const url = status ? `/api/fines?status=${encodeURIComponent(status)}` : "/api/fines";
        const resp = await fetch(url);
        if (!resp.ok) {
            finesBody.innerHTML = '<tr><td colspan="6" class="text-danger text-center">Fine records unavailable.</td></tr>';
            fineSummary.textContent = "";
            return;
        }
        const { fines } = await resp.json();
        const outstanding = fines.filter((fine) => fine.status === "unpaid")
            .reduce((sum, fine) => sum + Number(fine.amount || 0), 0);
        fineSummary.textContent = `${fines.length} record(s) · Outstanding in this view: ₹${outstanding.toFixed(2)}`;
        if (!fines.length) {
            finesBody.innerHTML = '<tr><td colspan="6" class="text-muted text-center">No fines match this status.</td></tr>';
            return;
        }
        finesBody.innerHTML = fines.map((fine) => {
            const open = fine.status === "unpaid";
            return `<tr>
                <td>${esc(fine.user_name || fine.user_email || "Member")}</td>
                <td>${esc(fine.book_title || "—")}</td>
                <td>${fine.days_overdue}</td>
                <td>₹${Number(fine.amount).toFixed(2)}</td>
                <td><span class="badge text-bg-secondary">${esc(fine.status)}</span></td>
                <td>${open ? `<button class="btn btn-sm btn-outline-success fine-action-btn me-1" data-action="pay" data-id="${fine.id}">Paid</button><button class="btn btn-sm btn-outline-warning fine-action-btn" data-action="waive" data-id="${fine.id}">Waive</button>` : '<span class="text-muted">Resolved</span>'}</td>
            </tr>`;
        }).join("");
    }

    async function loadCirculation() {
        const params = new URLSearchParams();
        if (circulationSearch.value.trim()) params.set("q", circulationSearch.value.trim());
        if (circulationStatus.value) params.set("status", circulationStatus.value);
        const resp = await fetch(`/api/circulation/records${params.size ? `?${params.toString()}` : ""}`);
        if (!resp.ok) {
            circBody.innerHTML = '<tr><td colspan="6" class="text-muted text-center">Circulation API unavailable.</td></tr>';
            return;
        }
        const { records } = await resp.json();
        const active = records;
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

    document.getElementById("book-import-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const file = document.getElementById("book-import-file").files[0];
        if (!file) return;
        const results = document.getElementById("book-import-results");
        const formData = new FormData();
        formData.append("file", file);
        const resp = await fetch("/api/books/import", { method: "POST", body: formData });
        const data = await resp.json();
        if (!resp.ok) {
            results.textContent = data.message || "CSV import failed.";
            results.className = "small mt-3 text-danger";
            return;
        }
        results.className = "small mt-3";
        results.textContent = `Imported ${data.imported_count} book(s); ${data.error_count} row(s) need attention.`;
        if (data.errors.length) {
            const details = document.createElement("ul");
            data.errors.forEach((item) => {
                const li = document.createElement("li");
                li.textContent = `Row ${item.row}: ${item.error}`;
                details.appendChild(li);
            });
            results.appendChild(details);
        }
        await Promise.all([loadBooks(), loadCategories()]);
    });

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
        Promise.all([loadBooks(), loadCirculation(), loadFines()]);
    });

    document.getElementById("generate-reminders-btn").addEventListener("click", async (event) => {
        const button = event.currentTarget;
        const summary = document.getElementById("reminder-run-summary");
        button.disabled = true;
        summary.textContent = "Generating member reminders...";
        try {
            const resp = await fetch("/api/notifications/generate-reminders", {
                method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}),
            });
            const data = await resp.json();
            if (!resp.ok) {
                summary.textContent = data.message || "Reminder generation failed.";
                summary.className = "small mt-3 text-danger";
                return;
            }
            summary.className = "small mt-3 text-success";
            summary.textContent = `Reminder generation completed. ${data.created} notification(s) created.`;
        } finally {
            button.disabled = false;
        }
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

    finesBody.addEventListener("click", async (event) => {
        const btn = event.target.closest(".fine-action-btn");
        if (!btn) return;
        const action = btn.dataset.action;
        const notes = window.prompt(action === "pay" ? "Optional payment note:" : "Reason for waiving this fine:");
        if (notes === null) return;
        btn.disabled = true;
        const resp = await fetch(`/api/fines/${btn.dataset.id}/${action}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ notes }),
        });
        const data = await resp.json();
        if (!resp.ok) {
            btn.disabled = false;
            return showAlert(data.message || "Fine update failed.", "danger");
        }
        showAlert(action === "pay" ? "Fine marked as paid." : "Fine waived.");
        await loadFines();
    });

    fineFilter.addEventListener("change", loadFines);
    document.getElementById("fine-refresh-btn").addEventListener("click", loadFines);
    circulationSearch.addEventListener("input", loadCirculation);
    circulationStatus.addEventListener("change", loadCirculation);
    searchInput.addEventListener("input", loadBooks);
    document.getElementById("lib-refresh-btn").addEventListener("click", () => Promise.all([loadBooks(), loadCirculation(), loadFines()]));

    Promise.all([loadBooks(), loadCirculation(), loadCategories()]);
});
