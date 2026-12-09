from guards import confidence_vs_line, edge_for, evaluate, validate_line

TIP="2026-12-09T00:00:00Z"
LINE={"line":7.5,"book":"underdog","recorded_at":"2026-12-08T22:30:00Z"}
AVAIL={"status":"ACTIVE","checked_at":"2026-12-08T23:10:00Z"}

def test_real_line_required():
    assert validate_line(None,TIP)==(False,["NO_REAL_LINE"])
    assert not validate_line({"line":9.5,"book":"BETBRAIN_FROZEN","recorded_at":"2026-12-08T22:00:00Z"},TIP)[0]

def test_real_line_evaluation():
    result=evaluate("rebounds",10.0,LINE,AVAIL,TIP,2.0,"2026-12-08T23:30:00Z")
    assert result["publishable"]
    assert result["side"]=="OVER"
    assert edge_for("OVER",10,7.5)==2.5
    assert confidence_vs_line("rebounds","OVER",10,7.5,2.0)>.55

def test_after_lock_rejected():
    result=evaluate("rebounds",10.0,LINE,AVAIL,"2026-12-08T22:40:00Z",2.0,"2026-12-08T22:30:00Z")
    assert not result["publishable"]
    assert "AFTER_LOCK" in result["reasons"]
