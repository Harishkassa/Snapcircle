from src.exception import *

# User related
class UserNotFoundException(CustomBaseException):
    def __init__(self, message = "User not found"):
        super().__init__(message, status_code = 404)

class UserAlreadyExistsException(CustomBaseException):
    def __init__(self, message = "User already exists!"): 
        super().__init__(message, status_code = 409)

class UserNotAuthenticated(CustomBaseException):
    """Raised when the user is not logged in"""
    def __init__(self, message = "Not authenticate please login"):
        super().__init__(message, status_code=401)

class UserUnauthorizedException(CustomBaseException):
    """Raised when the user is not allowed to do this"""
    def __init__(self, message = "Server understands the request but refuses to authorize it."):
        super().__init__(message, status_code = 403)

class InvalidCredentialsException(CustomBaseException):
    """Raised when the username, email or password is wrong"""
    def __init__(self, message = "invalid Credentials"):
        super().__init__(message, status_code=400)

class ProfilePhotoNotFound(CustomBaseException):
    """Raised when the profile photo does not exist"""
    def __init__(self, message = "Profile photo not found"):
        super().__init__(message, status_code=404)

class FaceExpiredException(CustomBaseException):
    """Raised when the captured face is no longer in Redis, so a new capture is needed"""
    def __init__(self, message = "face may expired or not found"):
        super().__init__(message, status_code=400)