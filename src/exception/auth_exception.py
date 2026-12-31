from src.exception import *

# Otp related
class FailedOtpGeneration(CustomBaseException):
    """Raised when an OTP cannot be generated"""
    def __init__(self, message = "Otp generation failed"):
        super().__init__(message, status_code=500)

class OTPVerificationException(CustomBaseException):
    """Raised when an OTP cannot be verified"""
    def __init__(self, message = "Failed to verify the otp"):
        super().__init__(message, status_code = 500)

class InvalidOTPException(OTPVerificationException):
    """Wrong or malformed OTP sent by the client (400). Subclass, so `except OTPVerificationException` still catches it."""
    def __init__(self, message = "Invalid OTP provided"):
        CustomBaseException.__init__(self, message, status_code = 400)

class OTPHashingException(CustomBaseException):
    """Raised when an OTP cannot be hashed"""
    def __init__(self, message = "Unable to hash the otp"):
        super().__init__(message, status_code = 500)

class OTPRateLimitException(CustomBaseException):
    """Raised when an OTP is requested again before the cooldown ends"""
    def __init__(self, message = "You already got an email please check!"):
        super().__init__(message, status_code = 429)

class OTPExpiredException(CustomBaseException):
    def __init__(self, message = "Otp already expired or not available"):
        super().__init__(message, status_code = 410)

# Password related
class PasswordHashingException(CustomBaseException):
    """Raised when a password cannot be hashed"""
    def __init__(self, message = "Failed to hashing the password"):
        super().__init__(message, status_code = 500)

class PasswordVerificationException(CustomBaseException):
    """Raised when a password cannot be checked"""
    def __init__(self, message = "Failed to verify the password"):
        super().__init__(message, status_code = 500)

# Jwt related
class JWTVerificationfailedException(CustomBaseException):
    """Raised when an access token is invalid"""
    def __init__(self, message= "Failed to verify the jwt token"):
        super().__init__(message, status_code = 401)

class JWTCreationfailedException(CustomBaseException):
    """Raised when an access token cannot be created"""
    def __init__(self, message = "Unable to create the Jwt token, token creation failed:"):
        super().__init__(message, status_code = 500)

# Email related
class EmailDeliveryException(CustomBaseException):
    """Raised when an email cannot be sent"""
    def __init__(self, message = "Email delivery connection failed"):
        super().__init__(message, status_code = 502)

class EmailException(CustomBaseException):
    """Raised when the email can't be built or the SMTP login is not set"""
    def __init__(self, message = "Failed to send email."):
        super().__init__(message, status_code = 400)

# SMS related
class SMSDeliveryException(CustomBaseException):
    """Raised when an SMS fails for a temporary reason, so it is worth trying again"""
    def __init__(self, message = "SMS delivery connection failed"):
        super().__init__(message, status_code = 502)

class SMSException(CustomBaseException):
    """Raised when the SMS request itself is bad (invalid number, missing credentials); don't retry"""
    def __init__(self, message = "Failed to send sms."):
        super().__init__(message, status_code = 400)

class MissingRefreshToken(CustomBaseException):
    """Raised when the refresh token is missing"""
    def __init__(self, message = "Missing refresh token."):
        super().__init__(message, status_code = 401)

class InvalidRefreshToken(CustomBaseException):
    """Raised when the refresh token is invalid"""
    def __init__(self, message = "Invalid refresh token."):
        super().__init__(message, status_code = 401)

class ExpiredRefreshToken(CustomBaseException):
    """Raised when the refresh token has expired"""
    def __init__(self, message = "Expired refresh token."):
        super().__init__(message, status_code = 401)


