import { useEffect, useRef, useState } from 'react'
import { api } from './api'

let mapsScriptPromise

function loadGoogleMaps(apiKey) {
  if (window.google?.maps) return Promise.resolve(window.google.maps)
  if (mapsScriptPromise) return mapsScriptPromise

  mapsScriptPromise = new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(apiKey)}&v=weekly`
    script.async = true
    script.defer = true
    script.onload = () => {
      if (window.google?.maps) resolve(window.google.maps)
      else reject(new Error('Google Maps loaded without its mapping library.'))
    }
    script.onerror = () => reject(new Error('Google Maps could not be loaded. Check the API key and enabled APIs.'))
    document.head.appendChild(script)
  })
  return mapsScriptPromise
}

function infoContent(maps, title, detail) {
  const content = document.createElement('div')
  const heading = document.createElement('strong')
  heading.textContent = title
  content.appendChild(heading)
  if (detail) {
    const description = document.createElement('div')
    description.textContent = detail
    content.appendChild(description)
  }
  return content
}

function mapsSearchUrl(name) {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${name}, Tamil Nadu, India`)}`
}

export default function GoogleMap({ initialDestination }) {
  const [destinations, setDestinations] = useState([])
  const [activeDestination, setActiveDestination] = useState(initialDestination)
  const apiKey = (import.meta.env.VITE_GOOGLE_MAPS_API_KEY || '').trim()
  const [destinationPoints, setDestinationPoints] = useState({})
  const [attractionPoints, setAttractionPoints] = useState({})
  const [routeDestinations, setRouteDestinations] = useState([])
  const [loading, setLoading] = useState(true)
  const [geocoding, setGeocoding] = useState(false)
  const [attractionsReady, setAttractionsReady] = useState(false)
  const [mapsReady, setMapsReady] = useState(false)
  const [routing, setRouting] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const mapElement = useRef(null)
  const mapRef = useRef(null)
  const mapsRef = useRef(null)
  const destinationMarkers = useRef([])
  const attractionMarkers = useRef([])
  const directionsRenderer = useRef(null)

  useEffect(() => setActiveDestination(initialDestination), [initialDestination])

  useEffect(() => {
    let active = true
    setLoading(true)
    api('/destinations')
      .then((items) => {
        if (!active) return
        setDestinations(items)
        if (!apiKey) {
          setNotice('Interactive maps need a Google Maps browser key. Destination search links remain available below.')
        }
      })
      .catch((requestError) => { if (active) setError(requestError.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [apiKey])

  useEffect(() => {
    if (!apiKey || loading || !mapElement.current) return undefined
    let cancelled = false
    loadGoogleMaps(apiKey).then((maps) => {
      if (cancelled || !mapElement.current) return
      mapsRef.current = maps
      mapRef.current = new maps.Map(mapElement.current, {
        center: { lat: 11, lng: 78 },
        zoom: 7,
        mapTypeControl: false,
        streetViewControl: false,
      })
      setMapsReady(true)
    }).catch((mapError) => { if (!cancelled) setError(mapError.message) })
    return () => {
      cancelled = true
      destinationMarkers.current.forEach((marker) => marker.setMap(null))
      attractionMarkers.current.forEach((marker) => marker.setMap(null))
      directionsRenderer.current?.setMap(null)
      destinationMarkers.current = []
      attractionMarkers.current = []
      mapRef.current = null
      mapsRef.current = null
    }
  }, [apiKey, loading])

  useEffect(() => {
    const maps = mapsRef.current
    const map = mapRef.current
    if (!maps || !map || !destinations.length) return undefined
    let cancelled = false
    const geocoder = new maps.Geocoder()
    const points = {}
    const bounds = new maps.LatLngBounds()
    destinationMarkers.current.forEach((marker) => marker.setMap(null))
    destinationMarkers.current = []
    setGeocoding(true)
    setNotice('')
    setError('')

    const locate = (address) => new Promise((resolve, reject) => {
      geocoder.geocode({ address }, (results, status) => {
        if (status === 'OK' && results?.[0]) resolve(results[0].geometry.location)
        else reject(new Error(`Google could not locate ${address}.`))
      })
    })

    const locateDestinations = async () => {
      const failures = []
      for (const destination of destinations) {
        if (cancelled) return
        try {
          const position = await locate(`${destination.name}, Tamil Nadu, India`)
          points[destination.id] = position
          const marker = new maps.Marker({ map, position, title: destination.name })
          marker.addListener('click', () => setActiveDestination(destination.id))
          marker.addListener('click', () => {
            const info = new maps.InfoWindow({ content: infoContent(maps, destination.name, 'Tourist destination') })
            info.open({ map, anchor: marker })
          })
          destinationMarkers.current.push(marker)
          bounds.extend(position)
        } catch {
          failures.push(destination.name)
        }
      }
      if (cancelled) return
      setDestinationPoints(points)
      if (Object.keys(points).length) map.fitBounds(bounds)
      if (failures.length) setNotice(`Location could not be verified for: ${failures.join(', ')}.`)
      if (!Object.keys(points).length) setError('Google Maps did not return a location for the available destinations.')
      setGeocoding(false)
    }

    locateDestinations()
    return () => { cancelled = true }
  }, [mapsReady, destinations])

  const selectedDestination = destinations.find((destination) => destination.id === activeDestination)

  useEffect(() => {
    const maps = mapsRef.current
    const map = mapRef.current
    if (!maps || !map || !selectedDestination) return undefined
    let cancelled = false
    const geocoder = new maps.Geocoder()
    attractionMarkers.current.forEach((marker) => marker.setMap(null))
    attractionMarkers.current = []
    setAttractionsReady(false)
    setAttractionPoints({})
    const locateAttractions = async () => {
      const failures = []
      const points = {}
      for (const [index, attraction] of (selectedDestination.spots || []).entries()) {
        if (cancelled) return
        try {
          const position = await new Promise((resolve, reject) => {
            geocoder.geocode(
              { address: `${attraction.name}, ${selectedDestination.name}, Tamil Nadu, India` },
              (results, status) => status === 'OK' && results?.[0]
                ? resolve(results[0].geometry.location)
                : reject(new Error('Location not found')),
            )
          })
          if (cancelled) return
          points[index] = position
          const marker = new maps.Marker({
            map,
            position,
            title: attraction.name,
            icon: {
              path: maps.SymbolPath.CIRCLE,
              scale: 5,
              fillColor: '#14503f',
              fillOpacity: 1,
              strokeColor: '#ffffff',
              strokeWeight: 1,
            },
          })
          marker.addListener('click', () => {
            const info = new maps.InfoWindow({ content: infoContent(maps, attraction.name, selectedDestination.name) })
            info.open({ map, anchor: marker })
          })
          attractionMarkers.current.push(marker)
        } catch {
          failures.push(attraction.name)
        }
      }
      if (!cancelled) {
        setAttractionPoints(points)
        setAttractionsReady(true)
        if (failures.length) {
          setNotice(`Some attraction locations were not returned by Google: ${failures.join(', ')}.`)
        }
      }
    }
    locateAttractions()
    return () => { cancelled = true }
  }, [mapsReady, activeDestination, destinations])

  const toggleRouteDestination = (destinationId) => {
    setRouteDestinations((current) => current.includes(destinationId)
      ? current.filter((id) => id !== destinationId)
      : [...current, destinationId])
  }

  const showDirections = () => {
    const maps = mapsRef.current
    const map = mapRef.current
    const locations = routeDestinations.map((id) => destinationPoints[id])
    if (!maps || !map || locations.length < 2 || locations.some((location) => !location)) {
      setError('Select at least two destinations whose locations have loaded.')
      return
    }
    setRouting(true)
    setError('')
    if (!directionsRenderer.current) {
      directionsRenderer.current = new maps.DirectionsRenderer({ suppressMarkers: true })
    }
    directionsRenderer.current.setMap(map)
    new maps.DirectionsService().route({
      origin: locations[0],
      destination: locations[locations.length - 1],
      waypoints: locations.slice(1, -1).map((location) => ({ location, stopover: true })),
      travelMode: maps.TravelMode.DRIVING,
    }, (result, status) => {
      setRouting(false)
      if (status === 'OK' && result) {
        directionsRenderer.current.setDirections(result)
      } else {
        setError(`Google Maps directions failed (${status}). Check that the Directions API is enabled.`)
      }
    })
  }

  const showOptimizedAttractionRoute = async () => {
    const maps = mapsRef.current
    const map = mapRef.current
    if (!maps || !map || !selectedDestination) return
    setRouting(true)
    setError('')
    try {
      const optimized = await api('/route', { dest: selectedDestination.id, off: [] })
      const locations = [0, ...optimized.seq].map((index) => attractionPoints[index])
      if (locations.length < 2 || locations.some((location) => !location)) {
        throw new Error('Some optimized stops do not have a geocoded location.')
      }
      if (!directionsRenderer.current) {
        directionsRenderer.current = new maps.DirectionsRenderer({ suppressMarkers: true })
      }
      directionsRenderer.current.setMap(map)
      const result = await new Promise((resolve, reject) => {
        new maps.DirectionsService().route({
          origin: locations[0],
          destination: locations[locations.length - 1],
          waypoints: locations.slice(1, -1).map((location) => ({ location, stopover: true })),
          travelMode: maps.TravelMode.DRIVING,
        }, (directions, status) => {
          if (status === 'OK' && directions) resolve(directions)
          else reject(new Error(`Google Maps directions failed (${status}).`))
        })
      })
      directionsRenderer.current.setDirections(result)
    } catch (routeError) {
      setError(routeError.message)
    } finally {
      setRouting(false)
    }
  }

  if (loading) return <div className="card" role="status">Loading map configuration…</div>
  if (error && !destinations.length) return <div className="card error" role="alert">Could not load destinations: {error}</div>

  return (<>
    {!apiKey && <div className="card">
      <h3>Google Maps setup required</h3>
      <p className="mut">{notice}</p>
      <p className="mut">Set <code>VITE_GOOGLE_MAPS_API_KEY</code> in <code>frontend/.env</code>, then restart Vite. Restrict the browser key by website referrer and enable Maps JavaScript, Geocoding, and Directions APIs.</p>
      <div className="map-search-links">{destinations.map((destination) =>
        <a key={destination.id} href={mapsSearchUrl(destination.name)} target="_blank" rel="noreferrer">Find {destination.name} on Google Maps</a>)}</div>
    </div>}
    {apiKey && <div className="card">
      <h3>Destinations and attractions</h3>
      <p className="mut">Google geocodes the destination and attraction names. Select two or more destinations for a route, or map the existing backend-optimized attraction order.</p>
      <div className="map-destination-list">
        {destinations.map((destination) => <label className="chk" key={destination.id}>
          <input type="checkbox" checked={routeDestinations.includes(destination.id)}
            disabled={!destinationPoints[destination.id]}
            onChange={() => toggleRouteDestination(destination.id)} />
          {destination.name}
        </label>)}
      </div>
      <div className="row map-controls">
        <label>Show attractions for<select value={activeDestination} onChange={(event) => setActiveDestination(event.target.value)}>
          {destinations.map((destination) => <option key={destination.id} value={destination.id}>{destination.name}</option>)}
        </select></label>
        <div className="map-route-actions">
          <button className="btn" disabled={geocoding || routing || routeDestinations.length < 2} onClick={showDirections}>
            {routing ? 'Finding route…' : 'Show destination route'}
          </button>
          <button className="btn" disabled={routing || !attractionsReady} onClick={showOptimizedAttractionRoute}>
            {routing ? 'Finding route…' : 'Map optimized attraction route'}
          </button>
        </div>
      </div>
      {geocoding && <p className="mut" role="status">Locating destinations with Google Maps…</p>}
      {notice && <p className="mut" role="status">{notice}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="google-map" ref={mapElement} role="region" aria-label="Google map of Tamil Nadu tourist destinations" />
    </div>}
  </>)
}
