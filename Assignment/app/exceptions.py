class DomainError(Exception):
    def __init__(self, message: str, code: str = "DOMAIN_ERROR"):
        self.message = message
        self.code = code
        super().__init__(message)


class NotFoundError(DomainError):
    def __init__(self, message: str, code: str = "NOT_FOUND"):
        super().__init__(message, code)


class ConflictError(DomainError):
    def __init__(self, message: str, code: str = "CONFLICT"):
        super().__init__(message, code)


class AuthenticationError(DomainError):
    def __init__(self, message: str, code: str = "AUTH_FAILED"):
        super().__init__(message, code)


class ValidationError(DomainError):
    def __init__(self, message: str, code: str = "VALIDATION_ERROR"):
        super().__init__(message, code)
