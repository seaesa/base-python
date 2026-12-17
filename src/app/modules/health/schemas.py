from app.shared.schemas import Schema


class HealthStatus(Schema):
    status: str
    database: bool
    redis: bool
