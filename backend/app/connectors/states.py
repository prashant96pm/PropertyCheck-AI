"""State-wise land-record metadata.

Portal names and local record names describe the *official* systems each state runs.
PropertyCheck AI does not scrape these portals. Live retrieval needs an authorised
integration (state partner API, API Setu / DigiLocker issuer access, or a licensed
aggregator); until one is configured the platform serves clearly labelled mock data.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class District:
    name: str
    lat: float
    lng: float
    sro: str  # sub-registrar office used in mock provenance


@dataclass(frozen=True)
class StateInfo:
    code: str
    name: str
    revenue_portal: str
    registration_portal: str
    ror_name: str  # local name of the Record of Rights (RTC / 7/12 / Patta ...)
    ror_type: str  # canonical record_type for the RoR
    urban_record: str  # local name of the municipal property record (Khata / Property card ...)
    languages: tuple[str, ...]
    districts: tuple[District, ...] = field(default_factory=tuple)
    ec_years_online: str = "varies"


def _d(name, lat, lng, sro=None):
    return District(name, lat, lng, sro or f"Sub-Registrar Office, {name}")


STATES: dict[str, StateInfo] = {
    s.code: s
    for s in [
        StateInfo("KA", "Karnataka", "Bhoomi", "Kaveri Online", "RTC (Pahani)", "RTC", "Khata (e-Khata)", ("kn", "en"),
                  (_d("Bengaluru Urban", 12.9716, 77.5946), _d("Mysuru", 12.2958, 76.6394), _d("Belagavi", 15.8497, 74.4977), _d("Mangaluru (Dakshina Kannada)", 12.9141, 74.8560)), "1985 onwards (Kaveri)"),
        StateInfo("MH", "Maharashtra", "Mahabhumi (Bhulekh)", "IGR Maharashtra", "7/12 Utara", "SATBARA", "Property Card", ("mr", "en"),
                  (_d("Pune", 18.5204, 73.8567), _d("Mumbai Suburban", 19.0760, 72.8777), _d("Nagpur", 21.1458, 79.0882), _d("Nashik", 19.9975, 73.7898)), "1985 onwards (IGR e-search)"),
        StateInfo("TN", "Tamil Nadu", "Tamil Nilam (e-Services)", "TNREGINET", "Patta / Chitta", "PATTA", "Property tax assessment", ("ta", "en"),
                  (_d("Chennai", 13.0827, 80.2707), _d("Coimbatore", 11.0168, 76.9558), _d("Madurai", 9.9252, 78.1198)), "1975 onwards (TNREGINET)"),
        StateInfo("TG", "Telangana", "Bhu Bharati", "IGRS Telangana", "ROR-1B / Pahani", "ROR_1B", "Property tax (GHMC)", ("te", "en"),
                  (_d("Hyderabad", 17.3850, 78.4867), _d("Rangareddy", 17.3891, 78.3165), _d("Warangal", 17.9689, 79.5941)), "1983 onwards"),
        StateInfo("AP", "Andhra Pradesh", "Meebhoomi", "IGRS Andhra Pradesh", "Adangal / 1-B", "ADANGAL", "Property tax assessment", ("te", "en"),
                  (_d("Visakhapatnam", 17.6868, 83.2185), _d("Guntur", 16.3067, 80.4365), _d("Krishna (Vijayawada)", 16.5062, 80.6480)), "1983 onwards"),
        StateInfo("GJ", "Gujarat", "AnyRoR", "Garvi", "7/12 & 8-A", "SATBARA", "Property card (City survey)", ("gu", "en"),
                  (_d("Ahmedabad", 23.0225, 72.5714), _d("Surat", 21.1702, 72.8311), _d("Vadodara", 22.3072, 73.1812)), "2001 onwards"),
        StateInfo("RJ", "Rajasthan", "Apna Khata (e-Dharti)", "e-Panjiyan", "Jamabandi", "JAMABANDI", "Property tax (UDH)", ("hi", "en"),
                  (_d("Jaipur", 26.9124, 75.7873), _d("Jodhpur", 26.2389, 73.0243), _d("Udaipur", 24.5854, 73.7125)), "varies"),
        StateInfo("UP", "Uttar Pradesh", "UP Bhulekh", "IGRSUP", "Khatauni", "KHATAUNI", "House tax assessment", ("hi", "en"),
                  (_d("Lucknow", 26.8467, 80.9462), _d("Gautam Buddh Nagar (Noida)", 28.5355, 77.3910), _d("Varanasi", 25.3176, 82.9739)), "2002 onwards"),
        StateInfo("MP", "Madhya Pradesh", "MP Bhulekh (Webgis 2.0)", "Sampada 2.0", "Khasra / B-1", "KHASRA", "Property tax assessment", ("hi", "en"),
                  (_d("Bhopal", 23.2599, 77.4126), _d("Indore", 22.7196, 75.8577), _d("Jabalpur", 23.1815, 79.9864)), "varies"),
        StateInfo("HR", "Haryana", "Jamabandi Haryana", "Web-HALRIS", "Jamabandi / Fard", "JAMABANDI", "Property ID (ULB)", ("hi", "en"),
                  (_d("Gurugram", 28.4595, 77.0266), _d("Faridabad", 28.4089, 77.3178), _d("Karnal", 29.6857, 76.9905)), "varies"),
        StateInfo("PB", "Punjab", "PLRS (Jamabandi)", "e-Registration Punjab", "Jamabandi / Fard", "JAMABANDI", "Property tax (ULB)", ("pa", "en"),
                  (_d("Ludhiana", 30.9010, 75.8573), _d("Amritsar", 31.6340, 74.8723), _d("Mohali (SAS Nagar)", 30.7046, 76.7179)), "varies"),
        StateInfo("WB", "West Bengal", "Banglarbhumi", "WBRegistration", "Khatian (RoR)", "KHATIAN", "Property tax (KMC)", ("bn", "en"),
                  (_d("Kolkata", 22.5726, 88.3639), _d("North 24 Parganas", 22.6168, 88.4029), _d("Howrah", 22.5958, 88.2636)), "varies"),
        StateInfo("KL", "Kerala", "ReLIS / e-Rekha", "Kerala Registration", "Thandaper / BTR", "THANDAPER", "Building tax assessment", ("ml", "en"),
                  (_d("Thiruvananthapuram", 8.5241, 76.9366), _d("Ernakulam (Kochi)", 9.9312, 76.2673), _d("Kozhikode", 11.2588, 75.7804)), "varies"),
        StateInfo("OD", "Odisha", "Bhulekh Odisha", "IGR Odisha", "RoR (Khatian)", "KHATIAN", "Holding tax", ("or", "en"),
                  (_d("Khordha (Bhubaneswar)", 20.2961, 85.8245), _d("Cuttack", 20.4625, 85.8830)), "varies"),
        StateInfo("BR", "Bihar", "Bihar Bhumi", "e-Nibandhan", "Jamabandi / Khatiyan", "JAMABANDI", "Holding tax", ("hi", "en"),
                  (_d("Patna", 25.5941, 85.1376), _d("Gaya", 24.7914, 85.0002)), "varies"),
        StateInfo("JH", "Jharkhand", "Jharbhoomi", "Jharnibandhan", "Register-II", "REGISTER_II", "Holding tax", ("hi", "en"),
                  (_d("Ranchi", 23.3441, 85.3096), _d("East Singhbhum (Jamshedpur)", 22.8046, 86.2029)), "varies"),
        StateInfo("CG", "Chhattisgarh", "Bhuiyan", "e-Panjiyan CG", "B-1 / Khasra", "KHASRA", "Property tax", ("hi", "en"),
                  (_d("Raipur", 21.2514, 81.6296), _d("Bilaspur", 22.0797, 82.1409)), "varies"),
        StateInfo("UK", "Uttarakhand", "Devbhoomi Bhulekh", "Uttarakhand Registration", "Khatauni", "KHATAUNI", "House tax", ("hi", "en"),
                  (_d("Dehradun", 30.3165, 78.0322), _d("Haridwar", 29.9457, 78.1642)), "varies"),
        StateInfo("HP", "Himachal Pradesh", "HimBhoomi", "HP e-Registration", "Jamabandi", "JAMABANDI", "House tax", ("hi", "en"),
                  (_d("Shimla", 31.1048, 77.1734), _d("Kangra", 32.0998, 76.2691)), "varies"),
        StateInfo("GA", "Goa", "Goa Bhulekh (Dharani)", "Goa e-Registration", "Form I & XIV", "FORM_I_XIV", "House tax (Panchayat)", ("kok", "en"),
                  (_d("North Goa", 15.4909, 73.8278), _d("South Goa", 15.2832, 74.1240)), "varies"),
        StateInfo("AS", "Assam", "Dharitree", "e-Registration Assam", "Jamabandi (Chitha)", "JAMABANDI", "Holding tax", ("as", "en"),
                  (_d("Kamrup Metropolitan (Guwahati)", 26.1445, 91.7362),), "varies"),
        StateInfo("DL", "Delhi", "Delhi Bhulekh", "Delhi e-Registration", "Khatauni / Jamabandi", "KHATAUNI", "Property tax (MCD UPIC)", ("hi", "en"),
                  (_d("New Delhi", 28.6139, 77.2090), _d("South Delhi", 28.5355, 77.2410)), "varies"),
    ]
}

# Canonical record types and what they mean (used by UI and API docs)
RECORD_TYPES: dict[str, str] = {
    "EC": "Encumbrance Certificate (registered transactions on the property)",
    "RTC": "Record of Rights, Tenancy & Crops (Karnataka Pahani)",
    "SATBARA": "7/12 extract (Maharashtra / Gujarat)",
    "PATTA": "Patta / Chitta (Tamil Nadu)",
    "ROR_1B": "ROR-1B / Pahani (Telangana)",
    "ADANGAL": "Adangal / 1-B (Andhra Pradesh)",
    "KHATAUNI": "Khatauni (UP / Uttarakhand / Delhi)",
    "JAMABANDI": "Jamabandi / Fard (Rajasthan, Haryana, Punjab, HP, Bihar, Assam)",
    "KHASRA": "Khasra / B-1 (MP / Chhattisgarh)",
    "KHATIAN": "Khatian RoR (West Bengal / Odisha)",
    "THANDAPER": "Thandaper / BTR (Kerala)",
    "REGISTER_II": "Register-II (Jharkhand)",
    "FORM_I_XIV": "Form I & XIV (Goa)",
    "KHATA": "Municipal property record (Khata / Property card / assessment)",
    "SALE_DEED": "Registered sale deed (certified copy)",
    "MUTATION": "Mutation register extract",
    "SURVEY_SKETCH": "Survey sketch / cadastral map",
}

CORE_RECORD_TYPES = ("EC", "ROR", "KHATA", "SALE_DEED", "MUTATION", "SURVEY_SKETCH")


def resolve_state(value: str | None) -> StateInfo | None:
    if not value:
        return None
    v = value.strip().upper()
    if v in STATES:
        return STATES[v]
    for s in STATES.values():
        if s.name.upper() == v or s.name.upper().replace(" ", "") == v.replace(" ", ""):
            return s
    return None


def expand_record_type(state: StateInfo, record_type: str) -> str:
    """Map generic aliases (ROR, 7/12, RTC ...) to the state's canonical record type."""
    rt = record_type.strip().upper().replace("/", "").replace(" ", "_")
    if rt in ("ROR", "712", "7_12", "RTC", "PAHANI", "RECORD_OF_RIGHTS"):
        return state.ror_type
    return rt


def local_name(state: StateInfo, record_type: str) -> str:
    if record_type == state.ror_type:
        return state.ror_name
    return {
        "EC": "Encumbrance Certificate",
        "KHATA": state.urban_record,
        "SALE_DEED": "Certified Sale Deed",
        "MUTATION": "Mutation Extract",
        "SURVEY_SKETCH": "Survey Sketch",
    }.get(record_type, RECORD_TYPES.get(record_type, record_type))
