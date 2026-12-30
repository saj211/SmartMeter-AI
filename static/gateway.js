const done=async ok=>{
  const id=location.pathname.split('/').pop();
  const r=await fetch(`/api/payments/${encodeURIComponent(id)}/finish`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ok})});
  const j=await r.json();
  document.getElementById('res').textContent=!r.ok?j.detail:j.status==='paid'?'پرداخت ثبت شد. کد پیگیری: '+j.reference:'پرداخت انجام نشد.';
};
document.getElementById('ok').onclick=()=>done(true);
document.getElementById('no').onclick=()=>done(false);
