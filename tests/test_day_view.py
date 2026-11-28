from .conftest import MONDAY


def test_day_view_lists_cleaners_and_their_customers(seeded):
    client = seeded.test_client()

    response = client.get(f"/?date={MONDAY.isoformat()}")

    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Maanantai 30.11.2026" in page
    assert "Aino Korhonen" in page
    assert "Perhe " in page


def test_empty_day_links_to_the_next_day_with_visits(seeded):
    client = seeded.test_client()

    response = client.get("/?date=2026-11-29")  # the Sunday before the schedule starts

    page = response.get_data(as_text=True)
    assert "Tälle päivälle ei ole käyntejä" in page
    assert "date=2026-11-30" in page


def test_malformed_date_is_a_400(client):
    response = client.get("/?date=30.11.2026")

    assert response.status_code == 400
