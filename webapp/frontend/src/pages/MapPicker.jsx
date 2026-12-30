import React from "react";
import { Circle, CircleMarker, MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";
import L from "leaflet";

export const COLOMBO = [6.885, 79.885];
export const OSM = { url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", attribution: "&copy; OpenStreetMap contributors" };

// a plain div icon so no image files are needed
const pinIcon = L.divIcon({ className: "", html: '<div style="width:22px;height:22px;border-radius:50% 50% 50% 0;background:#0d6e6e;transform:rotate(-45deg);border:2px solid #fff;box-shadow:0 1px 4px #0006"></div>', iconSize: [22, 22], iconAnchor: [11, 22] });

function Clicks({ onPick }) {
  useMapEvents({ click: (e) => onPick(e.latlng.lat, e.latlng.lng) });
  return null;
}
function FlyTo({ pos }) {
  const map = useMap();
  React.useEffect(() => { if (pos) map.flyTo(pos, Math.max(map.getZoom(), 17)); }, [pos?.[0], pos?.[1]]);
  return null;
}

export default function MapPicker({ value, accuracy, onPick, fly }) {
  const pos = value ? [value.lat, value.lon] : null;
  return (
    <MapContainer center={pos || COLOMBO} zoom={pos ? 17 : 12} className="map">
      <TileLayer {...OSM} />
      <Clicks onPick={(la, lo) => onPick(la, lo, true)} />
      {fly && <FlyTo pos={fly} />}
      {pos && <Marker position={pos} icon={pinIcon} draggable eventHandlers={{ dragend: (e) => { const p = e.target.getLatLng(); onPick(p.lat, p.lng, true); } }} />}
      {pos && accuracy != null && <Circle center={pos} radius={accuracy} pathOptions={{ color: "#0d6e6e", weight: 1, fillOpacity: 0.1 }} />}
    </MapContainer>
  );
}

export { CircleMarker };
