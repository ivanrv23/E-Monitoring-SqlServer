import requests

URL_IGP = (
    "https://ide.igp.gob.pe/arcgis/rest/services/"
    "monitoreocensis/UltimoSismo/MapServer/0/query"
)

def obtener_ultimo_sismo():

    params = {
        "where": "1=1",
        "outFields": "*",
        "returnGeometry": "true",
        "f": "json"
    }

    response = requests.get(
        URL_IGP,
        params=params,
        timeout=20
    )

    response.raise_for_status()

    data = response.json()

    if "error" in data:
        raise RuntimeError(data["error"])

    features = data.get("features", [])

    if not features:
        return None

    return features[0]["attributes"]


if __name__ == "__main__":

    sismo = obtener_ultimo_sismo()

    if sismo:
        print("Magnitud:", sismo.get("magnitud"))
        print("Fecha:", sismo.get("fecha_local"))
        print("Hora:", sismo.get("hora_local"))
        print("Profundidad:", sismo.get("profundidad"))
        print("Referencia:", sismo.get("referencia"))
        print("Latitud:", sismo.get("latitud"))
        print("Longitud:", sismo.get("longitud"))