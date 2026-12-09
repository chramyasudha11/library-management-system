document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("inventory-alert");
    const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
    const show = (message, success = false) => { alertBox.textContent = message; alertBox.className = `alert ${success ? "alert-success" : "alert-danger"}`; };
    async function loadInventory() {
        const [summaryResponse, historyResponse] = await Promise.all([fetch("/api/inventory/summary"), fetch("/api/inventory/adjustments")]);
        const summary = await summaryResponse.json(), history = await historyResponse.json();
        if (!summaryResponse.ok || !historyResponse.ok) return show("Could not load inventory data.");
        document.getElementById("inventory-titles").textContent = summary.summary.titles;
        document.getElementById("inventory-copies").textContent = summary.summary.copies;
        document.getElementById("inventory-available").textContent = summary.summary.available;
        const select = document.getElementById("inventory-book"), selected = select.value;
        select.innerHTML = '<option value="">Select a book</option>' + summary.books.map((b) => `<option value="${b.id}">${esc(b.title)} — ${esc(b.isbn)}</option>`).join("");
        select.value = selected;
        document.getElementById("inventory-books").innerHTML = summary.books.length ? summary.books.map((b) => `<tr><td>${esc(b.title)}</td><td>${esc(b.isbn)}</td><td>${b.total_copies}</td><td>${b.available_copies}</td><td>${b.checked_out}</td><td>${b.lifetime_restocked}</td><td>${b.lifetime_written_off}</td></tr>`).join("") : '<tr><td colspan="7">No books in catalog.</td></tr>';
        document.getElementById("inventory-history").innerHTML = history.adjustments.length ? history.adjustments.map((a) => `<tr><td>${esc(a.created_at)}</td><td>${esc(a.book_title)}</td><td>${esc(a.adjustment_type)}</td><td>${a.quantity}</td><td>${a.previous_total} → ${a.new_total}</td><td>${esc(a.reason)}</td><td>${esc(a.actor_name || "Former staff")}</td></tr>`).join("") : '<tr><td colspan="7">No adjustments recorded.</td></tr>';
    }
    document.getElementById("inventory-adjustment-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const payload = {
            book_id: Number(document.getElementById("inventory-book").value),
            adjustment_type: document.getElementById("inventory-type").value,
            quantity: Number(document.getElementById("inventory-quantity").value),
            reason: document.getElementById("inventory-reason").value
        };
        const response = await fetch("/api/inventory/adjustments", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
        const data = await response.json();
        if (!response.ok) return show(data.message || "Inventory adjustment failed.");
        show("Stock adjustment saved and added to the audit history.", true);
        event.target.reset();
        await loadInventory();
    });
    document.getElementById("inventory-refresh").addEventListener("click", loadInventory);
    loadInventory();
});
