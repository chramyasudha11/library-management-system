document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("lib-alert");
    const booksBody = document.getElementById("lib-books-tbody");
    const circBody = document.getElementById("circulation-tbody");
    const searchInput = document.getElementById("lib-book-search");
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

    circBody.addEventListener("click", async (e) => {
        const btn = e.target.closest(".return-btn");
        if (!btn) return;
        const resp = await fetch(`/api/circulation/return/${btn.dataset.id}`, { method: "POST" });
        const data = await resp.json();
        if (!resp.ok) return showAlert(data.message || "Return failed.", "danger");
        showAlert(`Returned "${data.record.book_title}".`);
        Promise.all([loadBooks(), loadCirculation()]);
    });

    circulationSearch.addEventListener("input", loadCirculation);
    circulationStatus.addEventListener("change", loadCirculation);
    searchInput.addEventListener("input", loadBooks);
    document.getElementById("lib-refresh-btn").addEventListener("click", () => Promise.all([loadBooks(), loadCirculation()]));

    Promise.all([loadBooks(), loadCirculation()]);
});
