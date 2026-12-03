import os,json
from urllib.request import Request,urlopen
from urllib.error import HTTPError
def post(path,token,body):
    req=Request("http://127.0.0.1:5080"+path,data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    try:
        with urlopen(req,timeout=10) as r: return r.status,r.read()
    except HTTPError as e: return e.code,e.read()
employee=os.environ["LEAVE_EMPLOYEE_TOKEN"]
manager=os.environ["LEAVE_MANAGER_TOKEN"]
assert post("/leave","bad",{"days":2})[0]==401
assert post("/leave",employee,{"days":0})[0]==400
status,data=post("/leave",employee,{"days":2})
assert status==200
id=json.loads(data)["id"]
assert post("/leave",employee,{"days":19})[0]==409
assert post("/leave/"+id+"/decision",employee,{"approve":True})[0]==401
assert post("/leave/"+id+"/decision",manager,{"approve":True})[0]==200
assert post("/leave/"+id+"/decision",manager,{"approve":False})[0]==409
print("Employee HTTP smoke checks passed")
