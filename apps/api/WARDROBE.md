# Guardarropa y outfits (PIN-95)

Persistencia por usuario autenticado en `apps/api` (FastAPI + SQLAlchemy async) y su integración en `apps/web`.

## Esquema y migración

Tablas:
- `wardrobe_items`: prendas del usuario (`name`, `category`, `image`, `color`, `size`, `brand`, `last_worn`).
- `outfits`: outfits guardados del usuario (`name` opcional y slots `head_id`, `top_id`, `bottom_id`, `feet_id`, `accessories_id`).
- `wardrobe_states`: estado por usuario (`seeded`, `seeded_at` y `active_outfit_id` para la selección actual).

La creación/actualización del esquema es explícita con Alembic y reproducible:

```sh
cd apps/api
uv pip install -r requirements.txt   # o pip install -r requirements.txt en un venv
alembic upgrade head                 # o: .venv/bin/alembic upgrade head
```

La URL se toma de `DATABASE_URL` (por defecto `sqlite+aiosqlite:///./iwardrobe.db`). El startup de la app también ejecuta `Base.metadata.create_all` y `run_migrations()` para bases existentes. La revisión `0001_wardrobe_schema` crea el esquema completo si falta y migra la antigua tabla `user_outfits` (un outfit por usuario) a `outfits` + `wardrobe_states.active_outfit_id`, preservando la selección.

## Endpoints (bearer JWT, ownership estricto por usuario)

- `GET/POST /wardrobe/items`, `GET/PUT/PATCH/DELETE /wardrobe/items/{id}`.
- `POST /wardrobe/seed`: siembra única e idempotente desde el catálogo estático (marcada en `wardrobe_states.seeded`).
- `GET /wardrobe/outfits`, `POST /wardrobe/outfits`, `GET/PUT/PATCH/DELETE /wardrobe/outfits/{id}`, `POST /wardrobe/outfits/{id}/activate`.
- `GET/PUT /wardrobe/outfit`: lectura/edición del outfit activo; `PUT` crea o actualiza el outfit seleccionado y persiste `active_outfit_id`.

Sin token o token inválido devuelve `401`; prendas/outfits de otro usuario devuelven `404`. Los slots validan coherencia de categoría (`head`/`accessories`: Accesorios; `top`: Camisas/Abrigos; `bottom`: Pantalones; `feet`: Zapatos). Al eliminar una prenda o cambiar su categoría se limpian los slots incoherentes en todos los outfits del usuario.
