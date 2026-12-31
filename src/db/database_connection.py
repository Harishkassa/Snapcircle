from src.db import *

# internal imports
from src.core import settings

from src.exception import DatabaseConnectionException

logger = logging.getLogger(__name__)

# Base = declarative_base()

class Base(DeclarativeBase):
    pass

# The embedding columns need pgvector before their tables are created
event.listen(Base.metadata, "before_create", DDL("CREATE EXTENSION IF NOT EXISTS vector"))

class DatabaseConnection:
    """
        Creates the database engine and the session factory used by the API and the worker
    """
    def __init__(self):
        try:
            self.engine = create_async_engine(
                str(settings.SQLALCHEMY_DATABASE_URI),

                future=True,

                # Connection Pool
                pool_size= 20,
                max_overflow= 40,
                pool_timeout= 30,
                pool_recycle= 1800,

                # Test a pooled connection before using it, in case the database closed it
                pool_pre_ping= True,

                # Set to True to print every SQL query
                echo= False,

                # Give up on a query after 10 seconds
                connect_args={
                    "command_timeout": 10
                },
            )

                    
        except Exception as e:
            logger.critical(f"Database bootstrap failed: {str(e)}", exc_info=True)
            raise DatabaseConnectionException("Failed to initialize database pool connection.")
        

        self.AsyncSessionLocal = async_sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            autoflush=False,
            autocommit=False,
        
            # Keep objects usable after a commit, without loading them again
            expire_on_commit=False
        )             
    # Test connection immediately during bootstrap
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10), reraise=True)
    async def check_connection(self):
        try:
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                logger.info("Database connection test successfully executed.")   
        except Exception as e:
            logger.error(f"Database connection test failed: {str(e)}", exc_info=True)
            raise DatabaseConnectionException()

    async def get_db(self):
        async with self.AsyncSessionLocal() as db:
            try:
                yield db
                await db.commit()
            except SQLAlchemyError as e:
                await db.rollback()
                logger.error(f"Database transaction error: {str(e)}", exc_info=True)
                raise DatabaseConnectionException()
            except Exception:
                await db.rollback()
                raise

            # No finally/close needed: "async with" closes the session


db = DatabaseConnection()