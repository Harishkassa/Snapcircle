from src.core import *

# internal imports
from src.exception import (S3ClientInitException, 
                           S3StorageException)

logger = logging.getLogger(__name__)

class S3Service:
    """
    S3 client shared by the whole process: the connection is created only once,
    no matter how many times S3Service() is called. Not used by the app yet.
    """

    # Class-level, so every instance shares the same client
    _client = None
    _bucket_name = None


    def __init__(self):
        if settings.AWS_SECRET_ACCESS_KEY is None:
            raise S3ClientInitException("Environment variable AWS_SECRET_ACCESS_KEY is not not set.")
        if settings.AWS_ACCESS_KEY_ID is None:
            raise S3ClientInitException("Environment variable AWS_ACCESS_KEY_ID is not set.")

        
        if S3Service._client is None:
            # Timeouts, so a slow S3 call can't hang forever
            boto_config = Config(
                connection_timeout=5,
                read_timeout=10,
                retries = {"max_connection" : 3, "mode" : "standard"}
            )

            try:
                # First instance: create the shared client
                S3Service._client = boto3.client(
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                    region_name=settings.AWS_REGION,
                    endpoint_url=settings.AWS_ENDPOINT_URL,
                    config=boto_config
                )
                S3Service._bucket_name = settings.AWS_S3_BUCKET_NAME
                logger.info("Boto3 S3 Client initialized successfully.")
            except Exception as e:
                logger.critical(f"S3 Client initialization failed: {str(e)}", exc_info=True)
                raise S3ClientInitException()
        
        # Every instance points to the shared client
        self.client = S3Service._client
        self.bucket_name = S3Service._bucket_name
        
    async def upload_file(self, file_bytes : bytes, object_name : str):
        """Uploads raw binary data to the designated S3 bucket."""
        try:
            await self.client.put_object(
                Bucket= self.bucket_name,
                Key= object_name,
                Body= file_bytes
            )
            s3_path = f"s3://{self.bucket_name}/{object_name}"
            logger.info(f"Successfully uploaded object to {s3_path}")
        except Exception as e:
            logger.error(f"Failed uploading object {object_name}: {str(e)}", exc_info=True)
            raise S3StorageException(f"S3 Storage failed to upload the object file {object_name}.")
        
s3_service = S3Service()