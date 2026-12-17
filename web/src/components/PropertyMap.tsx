"use client";
import "leaflet/dist/leaflet.css";
import { useEffect } from "react";
import { Circle, CircleMarker, GeoJSON, MapContainer, Popup, TileLayer, useMap, useMapEvents, ZoomControl } from "react-leaflet";
import type { Property } from "@/lib/types";
import L from "leaflet";
import { loc, useT } from "@/lib/i18n";

function Fit({ props }: { props: Property[] }) {
  const map = useMap();
  useEffect(() => {
    const pts = props.filter((p) => p.centroid).map((p) => [p.centroid![1], p.centroid![0]] as [number, number]);
    if (props.length === 1 && props[0].geometry) {
      map.fitBounds(L.geoJSON(props[0].geometry as any).getBounds(), { padding: [40, 40], maxZoom: 18 });
    } else if (pts.length) {
      map.fitBounds(L.latLngBounds(pts), { padding: [30, 30], maxZoom: 13 });
    }
  }, [props, map]);
  return null;
}

function ClickToPin({ onPin }: { onPin: (p: { lat: number; lng: number }) => void }) {
  useMapEvents({ click: (e) => onPin({ lat: e.latlng.lat, lng: e.latlng.lng }) });
  return null;
}

export default function PropertyMap({ properties, height = 360, onSelect, onPin, pin, pinRadiusM = 20000 }: {
  properties: Property[]; height?: number; onSelect?: (id: string) => void;
  /** When set, clicking the map drops a pin there. */
  onPin?: (p: { lat: number; lng: number }) => void; pin?: { lat: number; lng: number } | null; pinRadiusM?: number;
}) {
  const center: [number, number] = properties[0]?.centroid ? [properties[0].centroid[1], properties[0].centroid[0]] : [22.5, 79];
  const { t } = useT();
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200" style={{ height }}>
      <MapContainer center={center} zoom={5} style={{ height: "100%", width: "100%" }} scrollWheelZoom zoomControl={false}>
        <ZoomControl key={t("Zoom in")} zoomInTitle={t("Zoom in")} zoomOutTitle={t("Zoom out")} />
        <TileLayer attribution='&copy; OpenStreetMap contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        {!pin && <Fit props={properties} />}
        {onPin && <ClickToPin onPin={onPin} />}
        {pin && <Circle center={[pin.lat, pin.lng]} radius={pinRadiusM} pathOptions={{ color: "#0f766e", weight: 1, fillOpacity: 0.06 }} />}
        {pin && <CircleMarker center={[pin.lat, pin.lng]} radius={6} pathOptions={{ color: "#fff", weight: 2, fillColor: "#dc2626", fillOpacity: 1 }} />}
        {properties.map((p) =>
          p.geometry && properties.length <= 5 ? (
            <GeoJSON key={p.id} data={p.geometry as any} style={{ color: "#0f766e", weight: 2, fillOpacity: 0.25 }}>
              <Popup>{t("Sy. No. {n}", { n: p.survey_no })}, {loc(p.village)}{p.is_mock ? ` (${t("Sample data")})` : ""}</Popup>
            </GeoJSON>
          ) : p.centroid ? (
            <CircleMarker key={p.id} center={[p.centroid[1], p.centroid[0]]} radius={7}
              pathOptions={{ color: "#fff", weight: 2, fillColor: "#0f766e", fillOpacity: 0.9 }}
              eventHandlers={{ click: () => onSelect?.(p.id) }}>
              <Popup>
                <b>{t("Sy. No. {n}", { n: p.survey_no })}</b><br />{loc(p.village)}, {loc(p.district)}<br />{loc(p.current_owner)}
                {p.is_mock && <><br /><i>{t("Sample data")}</i></>}
              </Popup>
            </CircleMarker>
          ) : null,
        )}
      </MapContainer>
    </div>
  );
}
