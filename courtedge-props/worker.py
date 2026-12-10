from __future__ import annotations
import json, os, traceback
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from data_source import download, health
from app import build, grade
from storage import Store

CT=ZoneInfo("America/Chicago")

def main():
    now=datetime.now(CT); today=now.date(); report={"at":now.isoformat(),"props_enabled":os.getenv("PROPS_ENABLED","false")}
    try:
        # The official release assets overwrite in place; refresh before every hourly lifecycle run.
        download(os.getenv("DATA_DIR","/data"))
        report["source_health"]=health(os.getenv("DATA_DIR","/data"),today)
        report["build"]=build(today)
        graded=[]
        store=Store()
        for offset in range(3):
            day=today-timedelta(days=offset)
            if store.slate(str(day)):
                graded.append({"day":str(day),"result":grade(day)})
        report["grading"]=graded
        print("COURTEDGE_PROPS_RUN",json.dumps(report,default=str,separators=(",",":")))
    except Exception as exc:
        report["error"]=str(exc); report["trace"]=traceback.format_exc(limit=6)
        print("COURTEDGE_PROPS_FAILED",json.dumps(report,default=str,separators=(",",":")))
        raise

if __name__=="__main__": main()
