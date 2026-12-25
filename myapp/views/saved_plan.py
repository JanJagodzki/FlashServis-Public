from myapp import db
from myapp.models import ServiceSetPlan

def saved_plan(set_id, jobs):
    record = db.session.get(ServiceSetPlan, set_id)
    if not record:
        return None, {}
    plan = record.payload
    entries = [entry for day in plan["days"] for entry in day["stops"]]
    planned = [jid for entry in entries for jid in entry["job_ids"]]
    actual = [
        j.id for j in sorted(jobs, key=lambda j: (j.kp_order is None, j.kp_order or 0, j.id))
    ]
    if planned != actual:
        return None, {}
    return plan, {
        jid: dict(day=day["date"], arrival=stop["arrival"], departure=stop["departure"])
        for day in plan["days"]
        for stop in day["stops"]
        for jid in stop["job_ids"]
    }
