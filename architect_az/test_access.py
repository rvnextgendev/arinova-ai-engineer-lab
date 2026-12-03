import pytest
from fastapi import HTTPException
from architect_az import access
def test_owner():
    token=access.principal.set({"sub":"alice","roles":["developer"]})
    try:
        access.check({"owner":"alice"})
        with pytest.raises(HTTPException): access.check({"owner":"bob"})
    finally: access.principal.reset(token)
def test_roles():
    p={"roles":["developer"]}
    assert access.permit(p,"POST","/runs")
    assert not access.permit(p,"POST","/runs/x/approve")
    assert not access.permit(p,"POST","/runs/x/deliver")
