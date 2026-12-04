class ProtocolError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class IdempotencyConflict(Exception):
    def __init__(self, message: str = "Idempotency-Key reuse with different payload") -> None:
        super().__init__(message)
        self.message = message
