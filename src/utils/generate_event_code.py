from src.utils import *
from src.exception import FailedEventCodeGeneration

class GenerateEventCode:
    try:
        """Generate the random event code"""
        @staticmethod    
        def generate_event_code():
            # secrets (CSPRNG), not random: join codes must not be predictable
            parts = ["".join(secrets.choice(string.ascii_lowercase) for _ in range(4)) for _ in range(3)]
            return "-".join(parts)
    except Exception as e:
        raise FailedEventCodeGeneration