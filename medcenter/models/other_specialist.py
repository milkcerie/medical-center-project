from .specialist import Specialist


class OtherSpecialist(Specialist):
    """Any further specialty (dermatology, ...). Its form comes from its Specialty template."""
    ROLE = "OTHER_SPECIALIST"
    LABEL = "Other specialist"
