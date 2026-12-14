from .appointment import Appointment
from .attachment import Attachment
from .audit_log import AuditLog
from .budget import Budget
from .case import Case
from .clinical_record import ClinicalRecord
from .dentist import Dentist
from .financial_transaction import FinancialTransaction
from .finance_user import FinanceUser
from .fixed_fee_rule import FixedFeeRule
from .other_specialist import OtherSpecialist
from .patient import Patient
from .payment_rule import PaymentRule
from .percentage_rule import PercentageRule
from .podiatrist import Podiatrist
from .receptionist import Receptionist
from .record_lock import RecordLock
from .specialist import Specialist
from .specialist_payment import SpecialistPayment
from .specialty import Specialty
from .system_administrator import SystemAdministrator
from .treatment_plan import TreatmentPlan
from .user import User

ROLE_CLASSES = {c.ROLE: c for c in (Receptionist, Dentist, Podiatrist, OtherSpecialist, FinanceUser, SystemAdministrator)}


def make_user(row):
    """Build the right User subclass for a database row."""
    return ROLE_CLASSES[row["role"]](row)
