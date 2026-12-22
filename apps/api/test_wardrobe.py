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

        outfits_after_save = client.get("/wardrobe/outfits", headers=relogin_headers)
        assert outfits_after_save.status_code == 200
        saved_outfits = outfits_after_save.json()
        assert len(saved_outfits) == 1
        assert saved_outfits[0]["is_active"] is True
        assert saved_outfits[0]["top"]["id"] == shirt["id"]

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
        cleared_outfits = client.get("/wardrobe/outfits", headers=headers).json()
        assert len(cleared_outfits) == 1
        assert all(cleared_outfits[0][slot] is None for slot in ("head", "top", "bottom", "feet", "accessories"))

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


def test_outfit_crud_and_active_selection():
    with TestClient(app) as client:
        headers = register_and_login(client, "outfit-crud")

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

        assert client.get("/wardrobe/outfits", headers=headers).json() == []

        casual_response = client.post(
            "/wardrobe/outfits",
            json={"name": "Casual", "top": shirt["id"], "bottom": pants["id"]},
            headers=headers,
        )
        assert casual_response.status_code == 200, casual_response.text
        casual = casual_response.json()
        assert casual["id"] > 0
        assert casual["name"] == "Casual"
        assert casual["is_active"] is True
        assert casual["top"]["id"] == shirt["id"]
        assert casual["bottom"]["id"] == pants["id"]
        assert casual["head"] is None

        # First outfit becomes active through the legacy active endpoint too
        active = client.get("/wardrobe/outfit", headers=headers).json()
        assert active["top"]["id"] == shirt["id"]
        assert active["bottom"]["id"] == pants["id"]

        formal_response = client.post(
            "/wardrobe/outfits",
            json={
                "name": "Formal",
                "top": coat["id"],
                "bottom": pants["id"],
                "feet": shoes["id"],
            },
            headers=headers,
        )
        assert formal_response.status_code == 200
        formal = formal_response.json()
        assert formal["is_active"] is False

        listed = client.get("/wardrobe/outfits", headers=headers).json()
        assert [(item["id"], item["is_active"]) for item in listed] == [
            (casual["id"], True),
            (formal["id"], False),
        ]

        detail = client.get(f"/wardrobe/outfits/{formal['id']}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["feet"]["id"] == shoes["id"]

        activate = client.post(
            f"/wardrobe/outfits/{formal['id']}/activate",
            headers=headers,
        )
        assert activate.status_code == 200
        assert activate.json()["is_active"] is True
        active_after_switch = client.get("/wardrobe/outfit", headers=headers).json()
        assert active_after_switch["top"]["id"] == coat["id"]
        assert active_after_switch["feet"]["id"] == shoes["id"]

        listed_after_switch = client.get("/wardrobe/outfits", headers=headers).json()
        assert [(item["id"], item["is_active"]) for item in listed_after_switch] == [
            (casual["id"], False),
            (formal["id"], True),
        ]

        # PATCH updates only the provided fields
        patch_response = client.patch(
            f"/wardrobe/outfits/{formal['id']}",
            json={"name": "Formal v2"},
            headers=headers,
        )
        assert patch_response.status_code == 200
        replaced = patch_response.json()
        assert replaced["name"] == "Formal v2"
        assert replaced["top"]["id"] == coat["id"]
        assert replaced["bottom"]["id"] == pants["id"]
        assert replaced["feet"]["id"] == shoes["id"]

        # PUT replaces all slots; omitted slots are cleared and name is kept
        put_response = client.put(
            f"/wardrobe/outfits/{casual['id']}",
            json={"top": coat["id"]},
            headers=headers,
        )
        assert put_response.status_code == 200
        replaced_casual = put_response.json()
        assert replaced_casual["name"] == "Casual"
        assert replaced_casual["top"]["id"] == coat["id"]
        assert replaced_casual["bottom"] is None
        assert replaced_casual["feet"] is None

        # Deleting a non-active outfit leaves the active selection untouched
        assert client.delete(f"/wardrobe/outfits/{casual['id']}", headers=headers).status_code == 200
        assert client.get(f"/wardrobe/outfits/{casual['id']}", headers=headers).status_code == 404
        still_active = client.get("/wardrobe/outfit", headers=headers).json()
        assert still_active["top"]["id"] == coat["id"]

        # Deleting the active outfit clears the active selection
        assert client.delete(f"/wardrobe/outfits/{formal['id']}", headers=headers).status_code == 200
        after_delete = client.get("/wardrobe/outfit", headers=headers).json()
        assert all(value is None for value in after_delete.values())
        assert client.get("/wardrobe/outfits", headers=headers).json() == []


def test_outfit_crud_isolation_and_validation():
    with TestClient(app) as client:
        headers_a = register_and_login(client, "outfit-a")
        headers_b = register_and_login(client, "outfit-b")

        shirt = create_item(client, headers_a)
        pants = create_item(
            client,
            headers_a,
            name="Pantalón Negro",
            category="Pantalones",
            color="Negro",
            brand="Levi's",
        )
        outfit_response = client.post(
            "/wardrobe/outfits",
            json={"name": "Privado", "top": shirt["id"]},
            headers=headers_a,
        )
        assert outfit_response.status_code == 200
        outfit_a = outfit_response.json()

        assert client.get("/wardrobe/outfits", headers=headers_b).json() == []
        assert client.get(f"/wardrobe/outfits/{outfit_a['id']}", headers=headers_b).status_code == 404
        assert (
            client.put(
                f"/wardrobe/outfits/{outfit_a['id']}",
                json={"top": None},
                headers=headers_b,
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"/wardrobe/outfits/{outfit_a['id']}",
                json={"name": "Hacked"},
                headers=headers_b,
            ).status_code
            == 404
        )
        assert (
            client.delete(f"/wardrobe/outfits/{outfit_a['id']}", headers=headers_b).status_code
            == 404
        )
        assert (
            client.post(
                f"/wardrobe/outfits/{outfit_a['id']}/activate",
                headers=headers_b,
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/wardrobe/outfits",
                json={"top": shirt["id"]},
                headers=headers_b,
            ).status_code
            == 404
        )

        wrong_slot = client.post(
            "/wardrobe/outfits",
            json={"top": pants["id"]},
            headers=headers_a,
        )
        assert wrong_slot.status_code == 400

        missing_item = client.post(
            "/wardrobe/outfits",
            json={"top": 999999},
            headers=headers_a,
        )
        assert missing_item.status_code == 404

        extra_field = client.post(
            "/wardrobe/outfits",
            json={"top": shirt["id"], "unknown": pants["id"]},
            headers=headers_a,
        )
        assert extra_field.status_code == 422

        # User A's outfit is intact after failed attempts by user B
        still_there = client.get(f"/wardrobe/outfits/{outfit_a['id']}", headers=headers_a)
        assert still_there.status_code == 200
        assert still_there.json()["top"]["id"] == shirt["id"]


def test_deleting_item_clears_slot_in_all_outfits():
    with TestClient(app) as client:
        headers = register_and_login(client, "multi-outfit")
        shirt = create_item(client, headers)
        pants = create_item(
            client,
            headers,
            name="Pantalón Azul",
            category="Pantalones",
            color="Azul",
            brand="Levi's",
        )

        first = client.post(
            "/wardrobe/outfits",
            json={"name": "Uno", "top": shirt["id"], "bottom": pants["id"]},
            headers=headers,
        ).json()
        second = client.post(
            "/wardrobe/outfits",
            json={"name": "Dos", "top": shirt["id"]},
            headers=headers,
        ).json()

        assert client.delete(f"/wardrobe/items/{shirt['id']}", headers=headers).status_code == 200

        for outfit_id in (first["id"], second["id"]):
            response = client.get(f"/wardrobe/outfits/{outfit_id}", headers=headers)
            assert response.status_code == 200
            assert response.json()["top"] is None
        assert client.get(f"/wardrobe/outfits/{first['id']}", headers=headers).json()["bottom"]["id"] == pants["id"]
