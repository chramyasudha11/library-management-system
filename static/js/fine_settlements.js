document.addEventListener("DOMContentLoaded",()=>{
    const alertBox=document.getElementById("fine-alert"), outstanding=document.getElementById("outstanding-fines"), history=document.getElementById("fine-transactions");
    const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    const show=(m,ok=false)=>{alertBox.textContent=m;alertBox.className=`alert ${ok?"alert-success":"alert-danger"}`;};
    async function load(){
        const [a,b]=await Promise.all([fetch("/api/fine-settlements/outstanding"),fetch("/api/fine-settlements/history")]);
        const open=await a.json(), ledger=await b.json();
        if(!a.ok||!b.ok)return show("Could not load fine settlement records.");
        document.getElementById("fine-count").textContent=open.count;
        document.getElementById("fine-total").textContent=`₹${Number(open.outstanding_total).toFixed(2)}`;
        outstanding.innerHTML=open.fines.length?open.fines.map(f=>`<tr data-id="${f.id}"><td>${esc(f.member_name)}<small class="d-block text-muted">${esc(f.member_email)}</small></td><td>${esc(f.book_title)}</td><td>${f.days_overdue}</td><td>₹${Number(f.amount).toFixed(2)}</td><td><div class="d-flex gap-1"><select class="form-select form-select-sm settlement-method"><option value="cash">Cash</option><option value="upi">UPI</option><option value="card">Card</option><option value="online">Online</option></select><button class="btn btn-sm btn-success settle-payment">Pay</button><button class="btn btn-sm btn-outline-secondary settle-waiver">Waive</button></div></td></tr>`).join(""):'<tr><td colspan="5" class="text-muted text-center">No outstanding fines.</td></tr>';
        history.innerHTML=ledger.transactions.length?ledger.transactions.map(t=>`<tr><td>${esc(t.created_at)}</td><td>${esc(t.member_name)}</td><td>${esc(t.book_title)}</td><td>${esc(t.transaction_type)}</td><td>₹${Number(t.amount).toFixed(2)}</td><td>${esc(t.payment_method||"—")}</td><td>${esc(t.reference||t.notes||"—")}</td><td>${esc(t.staff_name||"Former staff")}</td></tr>`).join(""):'<tr><td colspan="8" class="text-muted text-center">No settlements recorded.</td></tr>';
    }
    outstanding.addEventListener("click",async event=>{
        const pay=event.target.closest(".settle-payment"), waive=event.target.closest(".settle-waiver");if(!pay&&!waive)return;
        const row=event.target.closest("tr"), id=row.dataset.id, action=pay?"payment":"waiver";
        const notes=window.prompt(action==="payment"?"Optional payment note or receipt details:":"Reason for waiving this fine:");
        if(notes===null)return;
        const reference=pay?window.prompt("Optional transaction/reference number:"):"";
        if(reference===null)return;
        const response=await fetch(`/api/fine-settlements/${id}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action,payment_method:row.querySelector(".settlement-method").value,notes,reference})});
        const data=await response.json();if(!response.ok)return show(data.message||"Settlement failed.");
        show(data.message,true);await load();
    });
    document.getElementById("fine-refresh").addEventListener("click",load);load();
});
