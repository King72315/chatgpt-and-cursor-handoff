const expectedHash='32dc4ba5f0818a7c87fcf233212c3d4de81a144f666c0834f01d4dce588383b7';
const enc=new TextEncoder();
const hex=(b:ArrayBuffer)=>[...new Uint8Array(b)].map(n=>n.toString(16).padStart(2,'0')).join('');
const allowed=new Set(['courtedge_prop_slates','courtedge_prop_slate_backups','courtedge_prop_outcomes','courtedge_prop_book_lines','courtedge_prop_adjustments','courtedge_prop_availability']);
const base=new URL('/rest/v1/',Deno.env.get('SUPABASE_URL'));
const service=Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!;
const dbHeaders={apikey:service,Authorization:'Bearer '+service};
const reply=(status:number,value:unknown)=>Response.json(value,{status,headers:{'Cache-Control':'private,no-store'}});
Deno.serve(async req=>{
  const token=req.headers.get('x-field-card-key')??'';
  if(token.length!==64||hex(await crypto.subtle.digest('SHA-256',enc.encode(token)))!==expectedHash)return reply(403,{error:'Forbidden'});
  const u=new URL(req.url),table=u.searchParams.get('table')||'';
  if(!allowed.has(table))return reply(400,{error:'Invalid table'});
  const target=new URL(table,base);
  for(const [k,v] of u.searchParams)if(k!=='table')target.searchParams.append(k,v);
  if(req.method==='GET'){
    const r=await fetch(target,{headers:dbHeaders,signal:AbortSignal.timeout(120000)});
    return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json','Cache-Control':'private,no-store'}});
  }
  if(req.method==='POST'){
    const body=await req.json();
    const r=await fetch(target,{method:'POST',headers:{...dbHeaders,'Content-Type':'application/json',Prefer:'return=representation'},body:JSON.stringify(body),signal:AbortSignal.timeout(120000)});
    return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json','Cache-Control':'private,no-store'}});
  }
  return reply(405,{error:'GET or POST required'});
});