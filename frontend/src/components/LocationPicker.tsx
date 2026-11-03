"use client";

import { useEffect, useRef, useState } from "react";
import {
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  type MapMouseEvent,
} from "maplibre-gl";
import { GeocoderAutocomplete } from "@geoapify/geocoder-autocomplete";
import "maplibre-gl/dist/maplibre-gl.css";
import "@geoapify/geocoder-autocomplete/styles/minimal.css";

export type ConfirmedLocation = {
  latitude: number;
  longitude: number;
  address: string;
  location_confirmed: true;
};

type DraftLocation = {
  latitude: number;
  longitude: number;
  address: string;
};

type LocationPickerProps = {
  onConfirm: (location: ConfirmedLocation) => void;
  onClear: () => void;
  confirmed: ConfirmedLocation | null;
  helperText?: string;
  lockedHelperText?: string;
};

const API_KEY = process.env.NEXT_PUBLIC_GEOAPIFY_API_KEY || "";
const DEFAULT_CENTER: [number, number] = [19.0402, 47.4979];
const DEFAULT_ZOOM = 3;

function buildRasterStyle(apiKey: string) {
  return {
    version: 8 as const,
    sources: {
      "geoapify-raster": {
        type: "raster" as const,
        tiles: [
          `https://maps.geoapify.com/v1/tile/osm-carto/{z}/{x}/{y}.png?apiKey=${apiKey}`,
        ],
        tileSize: 256,
        attribution:
          'Powered by <a href="https://www.geoapify.com/" target="_blank">Geoapify</a> | © OpenStreetMap contributors',
      },
    },
    layers: [
      {
        id: "geoapify-raster",
        type: "raster" as const,
        source: "geoapify-raster",
        minzoom: 0,
        maxzoom: 20,
      },
    ],
  };
}

export default function LocationPicker({
  onConfirm,
  onClear,
  confirmed,
  helperText = "Search or tap the map to select the location of the service, then submit to confirm.",
  lockedHelperText = "Location locked. Send a chat reply to continue.",
}: LocationPickerProps) {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const autocompleteRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markerRef = useRef<Marker | null>(null);
  const geocoderRef = useRef<GeocoderAutocomplete | null>(null);
  const lockedRef = useRef(false);
  const confirmedRef = useRef(confirmed);
  const [draft, setDraft] = useState<DraftLocation | null>(null);
  const [locked, setLocked] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);

  useEffect(() => {
    confirmedRef.current = confirmed;
  }, [confirmed]);

  useEffect(() => {
    lockedRef.current = locked;
  }, [locked]);

  useEffect(() => {
    if (confirmed) {
      setDraft({
        latitude: confirmed.latitude,
        longitude: confirmed.longitude,
        address: confirmed.address,
      });
      setLocked(true);
    }
  }, [confirmed]);

  useEffect(() => {
    const mapEl = mapContainerRef.current;
    const autocompleteEl = autocompleteRef.current;
    if (!mapEl || !autocompleteEl) return;

    if (!API_KEY) {
      setGeoError("Missing NEXT_PUBLIC_GEOAPIFY_API_KEY.");
      return;
    }

    // Prevent duplicate autocomplete inputs from React Strict Mode remounts.
    autocompleteEl.innerHTML = "";
    mapEl.innerHTML = "";

    let cancelled = false;

    const map = new MapLibreMap({
      container: mapEl,
      style: buildRasterStyle(API_KEY),
      center: DEFAULT_CENTER,
      zoom: DEFAULT_ZOOM,
    });
    map.addControl(new NavigationControl({ showCompass: false }), "top-right");
    mapRef.current = map;

    const resizeMap = () => {
      if (!cancelled) map.resize();
    };
    map.on("load", resizeMap);
    requestAnimationFrame(resizeMap);
    const resizeObserver =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => resizeMap())
        : null;
    resizeObserver?.observe(mapEl);

    const placeMarker = (longitude: number, latitude: number) => {
      if (!markerRef.current) {
        markerRef.current = new Marker({ color: "#0064b9" })
          .setLngLat([longitude, latitude])
          .addTo(map);
      } else {
        markerRef.current.setLngLat([longitude, latitude]);
      }
    };

    const applyLocation = (
      longitude: number,
      latitude: number,
      address: string
    ) => {
      if (cancelled || lockedRef.current) return;
      placeMarker(longitude, latitude);
      map.easeTo({ center: [longitude, latitude], zoom: 15 });
      setDraft({ latitude, longitude, address });
      geocoderRef.current?.setValue(address);
      setGeoError(null);
    };

    const reverseGeocode = async (latitude: number, longitude: number) => {
      const url =
        `https://api.geoapify.com/v1/geocode/reverse?lat=${latitude}` +
        `&lon=${longitude}&apiKey=${API_KEY}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error("Reverse geocoding failed.");
      const data = await res.json();
      const feature = data?.features?.[0];
      const address =
        feature?.properties?.formatted ||
        `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
      applyLocation(longitude, latitude, address);
    };

    const geocoder = new GeocoderAutocomplete(autocompleteEl, API_KEY, {
      placeholder: "Search for an address...",
      lang: "en",
      debounceDelay: 200,
    });
    geocoderRef.current = geocoder;

    geocoder.on("select", (location) => {
      if (!location || lockedRef.current || cancelled) return;
      const latitude = location.properties?.lat;
      const longitude = location.properties?.lon;
      const address = location.properties?.formatted;
      if (
        typeof latitude !== "number" ||
        typeof longitude !== "number" ||
        !address
      ) {
        return;
      }
      applyLocation(longitude, latitude, address);
    });

    map.on("click", (event: MapMouseEvent) => {
      if (lockedRef.current || cancelled) return;
      void reverseGeocode(event.lngLat.lat, event.lngLat.lng).catch(() => {
        setGeoError("Could not resolve that map position.");
      });
    });

    const existing = confirmedRef.current;
    if (existing) {
      placeMarker(existing.longitude, existing.latitude);
      map.jumpTo({
        center: [existing.longitude, existing.latitude],
        zoom: 15,
      });
      geocoder.setValue(existing.address);
    } else if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (position) => {
          if (cancelled || lockedRef.current) return;
          const { latitude, longitude } = position.coords;
          map.easeTo({ center: [longitude, latitude], zoom: 15 });
          void reverseGeocode(latitude, longitude).catch(() => {
            setGeoError(
              "Located you on the map, but could not resolve the address. Tap the map or search."
            );
          });
        },
        () => {
          /* Keep default view when permission is denied */
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
      );
    }

    map.on("error", () => {
      if (!cancelled) {
        setGeoError("Map tiles failed to load. Check the Geoapify API key.");
      }
    });

    return () => {
      cancelled = true;
      resizeObserver?.disconnect();
      try {
        geocoder.destroy();
      } catch {
        /* ignore */
      }
      geocoderRef.current = null;
      markerRef.current = null;
      map.remove();
      mapRef.current = null;
      autocompleteEl.innerHTML = "";
      mapEl.innerHTML = "";
    };
  }, []);

  useEffect(() => {
    const canvas = mapRef.current?.getCanvas();
    if (canvas) {
      canvas.style.pointerEvents = locked ? "none" : "auto";
      canvas.style.opacity = locked ? "0.92" : "1";
    }
  }, [locked]);

  const handleSubmit = () => {
    if (!draft?.address) return;
    const location: ConfirmedLocation = {
      latitude: draft.latitude,
      longitude: draft.longitude,
      address: draft.address,
      location_confirmed: true,
    };
    setLocked(true);
    onConfirm(location);
  };

  const handleChange = () => {
    setLocked(false);
    onClear();
  };

  return (
    <div className="mt-3 flex w-full max-w-[480px] flex-col rounded-[20px] border border-slate-200/70 bg-white p-3 shadow-sm">
      <div className="mb-2 text-[13px] font-medium text-slate-600">
        {locked ? lockedHelperText : helperText}
      </div>

      <div
        ref={autocompleteRef}
        className={`relative z-20 mb-2 min-h-[42px] ${locked ? "pointer-events-none opacity-70" : ""}`}
      />

      <div
        ref={mapContainerRef}
        className="location-picker-map w-full overflow-hidden rounded-[14px] border border-slate-200/60"
      />

      {draft?.address && (
        <p className="mt-2 text-[13px] leading-snug text-slate-700">
          {draft.address}
        </p>
      )}

      {geoError && (
        <p className="mt-2 text-[12px] text-red-600">{geoError}</p>
      )}

      <div className="mt-3 flex items-center gap-2">
        {!locked ? (
          <button
            type="button"
            onClick={handleSubmit}
            disabled={!draft?.address}
            className="rounded-lg bg-[#0064b9] px-4 py-2 text-[13px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-[#98BCEB]"
          >
            Submit location
          </button>
        ) : (
          <>
            <span className="rounded-lg bg-emerald-50 px-3 py-2 text-[13px] font-semibold text-emerald-700">
              Location confirmed
            </span>
            <button
              type="button"
              onClick={handleChange}
              className="rounded-lg px-3 py-2 text-[13px] font-medium text-slate-600 hover:bg-slate-100"
            >
              Change
            </button>
          </>
        )}
      </div>
    </div>
  );
}
