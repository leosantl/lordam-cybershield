def test_heartbeat_registers_agent_status(client_tenant_a):
    resp = client_tenant_a.post("/v1/health/heartbeat", json={"agent_name": "collector-1", "version": "1.0.0"})
    assert resp.status_code == 201
    assert resp.json()["status"] == "OK"
