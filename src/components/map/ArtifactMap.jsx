import React, { useEffect, useMemo, useRef, useState } from 'react';
import { MapContainer, Marker, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet';
import { Link } from 'react-router-dom';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import './ArtifactMap.css';
import { mediaUrl } from '../../lib/deploymentUrls.mjs';
import { api } from '../../lib/api.js';
import { getSessionId } from '../../lib/session.js';
import {
  coordinateSignature,
  normalizePois,
  shortDescription,
  spreadOverlappingPoints,
} from './artifactMapData.mjs';
import {
  isInMuseum,
  MUSEUM_CENTER,
  TILE_MAX_ZOOM,
} from './museumMapConfig.mjs';
import {
  TILE_ATTRIBUTION,
  TILE_URL,
  VISITOR_DEFAULT_ICON,
  VISITOR_SELECTED_ICON,
} from './museumMapLeaflet.js';
import { pick, useLang } from '../../lib/i18n.jsx';

const EMPTY_POIS = [];
const MAX_GPS_ACCURACY_METERS = 50;
const MAP_MIN_ZOOM = 3;
const MAP_MAX_ZOOM = 19;
const INITIAL_ZOOM_INCREASE = 1;

function InitialMapView({ locations, loading }) {
  const map = useMap();
  const initialized = useRef(false);
  const userInteracted = useRef(false);

  useEffect(() => {
    const container = map.getContainer();
    const markInteraction = () => {
      userInteracted.current = true;
    };
    const options = { passive: true };
    container.addEventListener('pointerdown', markInteraction, options);
    container.addEventListener('touchstart', markInteraction, options);
    container.addEventListener('wheel', markInteraction, options);
    container.addEventListener('dblclick', markInteraction);
    container.addEventListener('keydown', markInteraction);
    return () => {
      container.removeEventListener('pointerdown', markInteraction, options);
      container.removeEventListener('touchstart', markInteraction, options);
      container.removeEventListener('wheel', markInteraction, options);
      container.removeEventListener('dblclick', markInteraction);
      container.removeEventListener('keydown', markInteraction);
    };
  }, [map]);

  useEffect(() => {
    if (initialized.current || loading) return;
    initialized.current = true;
    if (userInteracted.current) return;
    if (locations.length) {
      map.fitBounds(L.latLngBounds(locations), {
        padding: [50, 50],
        maxZoom: MAP_MAX_ZOOM,
        animate: false,
      });
      map.setZoom(Math.min(MAP_MAX_ZOOM, map.getZoom() + INITIAL_ZOOM_INCREASE), { animate: false });
    } else {
      map.setView(MUSEUM_CENTER, MAP_MIN_ZOOM, { animate: false });
    }
  }, [loading, locations, map]);
  return null;
}

function MapResizeHandler({ targetRef }) {
  const map = useMap();
  useEffect(() => {
    let frame = null;
    const invalidateSize = () => {
      if (frame !== null) cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        frame = null;
        map.invalidateSize({ pan: false });
      });
    };
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(invalidateSize);
    observer?.observe(map.getContainer());
    if (targetRef.current) observer?.observe(targetRef.current);
    window.addEventListener('resize', invalidateSize);
    document.addEventListener('fullscreenchange', invalidateSize);
    invalidateSize();
    return () => {
      if (frame !== null) cancelAnimationFrame(frame);
      observer?.disconnect();
      window.removeEventListener('resize', invalidateSize);
      document.removeEventListener('fullscreenchange', invalidateSize);
    };
  }, [map, targetRef]);
  return null;
}

function ViewAllControl({ locations, t }) {
  const map = useMap();
  const locationsRef = useRef(locations);
  locationsRef.current = locations;

  useEffect(() => {
    const control = L.control({ position: 'topleft' });
    let button = null;
    const viewAll = event => {
      L.DomEvent.stop(event);
      const currentLocations = locationsRef.current;
      if (!currentLocations.length) return;
      map.fitBounds(L.latLngBounds(currentLocations), {
        padding: [50, 50],
        maxZoom: MAP_MAX_ZOOM,
      });
    };
    control.onAdd = () => {
      const container = L.DomUtil.create('div', 'artifact-map-map-controls');
      button = L.DomUtil.create('button', 'artifact-map-control-button artifact-map-icon-control', container);
      button.type = 'button';
      button.title = t('map.viewAll');
      button.setAttribute('aria-label', t('map.viewAll'));
      button.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="12" cy="12" r="7" /><circle cx="12" cy="12" r="2" /><path d="M12 2v3M22 12h-3M12 22v-3M2 12h3" /></svg>';
      L.DomEvent.on(button, 'click', viewAll);
      L.DomEvent.disableClickPropagation(container);
      L.DomEvent.disableScrollPropagation(container);
      return container;
    };
    control.addTo(map);
    return () => {
      if (button) L.DomEvent.off(button, 'click', viewAll);
      control.remove();
    };
  }, [map, t]);
  return null;
}

function GpsTracker({ tracking, onLocation, onError }) {
  const callbacks = useRef({ onLocation, onError });

  useEffect(() => {
    callbacks.current = { onLocation, onError };
  }, [onLocation, onError]);

  useEffect(() => {
    if (!tracking) return undefined;
    if (!navigator.geolocation) {
      callbacks.current.onError({ code: 0, message: 'unsupported' });
      return undefined;
    }

    const watchId = navigator.geolocation.watchPosition(
      ({ coords }) => callbacks.current.onLocation(coords),
      error => callbacks.current.onError(error),
      { enableHighAccuracy: true, maximumAge: 3000, timeout: 15000 },
    );
    return () => navigator.geolocation.clearWatch(watchId);
  }, [tracking]);

  return null;
}

function GpsMarker({ location }) {
  const map = useMap();
  const markerRef = useRef(null);

  useEffect(() => {
    if (!location) return;
    const position = [location.lat, location.lng];
    if (markerRef.current) {
      markerRef.current.setLatLng(position);
      return;
    }
    markerRef.current = L.circleMarker(position, {
      radius: 12,
      color: '#fff',
      weight: 3,
      fillColor: '#1a73e8',
      fillOpacity: 1,
      pane: 'markerPane',
      interactive: false,
    }).addTo(map);
  }, [location, map]);

  useEffect(() => () => {
    if (markerRef.current) map.removeLayer(markerRef.current);
    markerRef.current = null;
  }, [map]);
  return null;
}

function MuseumPopupBounds() {
  const map = useMap();
  useEffect(() => {
    let popup = null;
    let observer = null;
    let positioning = false;
    const fitPopup = () => {
      const element = popup?.getElement();
      if (!element || !popup.isOpen() || positioning) return;
      positioning = true;
      try {
        const size = map.getSize();
        // Keep long content scrollable, including on short landscape screens.
        popup.options.maxHeight = Math.max(60, Math.min(390, size.y - 120));
        popup.options.maxWidth = Math.max(80, Math.min(320, size.x - 64));
        popup.options.minWidth = Math.min(230, popup.options.maxWidth);
        popup.options.offset = L.point(0, 7);
        popup.update();
        const frame = map.getContainer().getBoundingClientRect();
        const rect = element.getBoundingClientRect();
        const left = frame.left + 12;
        const right = frame.right - 12;
        const top = frame.top + 52;
        const bottom = frame.bottom - 12;
        const dx = rect.left < left ? left - rect.left : rect.right > right ? right - rect.right : 0;
        const dy = rect.top < top ? top - rect.top : rect.bottom > bottom ? bottom - rect.bottom : 0;
        // Keep the popup within the map without moving the viewport.
        if (dx || dy) {
          popup.options.offset = L.point(dx, 7 + dy);
          popup.update();
        }
        element.classList.toggle('artifact-map-popup-shifted', Boolean(dx || dy));
      } finally {
        positioning = false;
      }
    };
    const closePopup = () => {
      observer?.disconnect();
      observer = null;
      popup = null;
    };
    const openPopup = event => {
      closePopup();
      popup = event.popup;
      fitPopup();
      if (typeof ResizeObserver !== 'undefined') {
        observer = new ResizeObserver(fitPopup);
        observer.observe(popup.getElement());
      }
    };
    map.on('popupopen', openPopup);
    map.on('popupclose', closePopup);
    map.on('moveend resize', fitPopup);
    return () => {
      closePopup();
      map.off('popupopen', openPopup);
      map.off('popupclose', closePopup);
      map.off('moveend resize', fitPopup);
    };
  }, [map]);
  return null;
}

function ArtifactImage({ artifact }) {
  const [failed, setFailed] = useState(false);
  const { t } = useLang();
  if (!artifact.image_url || failed) {
    return <div className="artifact-map-image-placeholder">{t('map.noImage')}</div>;
  }
  return <img className="artifact-map-image" src={mediaUrl(artifact.image_url)} alt={artifact.title}
    loading="lazy" onError={() => setFailed(true)} />;
}

/** Popup của một POI: tên điểm, phòng, mã QR; chọn được từng hiện vật nếu POI có nhiều hiện vật. */
function PoiPopup({ poi }) {
  const { lang, t } = useLang();
  const [artifactId, setArtifactId] = useState(poi.artifacts[0]?.id ?? null);
  const artifact = poi.artifacts.find(item => item.id === artifactId) ?? poi.artifacts[0] ?? null;
  const description = shortDescription(artifact ? artifact.description : poi.description);
  return (
    <article className="artifact-map-popup" data-poi-id={poi.id}>
      <h3>{poi.title}</h3>
      {poi.artifacts.length > 1 && <label className="artifact-map-artifact-label">
        {t('map.artifactsHere', { count: poi.artifacts.length })}
        <select className="artifact-map-artifact-select" value={artifact.id}
          onChange={event => setArtifactId(event.target.value)}>
          {poi.artifacts.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select>
      </label>}
      {artifact && <ArtifactImage key={artifact.id + ':' + artifact.image_url} artifact={artifact} />}
      <dl className="artifact-map-facts">
        <div><dt>{t('map.poiCode')}</dt><dd>{poi.code || t('map.noCode')}</dd></div>
        <div><dt>{t('map.room')}</dt><dd>{pick(poi.room, 'name', lang) || t('map.noRoom')}</dd></div>
      </dl>
      <p className="artifact-map-description">{description || t('map.noDescription')}</p>
      {artifact
        ? <Link className="artifact-map-details-link" to={'/hien-vat/' + encodeURIComponent(artifact.id)}>{t('map.viewDetails')}</Link>
        : <Link className="artifact-map-details-link" to={'/diem/' + encodeURIComponent(poi.code)}>{t('map.viewPoi')}</Link>}
    </article>
  );
}

function PoiMarker({ poi, position, selectedId, onSelect }) {
  const markerRef = useRef(null);
  const selected = selectedId === poi.id;
  useEffect(() => {
    const element = markerRef.current?.getElement();
    if (!element) return;
    // DOM attributes preserve arbitrary database IDs without interpolating HTML.
    element.setAttribute('data-poi-id', poi.id);
    element.setAttribute('data-poi-lat', String(poi.lat));
    element.setAttribute('data-poi-lng', String(poi.lng));
  }, [poi.id, poi.lat, poi.lng, selected]);
  return (
    <Marker ref={markerRef} position={position} title={poi.title}
      alt={poi.title} icon={selected ? VISITOR_SELECTED_ICON : VISITOR_DEFAULT_ICON}
      zIndexOffset={selected ? 1000 : 0}
      eventHandlers={{ click: () => onSelect(poi.id) }}>
      <Tooltip className="artifact-map-tooltip" direction="auto">{poi.title}</Tooltip>
      <Popup minWidth={230} maxWidth={320} maxHeight={390} autoPan={false}>
        <PoiPopup poi={poi} />
      </Popup>
    </Marker>
  );
}

function SpreadPoiMarkers({ pois, selectedId, onSelect }) {
  const map = useMap();
  const [positions, setPositions] = useState({});

  useEffect(() => {
    const updatePositions = () => {
      const spread = spreadOverlappingPoints(pois.map(poi => {
        const point = map.latLngToContainerPoint([poi.lat, poi.lng]);
        return { id: poi.id, x: point.x, y: point.y };
      }));
      setPositions(Object.fromEntries(spread.map(point => [point.id, {
        position: map.containerPointToLatLng([point.displayX, point.displayY]),
        displaced: point.displaced,
      }])));
    };

    updatePositions();
    map.on('zoomend moveend resize', updatePositions);
    return () => map.off('zoomend moveend resize', updatePositions);
  }, [map, pois]);

  return <>
    {pois.map(poi => {
      const display = positions[poi.id];
      const position = display?.position ?? [poi.lat, poi.lng];
      return <React.Fragment key={poi.id}>
        <PoiMarker poi={poi} position={position} selectedId={selectedId} onSelect={onSelect} />
      </React.Fragment>;
    })}
  </>;
}

/**
 * Display-only map: mỗi điểm tham quan (POI) có GPS là một ghim.
 * Its parent owns API requests; detail links use the app router.
 */
export default function ArtifactMap({ pois = EMPTY_POIS, loading = false, error = null, onRetry, height = '100%' }) {
  const { lang, t } = useLang();
  const normalized = useMemo(() => normalizePois(pois, lang).filter(isInMuseum), [pois, lang]);
  const signature = coordinateSignature(normalized);
  const points = useMemo(() => signature ? signature.split('|').map(pair => pair.split(',').map(Number)) : [], [signature]);
  const [location, setLocation] = useState(null);
  const locations = useMemo(
    () => location ? [[location.lat, location.lng], ...points] : points,
    [location, points],
  );
  const [selectedId, setSelectedId] = useState(null);
  const [gpsErrorMessage, setGpsErrorMessage] = useState('');
  const [audioMessage, setAudioMessage] = useState('');
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [playing, setPlaying] = useState(false);
  const audioRef = useRef(null);
  const pendingAudioRef = useRef(null);
  const playedPoiIdsRef = useRef(new Set());
  const checkingRef = useRef(false);
  const lastCheckRef = useRef(0);
  const requestIdRef = useRef(0);

  useEffect(() => {
    if (selectedId !== null && !normalized.some(item => item.id === selectedId)) setSelectedId(null);
  }, [normalized, selectedId]);

  const logGeofencePlay = pending => {
    api.logPlay({
      artifact_id: pending.artifactId,
      session_id: getSessionId(),
      trigger_method: 'GEOFENCE',
      language_played: pending.languagePlayed,
    }).catch(() => {
      // Analytics failures must not interrupt audio playback.
    });
  };

  const playPendingAudio = async () => {
    const pending = pendingAudioRef.current;
    if (!pending) return;

    try {
      await pending.audio.play();
      setPlaying(true);
      setAudioBlocked(false);
      setAudioMessage(t('map.audioPlaying', { poi: pending.poiTitle }));
      if (!playedPoiIdsRef.current.has(pending.poiId)) {
        playedPoiIdsRef.current.add(pending.poiId);
        logGeofencePlay(pending);
      }
    } catch (playError) {
      setPlaying(false);
      setAudioBlocked(true);
      setAudioMessage(playError?.name === 'NotAllowedError'
        ? t('map.audioTapToPlay')
        : t('map.audioFailed'));
    }
  };

  const handleGpsPosition = async coords => {
    const current = {
      lat: coords.latitude,
      lng: coords.longitude,
      accuracy: coords.accuracy,
    };
    setLocation(current);
    setGpsErrorMessage('');

    if (current.accuracy > MAX_GPS_ACCURACY_METERS) {
      return;
    }
    if (checkingRef.current || Date.now() - lastCheckRef.current < 5000) return;

    checkingRef.current = true;
    lastCheckRef.current = Date.now();
    const requestId = ++requestIdRef.current;
    try {
      const poi = await api.findNearbyPoi(current.lat, current.lng, lang);
      if (requestId !== requestIdRef.current) return;
      if (!poi || !isInMuseum(poi) || !poi.artifacts?.length || playedPoiIdsRef.current.has(poi.id)) {
        return;
      }
      if (pendingAudioRef.current?.poiId === poi.id) return;

      const artifact = await api.getArtifact(poi.artifacts[0].id, lang);
      if (requestId !== requestIdRef.current) return;
      const src = mediaUrl(artifact.translation.audio_url);
      if (!src) throw new Error(t('map.audioFailed'));

      audioRef.current?.pause();
      const audio = new Audio(src);
      audio.preload = 'auto';
      audio.onended = () => {
        setPlaying(false);
        setAudioMessage('');
      };
      audio.onerror = () => {
        setPlaying(false);
        setAudioMessage(t('map.audioFailed'));
      };
      audioRef.current = audio;
      pendingAudioRef.current = {
        audio,
        poiId: poi.id,
        poiTitle: (lang === 'en' && poi.name_en) || poi.name_vi || poi.code,
        artifactId: artifact.id,
        languagePlayed: artifact.translation.language_code,
      };
      await playPendingAudio();
    } catch (playError) {
      if (requestId === requestIdRef.current) {
        setAudioMessage(playError.message || t('map.audioFailed'));
      }
    } finally {
      checkingRef.current = false;
    }
  };

  const handleGpsError = error => {
    const key = error.code === 0
      ? 'gpsUnsupported'
      : error.code === 1
        ? 'gpsPermissionDenied'
        : error.code === 2
          ? 'gpsUnavailable'
          : 'gpsTimeout';
    setGpsErrorMessage(t(`map.${key}`));
  };

  useEffect(() => () => {
    requestIdRef.current += 1;
    audioRef.current?.pause();
  }, []);

  const mapContainerRef = useRef(null);

  return (
    <section ref={mapContainerRef} className="artifact-map" style={{ height }}
      aria-label={t('map.ariaLabel')} aria-busy={loading}>
      <MapContainer center={MUSEUM_CENTER} zoom={MAP_MIN_ZOOM}
        minZoom={MAP_MIN_ZOOM} maxZoom={MAP_MAX_ZOOM}
        zoomSnap={0.25} zoomDelta={0.25}
        zoomControl scrollWheelZoom doubleClickZoom touchZoom dragging
        className="artifact-map-canvas"
        style={{ height: '100%', width: '100%' }}>
        <TileLayer url={TILE_URL}
          maxNativeZoom={TILE_MAX_ZOOM} maxZoom={MAP_MAX_ZOOM}
          attribution={TILE_ATTRIBUTION} />
        <InitialMapView locations={locations} loading={loading} />
        <MapResizeHandler targetRef={mapContainerRef} />
        <ViewAllControl locations={locations} t={t} />
        <MuseumPopupBounds />
        <GpsTracker
          tracking
          onLocation={handleGpsPosition}
          onError={handleGpsError}
        />
        <GpsMarker location={location} />
        <SpreadPoiMarkers pois={normalized} selectedId={selectedId} onSelect={setSelectedId} />
      </MapContainer>
      {gpsErrorMessage && <p className="artifact-map-gps-error" role="alert">{gpsErrorMessage}</p>}
      {(audioMessage || audioBlocked || playing) && <div className="artifact-map-audio-controls">
        {audioMessage && <p className="artifact-map-audio-status" role="status">{audioMessage}</p>}
        <div>
          {audioBlocked && <button type="button" onClick={playPendingAudio}>{t('map.tapToPlay')}</button>}
          {playing && <button type="button" onClick={() => {
            audioRef.current?.pause();
            setPlaying(false);
            setAudioMessage('');
          }}>{t('map.pauseAudio')}</button>}
        </div>
      </div>}
      {loading && <div className="artifact-map-message" role="status">{t('map.loading')}</div>}
      {!loading && error && <div className="artifact-map-message is-error" role="alert">
        <span>{t('map.loadFailed')}</span>
        {typeof onRetry === 'function' && <button type="button" onClick={onRetry}>{t('map.retry')}</button>}
      </div>}
      {!loading && !error && normalized.length === 0 && <div className="artifact-map-message" role="status">
        {t('map.empty')}
      </div>}
    </section>
  );
}
