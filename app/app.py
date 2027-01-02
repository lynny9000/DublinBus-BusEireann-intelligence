import os
import json

import streamlit as st
import streamlit.components.v1 as components

from streamlit_autorefresh import st_autorefresh
from databricks import sql
from databricks.sdk.core import Config


st.set_page_config(
    page_title="Dublin Bus & Bus Éireann Intelligence",
    layout="wide"
)

st_autorefresh(interval=60000, key="bus_map_refresh")


st.markdown("""
<style>
html, body,
[data-testid="stApp"],
[data-testid="stAppViewContainer"] {
    background: #0e1117 !important;
    color: #ffffff !important;
}

[data-testid="stHeader"] {
    background: #0e1117 !important;
}

.block-container {
    max-width: 1500px;
    padding-top: 1.5rem;
}

h1, h2, h3 {
    color: #ffffff !important;
}

[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p {
    color: #ffffff !important;
    opacity: 1 !important;
}

[data-testid="stWidgetLabel"],
[data-testid="stWidgetLabel"] p,
[data-testid="stSelectbox"] label {
    color: #ffffff !important;
}

div[data-testid="stSelectbox"] [data-baseweb="select"],
div[data-testid="stSelectbox"] [data-baseweb="select"] > div {
    background: #000000 !important;
    border: 1px solid #444444 !important;
    border-radius: 8px !important;
}

div[data-testid="stSelectbox"] [data-baseweb="select"] span,
div[data-testid="stSelectbox"] [data-baseweb="select"] svg {
    color: #ffffff !important;
    fill: #ffffff !important;
}

[data-baseweb="popover"],
[data-baseweb="menu"],
[role="option"] {
    background: #000000 !important;
    color: #ffffff !important;
}

[role="option"]:hover {
    background: #292929 !important;
}

[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] p,
[data-testid="stMetricValue"] {
    color: #ffffff !important;
}
</style>
""", unsafe_allow_html=True)


#Retrieve all Dublin Bus vehicle positions
warehouse_id = os.environ["DATABRICKS_WAREHOUSE_ID"]
map_table = os.environ["MAP_TABLE"]

with sql.connect(
    server_hostname=os.environ["DATABRICKS_HOST"].replace("https://", ""),
    http_path=f"/sql/1.0/warehouses/{warehouse_id}",
    credentials_provider=lambda: Config().authenticate
) as connection:
    with connection.cursor() as cursor:
        cursor.execute(f"""
            SELECT
                vehicle_id,
                operator,
                route_number,
                route_name,
                origin,
                destination,
                next_scheduled_stop,
                latitude,
                longitude
            FROM {map_table}
            WHERE (
                operator LIKE '%Dublin Bus%'
                OR operator LIKE '%Bus Éireann%'
            )
            AND latitude IS NOT NULL
            AND longitude IS NOT NULL
        """)

        bus_positions = cursor.fetchall()


print("Route 15 vehicles retrieved:", len(bus_positions))


st.title("Dublin Bus & Bus Éireann Intelligence")
st.caption("Real-time vehicle tracking across Ireland")

col1, col2, col3 = st.columns(3)

with col1:
    st.selectbox("Operator", ["All"])

with col2:
    st.selectbox("Route", ["All"])

with col3:
    st.selectbox("GPS status", ["All"])

metric1, metric2, metric3 = st.columns(3)

metric1.metric("Vehicles displayed", len(bus_positions))
metric2.metric("Fresh positions", "—")
metric3.metric("Stale positions", "—")

st.subheader("Irish public transport network")


#Prepare vehicle coordinates for the interactive map
bus_markers = [
    {
        "vehicle_id": str(row[0]),
        "operator": "Bus Éireann" if "Bus Éireann" in row[1] else "Bus Átha Cliath – Dublin Bus",
        "route_number": row[2],
        "route_name": row[3],
        "origin": row[4],
        "destination": row[5],
        "next_stop": row[6] or "Not available",
        "latitude": float(row[7]),
        "longitude": float(row[8])
    }
    for row in bus_positions
]


map_html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">

    <link
        rel="stylesheet"
        href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
    >

    <style>
        html, body, #map {{
            width: 100%;
            height: 100%;
            margin: 0;
            padding: 0;
            background: #171a20;
        }}

        .leaflet-container {{
            background: #171a20;
            font-family: Arial, sans-serif;
        }}
    </style>
</head>

<body>
    <div id="map"></div>

    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>

    <script>
        const map = L.map('map', {{
            center: [53.5, -8.0],
            zoom: 7,
            scrollWheelZoom: true,
            dragging: true,
            zoomControl: true
        }});

        L.tileLayer(
            'https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',
            {{
                maxZoom: 19,
                attribution: '&copy; OpenStreetMap contributors'
            }}
        ).addTo(map);

        const legend = L.control({{ position: 'bottomright' }});

        legend.onAdd = function (map) {{
            const div = L.DomUtil.create('div', 'map-legend');

            div.innerHTML =
                '<div style="background:white; padding:10px 12px; border-radius:6px; color:#222; font-size:13px;">' +
                '<b>Operators</b><br>' +
                '<span style="color:#ff0000;">●</span> Dublin Bus<br>' +
                '<span style="color:#0066ff;">●</span> Bus Éireann' +
                '</div>';

            return div;
        }};

        legend.addTo(map);

        const buses = {json.dumps(bus_markers)};

        buses.forEach(function(bus) {{
            L.circleMarker(
                [bus.latitude, bus.longitude],
                {{
                    radius: 7,
                    color: '#ffffff',
                    weight: 2,
                    fillColor: bus.operator === 'Bus Éireann' ? '#0066ff' : '#ff0000',
                    fillOpacity: 1
                }}
            )
            .addTo(map)
            .bindPopup(
                '<b>' + bus.operator.replace(" - ", " – ") + '</b><br>' +
                'Vehicle ID: ' + bus.vehicle_id + '<br>' +
                'Route: ' + bus.route_number + '<br>' +
                'Route name: ' + bus.route_name + '<br>' +
                'Origin: ' + bus.origin + '<br>' +
                'Destination: ' + bus.destination + '<br>' +
                'Next stop: ' + bus.next_stop
            );
        }});
    </script>
</body>
</html>
"""

components.html(
    map_html,
    height=650,
    scrolling=False
)

st.caption("Map tiles © OpenStreetMap contributors")
