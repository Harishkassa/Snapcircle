from src.services.v1 import *

# internal imports
from src.core import (JWTManager)
from src.exception import (UserUnauthorizedException,
                           UserNotAuthenticated,
                           UserNotFoundException,
                           CustomBaseException,
                           DatabaseConnectionException)

from src.repository.user import UserRepository
from src.db import db, redisconnection

logger = logging.getLogger(__name__)

http_bearer = HTTPBearer(auto_error=False)

# FastAPI dependency: extracts and validates the bearer token, returns the authenticated user
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(http_bearer), db : Session = Depends(db.get_db, scope="function")):
    # No Authorization header: HTTPBearer(auto_error=False) gives None -> 401, not a crash
    if credentials is None:
        raise UserNotAuthenticated("Not authenticated, please login")

    try:
        token = credentials.credentials

        # Reject tokens that were explicitly logged out / blacklisted
        if await redisconnection.is_token_blacklisted(token):
            raise UserNotAuthenticated("Token Has Been Revoked, Not authenticated user")
    
        # Decode and validate JWT signature/expiry
        payload = JWTManager.verify_token(token=token)
    
        user_id = payload.get("id")

        # Token is valid but doesn't carry a user id — treat as unauthorized
        if user_id is None:
            raise UserUnauthorizedException("Unauthorized person can't access this")
    
        # Fetch the actual user record from DB using the id embedded in the token
        user_repository = UserRepository(db=db)
        try:
            user = await user_repository.get_by_id(user_id=user_id)
        except UserNotFoundException:
            # The token is valid but the account was deleted: the caller must log in again (401, not 404)
            raise UserNotAuthenticated("This account no longer exists, please login again")
                    
        return user

    except CustomBaseException:
        # Re-raise known/expected exceptions as-is (already carry proper status/message)
        raise
    except Exception as e:
        # Wrap any unexpected error (e.g. DB failure) into a consistent exception type
        # The details go to the log only: they can name tables, hosts or library internals
        logger.error(f"Could not authenticate the request: {e}", exc_info=True)
        raise DatabaseConnectionException() from e