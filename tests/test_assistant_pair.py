"""Start the actual two servers without a GUI, real credentials or external traffic."""
import httpx

from tools.assistant_pair import start_pair, stop_pair


def test_isolated_services_no_paid_probe(tmp_path):
    services = start_pair("demo.trycloudflare.com", tmp_path, scratch=True)
    try:
        with httpx.Client(trust_env=False, timeout=8) as client:
            urls = {}
            for role, (process, pipe) in services.items():
                assert pipe.poll(25) and process.is_alive()
                event, port = pipe.recv()
                assert event == "ready"
                urls[role] = f"http://127.0.0.1:{port}/api/status"
                status = client.get(urls[role]).json()
                assert status["assistant"] == role and not status["teacher_model"]
                assert status["durable"] == (role == "personal")
                pipe.send_bytes(b"synthetic-placeholder")
                assert pipe.poll(5) and pipe.recv() == ("active", True)
                status = client.get(urls[role]).json()
                assert status["teacher_model"] and not status["teacher_verified"]
                assert status["guest_remaining"] == (20 if role == "guest" else None)
            services["guest"][1].send_bytes(b"pause")
            assert services["guest"][1].poll(5) and services["guest"][1].recv() == ("active", False)
            assert client.get(urls["personal"]).json()["teacher_model"]
            assert not client.get(urls["guest"]).json()["teacher_model"]
    finally:
        stop_pair(services)
    assert all(p.exitcode == 0 for p, _ in services.values())
