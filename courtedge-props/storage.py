from __future__ import annotations
import os, json, time, requests

class Store:
    def __init__(self):
        auth=json.loads(os.environ["HQ_FIELD_PROP_CARD_AUTH"])
        self.url=os.getenv("PROP_STORE_URL","https://yaspahedskhewkzhkxxl.supabase.co/functions/v1/courtedge-props-store")
        self.h={"apikey":auth["anon"],"Authorization":"Bearer "+auth["anon"],"x-field-card-key":auth["secret"],"Content-Type":"application/json"}
    def _get(self,table,params):
        for attempt in range(3):
            r=requests.get(self.url,headers=self.h,params={"table":table,**params},timeout=140)
            if r.status_code<500: r.raise_for_status(); return r.json()
            if attempt<2: time.sleep(2**attempt)
        r.raise_for_status()
    def _post(self,table,row):
        for attempt in range(3):
            r=requests.post(self.url,headers=self.h,params={"table":table},json=row,timeout=140)
            if r.status_code<500: r.raise_for_status(); return r.json()
            if attempt<2: time.sleep(2**attempt)
        r.raise_for_status()
    def slate(self,day):
        q=self._get("courtedge_prop_slates",{"slate_date":f"eq.{day}","select":"*","limit":1}); return q[0] if q else None
    def book_lines(self,day):
        rows=self._get("courtedge_prop_book_lines",{"slate_date":f"eq.{day}","select":"*","order":"recorded_at.asc"})
        return {r["pick_id"]:r for r in rows}
    def availability(self,day):
        rows=self._get("courtedge_prop_availability",{"slate_date":f"eq.{day}","select":"*","order":"checked_at.asc"})
        return {int(r["athlete_id"]):r for r in rows}
    def publish(self,day,payload):
        topic=f"courtedge:props:v1:daily:{day}"
        row={"topic":topic,"slate_date":day,"payload":payload,"source_health":payload["source_health"]}
        return self._post("courtedge_prop_slates",row)[0]
    def outcome(self,event): return self._post("courtedge_prop_outcomes",event)[0]
    def outcomes_batch(self,events): return self._post("courtedge_prop_outcomes",events) if events else []
    def outcomes(self,day): return self._get("courtedge_prop_outcomes",{"slate_date":f"eq.{day}","select":"*","order":"recorded_at.asc"})
