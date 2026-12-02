def test_health_publico(client):
    respuesta = client.get("/health/")
    assert respuesta.status_code == 200
    assert respuesta.content == b"ok"
