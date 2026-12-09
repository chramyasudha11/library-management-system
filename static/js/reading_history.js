document.addEventListener("DOMContentLoaded", () => {
    let page = 1;
    const body = document.getElementById("reading-history-body");
    const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    function params(includePage = true) {
        const p = new URLSearchParams();
        if (includePage) { p.set("page", page); p.set("per_page", 10); }
        for (const [key, id] of [["q","history-search"],["status","history-status"],["from","history-from"],["to","history-to"]]) {
            const value = document.getElementById(id).value.trim(); if (value) p.set(key, value);
        }
        return p;
    }
    async function load() {
        const query = params();
        const exportLink = document.getElementById("reading-export");
        exportLink.href = "/api/member/reading-history/export?" + params(false).toString();
        const response = await fetch("/api/member/reading-history?" + query.toString());
        const data = await response.json();
        if (!response.ok) { body.innerHTML = `<tr><td colspan="7">${esc(data.message || "Unable to load history.")}</td></tr>`; return; }
        for (const [key,id] of [["total","history-total"],["active","history-active"],["overdue","history-overdue"],["returned","history-returned"]]) document.getElementById(id).textContent = data.summary[key];
        body.innerHTML = data.records.length ? data.records.map(r => `<tr><td>${esc(r.book_title)}</td><td>${esc(r.author)}</td><td>${esc(r.borrowed_at)}</td><td>${esc(r.due_date)}</td><td>${esc(r.returned_at || "—")}</td><td>${esc(r.status)}</td><td>${r.days_overdue}</td></tr>`).join("") : '<tr><td colspan="7" class="text-muted text-center">No matching reading history.</td></tr>';
        document.getElementById("history-page-label").textContent = `Page ${data.page} of ${data.pages} · ${data.total} matching records`;
        document.getElementById("history-prev").disabled = data.page <= 1;
        document.getElementById("history-next").disabled = data.page >= data.pages;
    }
    document.getElementById("history-filter-form").addEventListener("submit", event => { event.preventDefault(); page = 1; load(); });
    document.getElementById("history-prev").addEventListener("click", () => { if (page > 1) { page--; load(); } });
    document.getElementById("history-next").addEventListener("click", () => { page++; load(); });
    load();
});
