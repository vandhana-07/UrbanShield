import { Crosshair, Minus, Plus } from "lucide-react";
import L from "leaflet";
import { useEffect, useRef } from "react";
import "leaflet/dist/leaflet.css";

const basemap = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}";
const reference = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}";
const attribution = 'Esri, HERE, Garmin, © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a>, and the GIS user community';

export default function ReplayMap({ locations, selectedId, onSelect, assignments, radius }) {
  const container = useRef(null);
  const mapRef = useRef(null);
  const markersRef = useRef(new Map());
  const boundsRef = useRef(null);
  const hasFitted = useRef(false);

  function fitSites() {
    if (boundsRef.current?.isValid()) {
      mapRef.current.fitBounds(boundsRef.current, { padding: [26, 22], maxZoom: 12, animate: false });
    }
  }

  useEffect(() => {
    const map = L.map(container.current, {
      zoomControl: false,
      scrollWheelZoom: false,
      fadeAnimation: false,
      minZoom: 5,
      zoomSnap: 0.25,
      zoomDelta: 0.75,
    }).setView([13.055, 80.164], 11);
    mapRef.current = map;
    L.tileLayer(basemap, { maxNativeZoom: 16, attribution, className: "base-map-tiles" }).addTo(map);
    map.createPane("reference");
    map.getPane("reference").style.zIndex = 401;
    map.getPane("reference").style.pointerEvents = "none";
    L.tileLayer(reference, { pane: "reference", maxNativeZoom: 16 }).addTo(map);

    const observer = new ResizeObserver(() => map.invalidateSize({ pan: false }));
    observer.observe(container.current);
    return () => {
      observer.disconnect();
      map.remove();
      mapRef.current = null;
      hasFitted.current = false;
    };
  }, []);

  useEffect(() => {
    const markerLayer = L.layerGroup().addTo(mapRef.current);
    markersRef.current.clear();
    boundsRef.current = L.latLngBounds(locations.map(({ latitude, longitude }) => [latitude, longitude]));
    for (const site of locations) {
      const tone = site.matches_reference ? "site-marker-mapped" : "site-marker-other";
      const assigned = assignments[site.zone_id] ? "site-marker-assigned" : "";
      const marker = L.marker([site.latitude, site.longitude], {
        alt: site.zone_name,
        icon: L.divIcon({
          className: `site-marker ${tone} ${assigned}`,
          html: `<span>${site.rank}</span>`,
          iconSize: [27, 27],
          iconAnchor: [13.5, 13.5],
        }),
      }).addTo(markerLayer);
      const element = marker.getElement();
      element.setAttribute("aria-label", `Inspect ${site.zone_name}`);
      element.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelect(site.zone_id);
        }
      });
      marker.on("click", () => onSelect(site.zone_id));
      markersRef.current.set(site.zone_id, marker);
    }
    if (!hasFitted.current) {
      fitSites();
      hasFitted.current = true;
    }
    return () => markerLayer.remove();
  }, [locations, onSelect, assignments]);

  useEffect(() => {
    for (const [id, marker] of markersRef.current) {
      const selected = id === selectedId;
      marker.setZIndexOffset(selected ? 1000 : 0);
      marker.getElement().classList.toggle("site-marker-selected", selected);
      marker.getElement().setAttribute("aria-pressed", String(selected));
    }
  }, [selectedId, locations, assignments]);

  useEffect(() => {
    const point = locations.find(({ zone_id }) => zone_id === selectedId);
    if (!point || radius === 0) return undefined;
    const circle = L.circle([point.latitude, point.longitude], {
      radius,
      color: "#146953",
      fillOpacity: 0.12,
      dashArray: "5 4",
      weight: 1.5,
      interactive: false,
    }).addTo(mapRef.current);
    return () => circle.remove();
  }, [locations, selectedId, radius]);

  return (
    <div className="map-frame">
      <div className="leaflet-view" ref={container} aria-label="Map of Chennai study sites" />
      <div className="map-controls" aria-label="Map controls">
        <button type="button" aria-label="Zoom in" onClick={() => mapRef.current.zoomIn()}><Plus size={17} /></button>
        <button type="button" aria-label="Zoom out" onClick={() => mapRef.current.zoomOut()}><Minus size={17} /></button>
        <button type="button" aria-label="Fit study sites" onClick={fitSites}><Crosshair size={16} /></button>
      </div>
    </div>
  );
}
