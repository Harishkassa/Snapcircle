from src.exception import *

# Event related
class JoinedNotFoundException(CustomBaseException):
    """Not used now: a user who has joined no event gets an empty list"""
    def __init__(self, message = "No any joined events found please join the event."):
        super().__init__(message, status_code = 404)

class EventNotFoundException(CustomBaseException):
    def __init__(self, message = "Event is not found"):
        super().__init__(message, status_code=404)

class EventPhotoNotFoundException(CustomBaseException):
    def __init__(self, message = "Photo not found"):
        super().__init__(message, status_code=404)

class FailedEventCodeGeneration(CustomBaseException):
    """Raised when no free event code could be generated"""
    def __init__(self, message = "Event code generation failed"):
        super().__init__(message, status_code=500)

class UnabletoRemovememberException(CustomBaseException):
    """Raised when the caller is not allowed to manage members/photos of an event"""
    def __init__(self, message = "Unable to remove event participant"):
        super().__init__(message, status_code=403)

