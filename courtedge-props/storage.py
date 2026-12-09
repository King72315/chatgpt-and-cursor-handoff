from __future__ import annotations
import os, requests

class Store:
    def __init__(self):
        self.url=os.environ["SUPABASE_URL"].rstrip("/")+"/rest/v1"; self.key=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        self.h={"apikey":self.key,"Authorization":"Bearer "+self.key,"Content-Type":"application/json"}
    def _get(self,table,params):
        r=requests.get(f"{self.url}/{table}",headers=self.h,params=params,timeout=20); r.raise_for_status(); return r.json()
    def _post(self,table,row):
        h={**self.h,"Prefer":"return=representation"}; r=requests.post(f"{self.url}/{table}",headers=h,json=row,timeout=20); r.raise_for_status(); return r.json()
    def slate(self,day):
        q=self._get("courtedge_prop_slates",{"slate_date":f"eq.{day}","select":"*","limit":1}); return q[0] if q else None
    def publish(self,day,payload):
        topic=f"courtedge:props:v1:daily:{day}"
        row={"topic":topic,"slate_date":day,"payload":payload,"source_health":payload["source_health"]}
        created=self._post("courtedge_prop_slates",row)[0]
        self._post("courtedge_prop_slate_backups",{"slate_id":created["id"],"topic":topic,"payload":payload})
        return created
    def outcome(self,event): return self._post("courtedge_prop_outcomes",event)[0]
    def outcomes(self,day): return self._get("courtedge_prop_outcomes",{"slate_date":f"eq.{day}","select":"*","order":"recorded_at.asc"})
