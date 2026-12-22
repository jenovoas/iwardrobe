from uuid import uuid4

from fastapi.testclient import TestClient
from app.main import app


def register_and_login_with_credentials(client: TestClient, prefix: str = "wardrobe"):
    email = f"{prefix}-{uuid4().hex}@example.com"
    password = "password123"

    register_response = client.post(
        "/users/",
        json={"email": email, "password": password, "full_name": "Wardrobe Tester"},
    )
    assert register_response.status_code == 200

    login_response = client.post(
        "/token",
        data={"username": email, "password": password},
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, email, password


def register_and_login(client: TestClient, prefix: str = "wardrobe"):
    headers, _, _ = register_and_login_with_credentials(client, prefix)
    return headers


def make_item(**overrides):
    item = {
        "name": "Camisa Oxford Blanca",
        "category": "Camisas",
        "image": "/images/clothing/shirt-white-oxford.png",
        "color": "Blanco",
        "size": "M",
        "brand": "Brooks Brothers",
        "last_worn": "2024-12-01",
    }
    item.update(overrides)
    return item


def create_item(client: TestClient, headers, **overrides):
    response = client.post("/wardrobe/items", json=make_item(**overrides), headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_wardrobe_requires_authentication():
    with TestClient(app) as client:
        assert client.get("/wardrobe/items").status_code == 401
        assert client.post("/wardrobe/items", json=make_item()).status_code == 401
        assert client.get("/wardrobe/outfit").status_code == 401
        assert client.put("/wardrobe/outfit", json={}).status_code == 401
        assert client.post("/wardrobe/seed", json={"items": []}).status_code == 401

        bad_headers = {"Authorization": "Bearer invalid-token"}
        assert client.get("/wardrobe/items", headers=bad_headers).status_code == 401


def test_register_login_and_wardrobe_item_crud():
    with TestClient(app) as client:
        headers = register_and_login(client, "crud")

        created = create_item(client, headers)
        item_id = created["id"]
        assert created["user_id"] > 0
        assert created["name"] == "Camisa Oxford Blanca"
        assert created["category"] == "Camisas"
        assert created["last_worn"] == "2024-12-01"

        list_response = client.get("/wardrobe/items", headers=headers)
        assert list_response.status_code == 200
        assert [item["id"] for item in list_response.json()] == [item_id]

        read_response = client.get(f"/wardrobe/items/{item_id}", headers=headers)
        assert read_response.status_code == 200
        assert read_response.json()["image"] == "/images/clothing/shirt-white-oxford.png"

        update_response = client.put(
            f"/wardrobe/items/{item_id}",
            json={"name": "Camisa Actualizada", "last_worn": "2025-01-15"},
            headers=headers,
        )
        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["name"] == "Camisa Actualizada"
        assert updated["last_worn"] == "2025-01-15"
        assert updated["brand"] == "Brooks Brothers"

        patch_response = client.patch(
            f"/wardrobe/items/{item_id}",
            json={"color": "Azul"},
            headers=headers,
        )
        assert patch_response.status_code == 200
        assert patch_response.json()["color"] == "Azul"

        invalid_response = client.post(
            "/wardrobe/items",
            json=make_item(category="NoExiste"),
            headers=headers,
        )
        assert invalid_response.status_code == 422

        delete_response = client.delete(f"/wardrobe/items/{item_id}", headers=headers)
        assert delete_response.status_code == 200

        assert client.get(f"/wardrobe/items/{item_id}", headers=headers).status_code == 404
        assert client.get("/wardrobe/items", headers=headers).json() == []


def test_outfit_persistence_removal_and_clearing():
    with TestClient(app) as client:
        headers, email, password = register_and_login_with_credentials(client, "outfit")

        empty_outfit = client.get("/wardrobe/outfit", headers=headers)
        assert empty_outfit.status_code == 200
        assert empty_outfit.json() == {
            "head": None,
            "top": None,
            "bottom": None,
            "feet": None,
            "accessories": None,
        }

        shirt = create_item(client, headers)
        coat = create_item(
            client,
            headers,
            name="Abrigo Negro",
            category="Abrigos",
            color="Negro",
            brand="Zara",
        )
        pants = create_item(
            client,
            headers,
            name="Pantalón Chino",
            category="Pantalones",
            color="Beige",
            brand="Uniqlo",
        )
        shoes = create_item(
            client,
            headers,
            name="Zapatillas Blancas",
            category="Zapatos",
            color="Blanco",
            brand="Nike",
        )
        cap = create_item(
            client,
            headers,
            name="Gorra Negra",
            category="Accesorios",
            color="Negro",
            brand="New Era",
        )
        watch = create_item(
            client,
            headers,
            name="Reloj Clásico",
            category="Accesorios",
            color="Plateado",
            brand="Casio",
        )

        save_response = client.put(
            "/wardrobe/outfit",
            json={
                "head": cap["id"],
                "top": shirt["id"],
                "bottom": pants["id"],
                "feet": shoes["id"],
                "accessories": watch["id"],
            },
            headers=headers,
        )
        assert save_response.status_code == 200, save_response.text
        saved = save_response.json()
        assert saved["head"]["id"] == cap["id"]
        assert saved["top"]["id"] == shirt["id"]
        assert saved["bottom"]["id"] == pants["id"]
        assert saved["feet"]["id"] == shoes["id"]
        assert saved["accessories"]["id"] == watch["id"]

        # A new login token must still read the persisted outfit
        relogin_response = client.post(
            "/token",
            data={"username": email, "password": password},
        )
        assert relogin_response.status_code == 200
        relogin_headers = {
            "Authorization": f"Bearer {relogin_response.json()['access_token']}"
        }

        persisted = client.get("/wardrobe/outfit", headers=relogin_headers)
        assert persisted.status_code == 200
        assert persisted.json()["top"]["name"] == "Camisa Oxford Blanca"
        assert persisted.json()["bottom"]["id"] == pants["id"]

        # Changing a slot and clearing another must persist
        update_response = client.put(
            "/wardrobe/outfit",
            json={
                "head": cap["id"],
                "top": coat["id"],
                "bottom": None,
                "feet": shoes["id"],
                "accessories": watch["id"],
            },
            headers=headers,
        )
        assert update_response.status_code == 200
        after_update = client.get("/wardrobe/outfit", headers=headers).json()
        assert after_update["top"]["id"] == coat["id"]
        assert after_update["bottom"] is None
        assert after_update["feet"]["id"] == shoes["id"]

        # Clearing the whole outfit must persist
        clear_response = client.put("/wardrobe/outfit", json={}, headers=headers)
        assert clear_response.status_code == 200
        cleared = client.get("/wardrobe/outfit", headers=headers).json()
        assert all(value is None for value in cleared.values())

        # Deleting an item referenced by an outfit also clears that slot
        client.put("/wardrobe/outfit", json={"top": shirt["id"]}, headers=headers)
        delete_response = client.delete(f"/wardrobe/items/{shirt['id']}", headers=headers)
        assert delete_response.status_code == 200
        after_delete = client.get("/wardrobe/outfit", headers=headers).json()
        assert after_delete["top"] is None

        # Changing category to one invalid for the slot clears the slot too
        client.put("/wardrobe/outfit", json={"top": coat["id"]}, headers=headers)
        change_category = client.put(
            f"/wardrobe/items/{coat['id']}",
            json={"category": "Pantalones"},
            headers=headers,
        )
        assert change_category.status_code == 200
        after_category_change = client.get("/wardrobe/outfit", headers=headers).json()
        assert after_category_change["top"] is None


def test_outfit_validation_for_slot_category_and_missing_items():
    with TestClient(app) as client:
        headers = register_and_login(client, "validation")
        pants = create_item(
            client,
            headers,
            name="Pantalón Negro",
            category="Pantalones",
            color="Negro",
            brand="Levi's",
        )

        wrong_slot = client.put(
            "/wardrobe/outfit",
            json={"top": pants["id"]},
            headers=headers,
        )
        assert wrong_slot.status_code == 400
        assert "not valid for slot" in wrong_slot.json()["detail"]

        missing_item = client.put(
            "/wardrobe/outfit",
            json={"top": 999999},
            headers=headers,
        )
        assert missing_item.status_code == 404

        invalid_slot = client.put(
            "/wardrobe/outfit",
            json={"unknown": pants["id"]},
            headers=headers,
        )
        assert invalid_slot.status_code == 422


def test_wardrobe_isolation_between_users():
    with TestClient(app) as client:
        headers_a = register_and_login(client, "user-a")
        headers_b = register_and_login(client, "user-b")

        item_a = create_item(client, headers_a)
        outfit_response = client.put(
            "/wardrobe/outfit",
            json={"top": item_a["id"]},
            headers=headers_a,
        )
        assert outfit_response.status_code == 200

        # User B sees an empty wardrobe and outfit
        assert client.get("/wardrobe/items", headers=headers_b).json() == []
        outfit_b = client.get("/wardrobe/outfit", headers=headers_b)
        assert outfit_b.status_code == 200
        assert all(value is None for value in outfit_b.json().values())

        # User B cannot read, update or delete User A's item
        assert client.get(f"/wardrobe/items/{item_a['id']}", headers=headers_b).status_code == 404
        assert (
            client.put(
                f"/wardrobe/items/{item_a['id']}",
                json={"name": "Hacked"},
                headers=headers_b,
            ).status_code
            == 404
        )
        assert client.delete(f"/wardrobe/items/{item_a['id']}", headers=headers_b).status_code == 404

        # User B cannot put User A's item in their outfit
        assert (
            client.put(
                "/wardrobe/outfit",
                json={"top": item_a["id"]},
                headers=headers_b,
            ).status_code
            == 404
        )

        # User A's data remains intact
        item_read = client.get(f"/wardrobe/items/{item_a['id']}", headers=headers_a)
        assert item_read.status_code == 200
        assert item_read.json()["name"] == item_a["name"]
        outfit_a = client.get("/wardrobe/outfit", headers=headers_a)
        assert outfit_a.status_code == 200
        assert outfit_a.json()["top"]["id"] == item_a["id"]


def test_seed_is_idempotent_once_per_user():
    with TestClient(app) as client:
        headers = register_and_login(client, "seed")

        seed_items = [
            make_item(),
            make_item(
                name="Pantalón Azul",
                category="Pantalones",
                color="Azul",
                brand="Levi's",
            ),
        ]
        first_seed = client.post(
            "/wardrobe/seed",
            json={"items": seed_items},
            headers=headers,
        )
        assert first_seed.status_code == 200
        first_items = first_seed.json()
        assert len(first_items) == 2

        second_seed = client.post(
            "/wardrobe/seed",
            json={
                "items": [
                    make_item(
                        name="Zapato Distinto",
                        category="Zapatos",
                        color="Negro",
                        brand="Adidas",
                    )
                ]
            },
            headers=headers,
        )
        assert second_seed.status_code == 200
        assert [item["id"] for item in second_seed.json()] == [
            item["id"] for item in first_items
        ]

        invalid_seed = client.post(
            "/wardrobe/seed",
            json={"items": [make_item(category="Invalida")]},
            headers=headers,
        )
        assert invalid_seed.status_code == 422

        # Deleting all items after the one-time seed must not re-seed on next call
        for item in first_items:
            assert client.delete(f"/wardrobe/items/{item['id']}", headers=headers).status_code == 200
        after_delete_seed = client.post(
            "/wardrobe/seed",
            json={"items": seed_items},
            headers=headers,
        )
        assert after_delete_seed.status_code == 200
        assert after_delete_seed.json() == []
