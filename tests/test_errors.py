"""Errors: JSON for the API, a site page for everything else, and nothing
internal leaked to the visitor."""


def test_api_404_is_json(client):
    response = client.get("/api/no-such-endpoint")
    assert response.status_code == 404
    assert response.get_json() == {"error": "We could not find that page."}


def test_page_404_is_the_site_error_page(client):
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert b"Page not found" in response.data


def test_unknown_athlete_is_a_404_not_a_blank_page(client):
    assert client.get("/athlete-dashboard/999999").status_code == 404
    assert client.get("/athlete-dashboard/999999/result/4/100%20Meters").status_code == 404


def test_nothing_can_add_athletes_through_the_api(client):
    # The old POST /api/athletes wrote athletes and schools into Track.db
    # for anyone who asked.
    response = client.post("/api/athletes", json={"first_name": "A", "last_name": "B"})
    assert response.status_code == 405
    assert "error" in response.get_json()


def test_a_server_error_does_not_show_its_text(app, client, monkeypatch):
    from app.routes import api_routes

    def broken(*_args, **_kwargs):
        raise RuntimeError("secret internal detail at C:/path/Track.db")

    monkeypatch.setattr(api_routes, "_serve_precomputed", lambda *_a, **_k: None)
    monkeypatch.setattr(api_routes, "get_percentiles_report", broken)
    response = client.get("/api/percentiles?genders=Boys")
    assert response.status_code == 500
    assert "secret" not in response.get_data(as_text=True)
