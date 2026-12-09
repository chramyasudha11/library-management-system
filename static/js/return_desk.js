document.addEventListener("DOMContentLoaded", () => {
    const body = document.getElementById("returns-body"), alertBox = document.getElementById("returns-alert");
    const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    const show = (message, ok=false) => { alertBox.textContent=message; alertBox.className=`alert ${ok?"alert-success":"alert-danger"}`; };
    async function load() {
        const response=await fetch("/api/circulation/records?status=borrowed");
        const data=await response.json();
        if(!response.ok){body.innerHTML='<tr><td colspan="7">Unable to load active loans.</td></tr>';return;}
        const overdue=await fetch("/api/circulation/overdue");
        const overdueData=await overdue.json();
        const records=[...data.records.filter(r=>r.status!=="returned"),...(overdueData.records||[])];
        const unique=[...new Map(records.map(r=>[r.id,r])).values()];
        body.innerHTML=unique.length?unique.map(r=>`<tr data-id="${r.id}">
            <td>${esc(r.user_name)}<small class="d-block text-muted">${esc(r.user_email)}</small></td>
            <td>${esc(r.book_title)}<small class="d-block text-muted">${esc(r.book_isbn)}</small></td>
            <td>${esc(r.due_date)}</td><td>${esc(r.status)}</td>
            <td><select class="form-select form-select-sm return-condition"><option value="good">Good</option><option value="damaged">Damaged</option><option value="lost">Lost</option></select></td>
            <td><input class="form-control form-control-sm return-notes" maxlength="500" placeholder="Required for damage/loss"></td>
            <td><button class="btn btn-sm btn-success complete-return">Complete Return</button></td></tr>`).join(""):'<tr><td colspan="7" class="text-muted text-center">No active loans awaiting return.</td></tr>';
    }
    body.addEventListener("click",async event=>{
        const button=event.target.closest(".complete-return");if(!button)return;
        const row=button.closest("tr"), condition=row.querySelector(".return-condition").value, notes=row.querySelector(".return-notes").value;
        if(condition!=="good"&&!notes.trim())return show("Add a note explaining the damaged or lost item.");
        button.disabled=true;
        try{
            const response=await fetch(`/api/circulation/return/${row.dataset.id}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({condition,notes})});
            const data=await response.json();
            if(!response.ok){show(data.message||"Return failed.");button.disabled=false;return;}
            show(`Return recorded. Inventory action: ${data.assessment.inventory_action.replaceAll("_"," ")}.`,true);
            await load();
        }catch(error){show("Unable to complete return. Please try again.");button.disabled=false;}
    });
    document.getElementById("returns-refresh").addEventListener("click",load);
    load();
});
