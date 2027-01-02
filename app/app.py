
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

st_autorefresh(interval=90000, key="bus_map_refresh")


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
                trip_id,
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

        cursor.execute(f"""
            WITH current_trips AS (
                SELECT DISTINCT
                    CAST(vehicle_id AS STRING) AS vehicle_id,
                    trip_id
                FROM {map_table}
                WHERE (
                    operator LIKE '%Dublin Bus%'
                    OR operator LIKE '%Bus Éireann%'
                )
                AND latitude IS NOT NULL
                AND longitude IS NOT NULL
                AND trip_id IS NOT NULL
            )

            SELECT
                get_json_object(
                    r.raw_json,
                    '$.vehicle.vehicle.id'
                ) AS vehicle_id,

                get_json_object(
                    r.raw_json,
                    '$.vehicle.trip.trip_id'
                ) AS trip_id,

                CAST(
                    get_json_object(
                        r.raw_json,
                        '$.vehicle.position.latitude'
                    ) AS DOUBLE
                ) AS latitude,

                CAST(
                    get_json_object(
                        r.raw_json,
                        '$.vehicle.position.longitude'
                    ) AS DOUBLE
                ) AS longitude,

                r.collected_at

            FROM workspace.bronze.vehicle_records r

            INNER JOIN current_trips t
                ON get_json_object(
                    r.raw_json,
                    '$.vehicle.vehicle.id'
                ) = t.vehicle_id

                AND get_json_object(
                    r.raw_json,
                    '$.vehicle.trip.trip_id'
                ) = t.trip_id

            WHERE get_json_object(
                r.raw_json,
                '$.vehicle.position.latitude'
            ) IS NOT NULL

            AND get_json_object(
                r.raw_json,
                '$.vehicle.position.longitude'
            ) IS NOT NULL

            ORDER BY vehicle_id, trip_id, r.collected_at
        """)

        historical_positions = cursor.fetchall()


print("Vehicles retrieved:", len(bus_positions))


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


bus_markers = [
    {
        "vehicle_id": str(row[0]),
        "trip_id": row[1],
        "operator": (
            "Bus Éireann"
            if "Bus Éireann" in row[2]
            else "Bus Átha Cliath – Dublin Bus"
        ),
        "route_number": row[3],
        "route_name": row[4],
        "origin": row[5],
        "destination": row[6],
        "next_stop": row[7] or "Not available",
        "latitude": float(row[8]),
        "longitude": float(row[9])
    }
    for row in bus_positions
]


historical_markers = [
    {
        "vehicle_id": str(row[0]),
        "trip_id": row[1],
        "latitude": float(row[2]),
        "longitude": float(row[3])
    }
    for row in historical_positions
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

        .track-button {{
            padding: 6px 12px;
            cursor: pointer;
            font-weight: bold;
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

        const buses = {json.dumps(bus_markers)};
        const history = {json.dumps(historical_markers)};

        const trackingKey = 'irish_transport_tracked_bus';

        let selectedBus = null;
        let trackingLine = null;

        try {{
            selectedBus = JSON.parse(
                localStorage.getItem(trackingKey)
            );
        }} catch (error) {{
            selectedBus = null;
        }}

        const legend = L.control({{ position: 'bottomright' }});

        legend.onAdd = function () {{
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


        function getTripPositions(bus) {{

            const positions = history
                .filter(function (position) {{
                    return position.vehicle_id === bus.vehicle_id &&
                           position.trip_id === bus.trip_id;
                }})
                .map(function (position) {{
                    return [
                        position.latitude,
                        position.longitude
                    ];
                }});

            const last = positions[positions.length - 1];

            if (
                !last ||
                last[0] !== bus.latitude ||
                last[1] !== bus.longitude
            ) {{
                positions.push([
                    bus.latitude,
                    bus.longitude
                ]);
            }}

            return positions;
        }}


        function drawTrackingLine(bus) {{

            if (trackingLine) {{
                map.removeLayer(trackingLine);
                trackingLine = null;
            }}

            const positions = getTripPositions(bus);

            if (positions.length < 2) {{
                return positions.length;
            }}

            trackingLine = L.polyline(positions, {{
                color: '#ffcc00',
                weight: 4
            }}).addTo(map);

            map.fitBounds(trackingLine.getBounds(), {{
                padding: [30, 30]
            }});

            return positions.length;
        }}


        buses.forEach(function (bus) {{

            const marker = L.circleMarker(
                [bus.latitude, bus.longitude],
                {{
                    radius: 7,
                    color: '#ffffff',
                    weight: 2,
                    fillColor:
                        bus.operator === 'Bus Éireann'
                            ? '#0066ff'
                            : '#ff0000',
                    fillOpacity: 1
                }}
            ).addTo(map);


            const isTracked =
                selectedBus &&
                selectedBus.vehicle_id === bus.vehicle_id &&
                selectedBus.trip_id === bus.trip_id;


            let pointCount = 0;

            if (isTracked) {{
                pointCount = drawTrackingLine(bus);
            }}


            marker.bindPopup(
                '<b>' + bus.operator + '</b><br>' +
                'Vehicle ID: ' + bus.vehicle_id + '<br>' +
                'Route: ' + bus.route_number + '<br>' +
                'Route name: ' + bus.route_name + '<br>' +
                'Origin: ' + bus.origin + '<br>' +
                'Destination: ' + bus.destination + '<br>' +
                'Next stop: ' + bus.next_stop + '<br>' +
                '<hr style="margin:6px 0;">' +
                '<button class="track-button" id="track-' +
                bus.vehicle_id + '">' +
                (isTracked ? 'Stop tracking' : 'Track') +
                '</button>' +
                (isTracked
                    ? '<div id="track-status">Tracking · ' +
                      pointCount + ' points</div>'
                    : '')
            );


            marker.on('popupopen', function () {{

                const button = document.getElementById(
                    'track-' + bus.vehicle_id
                );

                if (!button) return;


                button.onclick = function () {{

                    if (
                        selectedBus &&
                        selectedBus.vehicle_id === bus.vehicle_id &&
                        selectedBus.trip_id === bus.trip_id
                    ) {{

                        localStorage.removeItem(trackingKey);

                        selectedBus = null;

                        if (trackingLine) {{
                            map.removeLayer(trackingLine);
                            trackingLine = null;
                        }}

                        button.textContent = 'Track';

                        const status =
                            document.getElementById('track-status');

                        if (status) {{
                            status.remove();
                        }}

                        return;
                    }}


                    selectedBus = {{
                        vehicle_id: bus.vehicle_id,
                        trip_id: bus.trip_id
                    }};

                    localStorage.setItem(
                        trackingKey,
                        JSON.stringify(selectedBus)
                    );

                    const count = drawTrackingLine(bus);

                    button.textContent = 'Stop tracking';

                    let status =
                        document.getElementById('track-status');

                    if (!status) {{
                        status = document.createElement('div');
                        status.id = 'track-status';
                        button.parentNode.appendChild(status);
                    }}

                    status.textContent =
                        'Tracking · ' + count + ' points';
                }};
            }});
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
