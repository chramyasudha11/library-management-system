document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("lib-alert");
    const booksBody = document.getElementById("lib-books-tbody");
    const circBody = document.getElementById("circulation-tbody");
    const searchInput = document.getElementById("lib-book-search");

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
        Promise.all([loadBooks(), loadCirculation()]);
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
        Promise.all([loadBooks(), loadCirculation()]);
    });

    searchInput.addEventListener("input", loadBooks);
    document.getElementById("lib-refresh-btn").addEventListener("click", () => Promise.all([loadBooks(), loadCirculation()]));

    Promise.all([loadBooks(), loadCirculation()]);
});
