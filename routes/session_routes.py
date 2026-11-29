"""Rutas relacionadas con las sesiones de EmotionLab."""

from flask import Blueprint, current_app, g, jsonify, request

from core.roles import ROLE_ADMIN, ROLE_TEACHER
from middleware.jwt_required import jwt_required
from middleware.roles_required import roles_required
from services.import_service import public_import_summary


sessions_bp = Blueprint(
    "sessions",
    __name__,
    url_prefix="/sessions",
)


def _get_session_service():
    return current_app.extensions["services"]["session_service"]


def _actor_uid() -> str:
    user = getattr(g, "current_user", None) or {}
    claims = getattr(g, "current_claims", None) or {}
    return str(user.get("uid") or user.get("sub") or claims.get("sub") or "")


def _owned_by_actor(session: dict) -> bool:
    actor_uid = _actor_uid()
    owner_id = str(session.get("owner_id") or "")
    return bool(actor_uid and owner_id and actor_uid == owner_id)


def _owner_name(owner_id: str | None) -> str:
    if not owner_id:
        return "No identificado"
    service = current_app.extensions["services"].get("user_service")
    user = service.get_user(str(owner_id)) if service else None
    return str((user or {}).get("nombre") or "Especialista no identificado")


def _decorate_sessions(sessions: list[dict]) -> list[dict]:
    names = {}
    user_service = current_app.extensions["services"].get("user_service")
    for session in sessions:
        owner_id = str(session.get("owner_id") or "")
        if owner_id and owner_id not in names:
            user = user_service.get_user(owner_id) if user_service else None
            names[owner_id] = str((user or {}).get("nombre") or "Especialista no identificado")
    return [
        {**session, "owner_name": names.get(str(session.get("owner_id") or ""), "No identificado")}
        for session in sessions
    ]


# ==========================================================
# LISTAR SESIONES
# ==========================================================

@sessions_bp.get("")
@jwt_required
@roles_required(ROLE_TEACHER)
def list_sessions():

    service = _get_session_service()

    name = request.args.get("name")

    if name is not None:

        return jsonify([
            _session_summary(item)
            for item in _decorate_sessions(service.search_by_name(name))
        ]), 200

    fecha = (
        request.args.get("date")
        or request.args.get("fecha")
    )

    sessions = (
        service.list_sessions_by_date(fecha, include_raw_json=False)
        if fecha
        else service.list_sessions(
            date_from=request.args.get("date_from"),
            date_to=request.args.get("date_to"),
            status=request.args.get("status"),
            include_raw_json=False,
        )
    )

    return jsonify([_session_summary(session) for session in _decorate_sessions(sessions)]), 200


# ==========================================================
# SESIONES DE UN PARTICIPANTE
# ==========================================================

@sessions_bp.get("/participant/<participant_id>")
@jwt_required
@roles_required(ROLE_TEACHER)
def get_sessions_by_participant(participant_id):
    """
    Obtiene todas las sesiones asociadas a un participante.

    Ejemplo:

        GET /sessions/participant/JPGU

    Esto permite agrupar las sesiones de un mismo alumno
    sin utilizar RUT, correo u otro dato sensible.
    """

    participant_id = participant_id.strip().upper()

    if not participant_id:
        return jsonify(
            {
                "error": "participant_id es obligatorio"
            }
        ), 400

    try:

        sessions = _get_session_service().get_sessions_by_participant(
            participant_id
        )

        sessions = _decorate_sessions(sessions)

        return jsonify([
            _session_summary(session)
            for session in sessions
        ]), 200

    except ValueError as error:

        return jsonify(
            {
                "error": str(error)
            }
        ), 400

    except Exception:

        current_app.logger.error("Error obteniendo sesiones del participante")

        return jsonify(
            {
                "error": "No se pudieron obtener las sesiones del participante"
            }
        ), 500


# ==========================================================
# OBTENER SESIÓN
# ==========================================================

@sessions_bp.get("/<session_id>")
@jwt_required
@roles_required(ROLE_TEACHER)
def get_session(session_id):

    service = _get_session_service()

    session = service.get_session_detail(
        session_id
    )

    if not session:

        return jsonify(
            {
                "error": "Sesion no encontrada"
            }
        ), 404

    return jsonify(
        {
            "session_id": session.get(
                "session_id"
            ),

            "owner_id": session.get("owner_id"),
            "owner_name": _owner_name(session.get("owner_id")),

            "participant_id": session.get(
                "participant_id"
            ),

            "nombre": session.get(
                "nombre"
            ),

            "observaciones": session.get(
                "observaciones"
            ),

            "estado": session.get(
                "estado",
                session.get(
                    "status"
                )
            ),

            "status": session.get(
                "status"
            ),

            "model_processing": session.get(
                "model_processing"
            ),

            "ai_status": session.get(
                "ai_status"
            ),

            "student_data": session.get(
                "student_data"
            ),

            "record_count": session.get(
                "record_count", 0
            ),

            "capture_started_at": session.get(
                "capture_started_at"
            ),

            "capture_ended_at": session.get(
                "capture_ended_at"
            ),

            "capture_finished_at": session.get(
                "capture_finished_at"
            ),

            "import_status": session.get(
                "import_status"
            ),

            "fecha": service._get_date(
                session
            ),

            "hora": service._get_time(
                session
            ),

            "edad": session.get(
                "edad"
            ),

            "genero": session.get(
                "genero"
            ),

            "difficulty": session.get(
                "difficulty"
            ),

            "duracion_estimada": session.get(
                "duracion_estimada",
                False
            ),

            "raw_data": session.get(
                "raw_json"
            ),
        }
    ), 200


# ==========================================================
# ACTUALIZAR SESIÓN
# ==========================================================

@sessions_bp.patch("/<session_id>")
@jwt_required
@roles_required(ROLE_TEACHER)
def update_session(session_id):

    service = _get_session_service()
    session = service.get_session_detail(session_id)
    if not session:
        return jsonify({"error": "Sesion no encontrada"}), 404

    body = request.get_json(
        silent=True
    ) or {}

    try:

        service.update_session(
            session_id,
            body
        )

        return jsonify(
            {
                "session_id": session_id,
                "updated": True
            }
        ), 200

    except ValueError as error:

        return jsonify(
            {
                "error": str(error)
            }
        ), 400

    except Exception:

        current_app.logger.error("Error actualizando sesión")

        return jsonify(
            {
                "error": "No se pudo actualizar la sesión"
            }
        ), 500


# ==========================================================
# IMPORTAR SESIONES DESDE AWS
# ==========================================================

# This endpoint ingests the global Unity feed. It has no specialist-scoped
# query, so only administrators may trigger it.
@sessions_bp.post("/import")
@jwt_required
@roles_required(ROLE_ADMIN)
def import_sessions():

    import_service = current_app.extensions[
        "services"
    ]["import_service"]

    aws_service = current_app.extensions[
        "services"
    ]["aws_service"]

    try:

        result = import_service.import_from_aws(
            aws_service
        )

        return jsonify(public_import_summary(result)), 200

    except ValueError as error:

        return jsonify(
            {
                "error": str(error)
            }
        ), 400

    except Exception:

        current_app.logger.exception(
            "Error importando sesiones desde AWS"
        )

        return jsonify(
            {
                "error": "No se pudieron importar las sesiones"
            }
        ), 500


# ==========================================================
# ACTUALIZAR NOMBRE DE SESIÓN
# ==========================================================

@sessions_bp.patch(
    "/<session_id>/name"
)
@jwt_required
@roles_required(ROLE_TEACHER)
def update_session_name(session_id):

    body = request.get_json(
        silent=True
    ) or {}

    nombre = body.get(
        "nombre"
    )

    if nombre is None:

        return jsonify(
            {
                "error": "El nombre es obligatorio"
            }
        ), 400

    if not isinstance(
        nombre,
        str
    ):

        return jsonify(
            {
                "error": "El nombre debe ser texto"
            }
        ), 400

    nombre = nombre.strip()

    if not nombre:

        return jsonify(
            {
                "error": "El nombre no puede estar vacío"
            }
        ), 400

    try:

        session_service = _get_session_service()

        session = session_service.get_session_detail(session_id)
        if not session:
            return jsonify({"error": "Sesion no encontrada"}), 404

        session_service.update_name(
            session_id,
            nombre
        )

        return jsonify(
            {
                "session_id": session_id,
                "nombre": nombre,
                "updated": True
            }
        ), 200

    except Exception as error:

        current_app.logger.exception(
            "Error actualizando nombre de sesión"
        )

        if "no existe" in str(error).lower():

            return jsonify(
                {
                    "error": "Sesión no encontrada"
                }
            ), 404

        return jsonify(
            {
                "error": "No se pudo actualizar el nombre"
            }
        ), 500


@sessions_bp.delete("/<session_id>")
@jwt_required
@roles_required(ROLE_TEACHER)
def delete_session(session_id):
    service = _get_session_service()
    session = service.get_session_detail(session_id)
    if not session or not _owned_by_actor(session):
        return jsonify({"error": "Solo el especialista creador puede eliminar esta sesión."}), 404

    status = str(session.get("status") or session.get("estado") or "").lower()
    if status in {"capturing", "finalizing", "importing"}:
        return jsonify({"error": "No se puede eliminar una sesión que está en curso."}), 409

    try:
        service.delete_session(session_id)
        return jsonify({"session_id": session_id, "deleted": True}), 200
    except Exception:
        current_app.logger.exception("Error eliminando sesión")
        return jsonify({"error": "No se pudo eliminar la sesión."}), 500


# ==========================================================
# RESUMEN DE SESIÓN
# ==========================================================

def _session_summary(session):

    service = _get_session_service()

    return {

        "owner_id": session.get("owner_id"),
        "owner_name": session.get("owner_name") or _owner_name(session.get("owner_id")),

        "session_id": session.get(
            "session_id"
        ),

        # NUEVO:
        # permite saber a qué participante pertenece
        "participant_id": session.get(
            "participant_id"
        ),

        "fecha": service._get_date(
            session
        ),

        "hora": service._get_time(
            session
        ),

        "created_at": session.get(
            "created_at"
        ),

        "capture_started_at": session.get(
            "capture_started_at"
        ),

        "updated_at": session.get(
            "updated_at"
        ),

        "edad": session.get(
            "edad"
        ),

        "genero": session.get(
            "genero"
        ),

        "difficulty": session.get(
            "difficulty"
        ),

        "model_processing": session.get(
            "model_processing"
        ),

        "ai_status": session.get(
            "ai_status"
        ),

        "nombre": session.get(
            "nombre"
        ),

        "estado": session.get(
            "estado",
            session.get(
                "status"
            )
        ),

        "status": session.get(
            "status"
        ),

        "duracion_estimada": session.get(
            "duracion_estimada",
            False
        ),
    }
