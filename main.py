from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import psycopg2
import psycopg2.extras
import uuid
import os
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="BuscaTuMesa API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_conn():
    return psycopg2.connect(os.getenv("DATABASE_URL"))

def valid_uuid(id: str):
    try:
        uuid.UUID(id)
    except ValueError:
        raise HTTPException(status_code=422, detail="ID inválido — debe ser un UUID")


class Invitado(BaseModel):
    nombre: str
    numero_mesa: int


class InvitadoOut(BaseModel):
    id: str
    nombre: str
    numero_mesa: int
    deleted_at: Optional[str]


# GET todos los invitados activos
@app.get("/invitados", response_model=List[InvitadoOut])
def get_invitados():
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT id::text, nombre, numero_mesa, deleted_at::text FROM invitados WHERE deleted_at IS NULL")
            return cur.fetchall()


# POST reemplazar lista completa (antes que /{id} para evitar conflicto)
@app.post("/invitados/sync", response_model=List[InvitadoOut])
def sync_invitados(invitados: List[Invitado]):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("UPDATE invitados SET deleted_at = NOW() WHERE deleted_at IS NULL")
            if invitados:
                values = [(i.nombre, i.numero_mesa) for i in invitados]
                psycopg2.extras.execute_values(
                    cur,
                    "INSERT INTO invitados (nombre, numero_mesa) VALUES %s RETURNING id::text, nombre, numero_mesa, deleted_at::text",
                    values
                )
                result = cur.fetchall()
            else:
                result = []
            conn.commit()
            return result


# GET por id
@app.get("/invitados/{id}", response_model=InvitadoOut)
def get_invitado(id: str):
    valid_uuid(id)
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT id::text, nombre, numero_mesa, deleted_at::text FROM invitados WHERE id = %s AND deleted_at IS NULL",
                (id,)
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Invitado no encontrado")
            return row


# POST agregar invitado
@app.post("/invitados", response_model=InvitadoOut, status_code=201)
def add_invitado(invitado: Invitado):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO invitados (nombre, numero_mesa) VALUES (%s, %s) RETURNING id::text, nombre, numero_mesa, deleted_at::text",
                (invitado.nombre, invitado.numero_mesa)
            )
            conn.commit()
            return cur.fetchone()


# PUT actualizar invitado
@app.put("/invitados/{id}", response_model=InvitadoOut)
def update_invitado(id: str, invitado: Invitado):
    valid_uuid(id)
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "UPDATE invitados SET nombre = %s, numero_mesa = %s WHERE id = %s AND deleted_at IS NULL RETURNING id::text, nombre, numero_mesa, deleted_at::text",
                (invitado.nombre, invitado.numero_mesa, id)
            )
            conn.commit()
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Invitado no encontrado")
            return row


# DELETE soft delete
@app.delete("/invitados/{id}", status_code=204)
def delete_invitado(id: str):
    valid_uuid(id)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE invitados SET deleted_at = NOW() WHERE id = %s AND deleted_at IS NULL",
                (id,)
            )
            conn.commit()
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Invitado no encontrado")
