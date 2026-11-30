"""Normalización de nombres de equipos entre fuentes."""
import unicodedata

# Nombres de football-data.co.uk -> nombre canónico
FD_NAMES = {
    "Alaves": "Alavés", "Albacete": "Albacete", "Almeria": "Almería",
    "Ath Bilbao": "Athletic Club", "Ath Madrid": "Atlético de Madrid",
    "Barcelona": "Barcelona", "Betis": "Real Betis", "Cadiz": "Cádiz",
    "Celta": "Celta de Vigo", "Compostela": "Compostela", "Cordoba": "Córdoba",
    "Eibar": "Eibar", "Elche": "Elche", "Espanol": "Espanyol",
    "Extremadura": "Extremadura", "Getafe": "Getafe", "Gimnastic": "Gimnàstic",
    "Girona": "Girona", "Granada": "Granada", "Hercules": "Hércules",
    "Huesca": "Huesca", "La Coruna": "Deportivo", "Las Palmas": "Las Palmas",
    "Leganes": "Leganés", "Lerida": "Lleida", "Levante": "Levante",
    "Logrones": "Logroñés", "Malaga": "Málaga", "Mallorca": "Mallorca",
    "Merida": "Mérida", "Murcia": "Murcia", "Numancia": "Numancia",
    "Osasuna": "Osasuna", "Oviedo": "Real Oviedo", "Real Madrid": "Real Madrid",
    "Recreativo": "Recreativo", "Salamanca": "Salamanca", "Santander": "Racing",
    "Sevilla": "Sevilla", "Sociedad": "Real Sociedad", "Sp Gijon": "Sporting Gijón",
    "Tenerife": "Tenerife", "Valencia": "Valencia", "Valladolid": "Valladolid",
    "Vallecano": "Rayo Vallecano", "Villareal": "Villarreal", "Villarreal": "Villarreal",
    "Xerez": "Xerez", "Zaragoza": "Zaragoza",
    # Segunda (2021-22 en adelante)
    "Alcorcon": "Alcorcón", "Amorebieta": "Amorebieta", "Andorra": "Andorra", "Burgos": "Burgos",
    "Cartagena": "Cartagena", "Castellon": "Castellón", "Celta B": "Celta B", "Ceuta": "Ceuta",
    "Cultural Leonesa": "Cultural Leonesa", "Eldense": "Eldense", "Ferrol": "Racing Ferrol",
    "Fuenlabrada": "Fuenlabrada", "Ibiza": "Ibiza", "Lugo": "Lugo", "Mirandes": "Mirandés",
    "Ponferradina": "Ponferradina", "Sabadell": "Sabadell", "Sociedad B": "Real Sociedad B",
    "Villarreal B": "Villarreal B",
}

# Palabras clave (sin tildes, minúsculas) -> canónico. El ORDEN importa.
_KEYWORDS = [
    # filiales y homónimos primero (si no, «Celta B» sería el Celta y «Racing de Ferrol» el Racing)
    ("celta b", "Celta B"), ("fortuna", "Celta B"), ("sociedad b", "Real Sociedad B"), ("sociedad ii", "Real Sociedad B"),
    ("villarreal b", "Villarreal B"), ("villarreal ii", "Villarreal B"), ("ferrol", "Racing Ferrol"),
    ("alaves", "Alavés"), ("atletico", "Atlético de Madrid"), ("athletic", "Athletic Club"),
    ("real madrid", "Real Madrid"), ("espanyol", "Espanyol"), ("espanol", "Espanyol"),
    ("barcelona", "Barcelona"), ("betis", "Real Betis"), ("sociedad", "Real Sociedad"),
    ("vallecano", "Rayo Vallecano"), ("rayo", "Rayo Vallecano"), ("racing", "Racing"),
    ("santander", "Racing"), ("coruna", "Deportivo"), ("rc deportivo", "Deportivo"), ("celta", "Celta de Vigo"),
    ("sporting", "Sporting Gijón"), ("gijon", "Sporting Gijón"), ("oviedo", "Real Oviedo"),
    ("villarreal", "Villarreal"), ("valladolid", "Valladolid"), ("valencia", "Valencia"),
    ("sevilla", "Sevilla"), ("osasuna", "Osasuna"), ("getafe", "Getafe"),
    ("levante", "Levante"), ("mallorca", "Mallorca"), ("malaga", "Málaga"),
    ("elche", "Elche"), ("girona", "Girona"), ("granada", "Granada"),
    ("leganes", "Leganés"), ("eibar", "Eibar"), ("huesca", "Huesca"),
    ("almeria", "Almería"), ("las palmas", "Las Palmas"), ("cadiz", "Cádiz"),
    ("cordoba", "Córdoba"), ("zaragoza", "Zaragoza"), ("tenerife", "Tenerife"),
    ("numancia", "Numancia"), ("recreativo", "Recreativo"), ("xerez", "Xerez"),
    ("hercules", "Hércules"), ("murcia", "Murcia"), ("albacete", "Albacete"),
    ("alcorcon", "Alcorcón"), ("amorebieta", "Amorebieta"), ("andorra", "Andorra"), ("burgos", "Burgos"),
    ("cartagena", "Cartagena"), ("castellon", "Castellón"), ("ceuta", "Ceuta"), ("leonesa", "Cultural Leonesa"),
    ("eldense", "Eldense"), ("fuenlabrada", "Fuenlabrada"), ("ibiza", "Ibiza"), ("lugo", "Lugo"),
    ("mirandes", "Mirandés"), ("ponferradina", "Ponferradina"), ("sabadell", "Sabadell"),
    ("deportivo", "Deportivo"),  # al final: «Deportivo Alavés» ya cae antes en «alaves»
]


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


def canonical(name: str) -> str:
    """Devuelve el nombre canónico para cualquier variante conocida."""
    if name is None:
        return name
    name = str(name).strip()
    if name in FD_NAMES:
        return FD_NAMES[name]
    p = _plain(name)
    for kw, canon in _KEYWORDS:
        if kw in p:
            return canon
    return name  # desconocido: se deja tal cual (y se avisa en ingest)


KNOWN = set(FD_NAMES.values())
