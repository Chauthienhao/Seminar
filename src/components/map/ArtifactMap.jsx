import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Circle, MapContainer, Marker, Polyline, Polygon, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet';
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
  MUSEUM_BOUNDS,
  MUSEUM_CENTER,
  MUSEUM_FOCUS_ZOOM,
  MUSEUM_MAX_ZOOM,
  MUSEUM_MIN_ZOOM,
  MUSEUM_ZOOM_STEP,
  TILE_MAX_ZOOM,
} from './museumMapConfig.mjs';
import {
  OUTSIDE_MUSEUM,
  TILE_ATTRIBUTION,
  TILE_URL,
  VISITOR_DEFAULT_ICON,
  VISITOR_SELECTED_ICON,
  updateMuseumLimits,
} from './museumMapLeaflet.js';
import { pick, useLang } from '../../lib/i18n.jsx';

const EMPTY_POIS = [];
const MAX_GPS_ACCURACY_METERS = 50;
const LOCATION_ICON = L.divIcon({
  className: 'artifact-map-user-location',
  html: '<span class="artifact-map-user-location-dot"></span>',
  iconSize: [40, 40],
  iconAnchor: [20, 20],
});

function focusArtifacts(map, points) {
  if (!points.length) {
    map.setView(MUSEUM_CENTER, map.getMinZoom(), { animate: false });
  } else if (points.length === 1) {
    map.setView(points[0], Math.max(map.getMinZoom(), MUSEUM_FOCUS_ZOOM), { animate: false });
  } else {
    map.fitBounds(L.latLngBounds(points), {
      padding: [36, 36], maxZoom: Math.max(map.getMinZoom(), MUSEUM_FOCUS_ZOOM), animate: false,
    });
  }
}

function FitArtifactBounds({ points }) {
  const map = useMap();
  useEffect(() => {
    updateMuseumLimits(map);
    focusArtifacts(map, points);
  }, [map, points]);

  useEffect(() => {
    const onResize = () => updateMuseumLimits(map);
    map.on('resize', onResize);
    if (typeof ResizeObserver === 'undefined') return () => map.off('resize', onResize);
    const observer = new ResizeObserver(() => {
      map.invalidateSize({ pan: false });
      updateMuseumLimits(map);
    });
    observer.observe(map.getContainer());
    return () => {
      observer.disconnect();
      map.off('resize', onResize);
    };
  }, [map]);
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

function GpsMarker({ location, poiPoints, poiSignature }) {
  const map = useMap();
  const gpsCentered = useRef(false);
  const focusedPoiSignature = useRef(null);

  const fitLocationAndPois = () => {
    if (!location) return;
    if (!poiPoints.length) {
      map.setView([location.lat, location.lng], Math.max(map.getMinZoom(), 16), { animate: false });
      return;
    }
    map.fitBounds(L.latLngBounds([[location.lat, location.lng], ...poiPoints]), {
      padding: [96, 96],
      maxZoom: Math.max(map.getMinZoom(), MUSEUM_FOCUS_ZOOM),
      animate: false,
    });
  };

  useEffect(() => {
    if (!location) return;
    if (!gpsCentered.current || focusedPoiSignature.current !== poiSignature) {
      fitLocationAndPois();
      focusedPoiSignature.current = poiSignature;
      gpsCentered.current = true;
    }
  }, [location, map, poiPoints, poiSignature]);

  useEffect(() => {
    if (!location) return undefined;
    const keepGpsVisible = () => {
      if (!map.getBounds().contains([location.lat, location.lng])) fitLocationAndPois();
    };
    map.on('zoomend', keepGpsVisible);
    return () => map.off('zoomend', keepGpsVisible);
  }, [location, map, poiPoints, poiSignature]);

  if (!location) return null;
  return <>
    <Circle
      center={[location.lat, location.lng]}
      radius={location.accuracy}
      pathOptions={{ color: '#2878ce', fillColor: '#2878ce', fillOpacity: 0.15, weight: 1 }}
    />
    <Marker position={[location.lat, location.lng]} icon={LOCATION_ICON} title="Vị trí của bạn" zIndexOffset={2000} />
  </>;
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
        // Move the card within the map instead of allowing Leaflet autoPan to
        // move the viewport beyond maxBounds for a marker near an edge.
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
        {display?.displaced && <Polyline
          positions={[[poi.lat, poi.lng], position]}
          pathOptions={{ color: '#435363', opacity: 0.75, weight: 2 }}
          interactive={false}
        />}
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
  // The signature consists only of unique coordinate values. Selecting a marker
  // or receiving a reordered response never refits.
  const points = useMemo(() => signature ? signature.split('|').map(pair => pair.split(',').map(Number)) : [], [signature]);
  const [selectedId, setSelectedId] = useState(null);
  const [location, setLocation] = useState(null);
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

  return (
    <section className="artifact-map" style={{ height }} aria-label={t('map.ariaLabel')} aria-busy={loading}>
      <MapContainer center={MUSEUM_CENTER} zoom={MUSEUM_MIN_ZOOM}
        minZoom={MUSEUM_MIN_ZOOM} maxZoom={MUSEUM_MAX_ZOOM}
        zoomSnap={MUSEUM_ZOOM_STEP} zoomDelta={MUSEUM_ZOOM_STEP}
        maxBounds={MUSEUM_BOUNDS} maxBoundsViscosity={1} bounceAtZoomLimits={false} touchZoom="center"
        className="artifact-map-canvas"
        style={{ height: '100%', width: '100%' }} scrollWheelZoom>
        <TileLayer url={TILE_URL}
          maxNativeZoom={TILE_MAX_ZOOM} maxZoom={Infinity} bounds={MUSEUM_BOUNDS} noWrap
          attribution={TILE_ATTRIBUTION} />
        <Polygon positions={OUTSIDE_MUSEUM} stroke={false} fillColor="#edf0eb" fillOpacity={1}
          fillRule="evenodd" interactive={false} />
        <FitArtifactBounds points={points} />
        <MuseumPopupBounds />
        <GpsTracker
          tracking
          onLocation={handleGpsPosition}
          onError={handleGpsError}
        />
        <GpsMarker location={location} poiPoints={points} poiSignature={signature} />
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
