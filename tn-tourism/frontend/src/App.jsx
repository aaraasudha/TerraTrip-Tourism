import { useEffect, useState } from 'react'
import { api } from './api'
import GoogleMap from './GoogleMap'

const MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const INTERESTS = ['nature', 'adventure', 'photo', 'family', 'culture']
const MODES = { train: 'Train', bus: 'Bus', car: 'Car', bike: 'Two-wheeler' }
const TABS = [['rec', 'Recommend'], ['crowd', 'Crowd forecast'], ['alt', 'Low-crowd alternatives'], ['eco', 'Eco impact'],
  ['route', 'Route optimizer'], ['maps', 'Maps & routes'], ['plan', 'Day-wise itinerary'], ['group', 'Group fit'], ['weather', 'Weather'],
  ['food', 'Food & restaurants'], ['safety', 'Safety alerts'], ['reviews', 'Review insights'], ['simulator', 'What-if simulator'],
  ['accessibility', 'Accessibility'], ['trips', 'My trips'], ['admin', 'Admin'], ['cmp', 'Compare'], ['bud', 'Budget planner']]
const TRAVEL_TYPES = ['solo', 'couple', 'family', 'friends']
const WEATHER_DESTINATIONS = [{ id: 'ooty', name: 'Ooty' }, { id: 'kodai', name: 'Kodaikanal' }, { id: 'yercaud', name: 'Yercaud' }]
const SAVED_TRIPS_KEY = 'terratrip.savedTrips.v1'

const rs = (n) => '₹' + Math.round(n).toLocaleString('en-IN')
const cls = (l) => (l === 'Low' ? '' : l === 'Medium' ? 'md' : 'hi')
const lvl = (c) => (c < 35 ? 'Low' : c < 65 ? 'Medium' : 'High')
const isSavedTrip = (trip) => trip && typeof trip.trip_id === 'string' && trip.trip_id.length > 0 &&
  trip.trip_id.length <= 128 && typeof trip.access_token === 'string' && trip.access_token.length > 0 &&
  trip.access_token.length <= 256 && typeof trip.destination === 'string'
const Pill = ({ c }) => <span className={'pill ' + cls(lvl(c))}>{lvl(c)} crowd · {c}</span>
const Bar = ({ v, c = 'pn' }) => <div className="bar"><i className={c} style={{ width: Math.min(100, Math.max(0, v)) + '%' }} /></div>

/* ---------- views ---------- */
function Recommend({ list, go }) {
  return [...list].sort((a, b) => b.score - a.score).map((x, i) => (
    <div className="card" key={x.id}>
      <div className="row">
        <div><h3>{i === 0 ? 'Best match · ' : ''}{x.name}</h3>
          <span className="mut">{x.tags.join(', ')} · ★ {x.rating} · about {rs(x.trip_cost)} per person</span></div>
        <div className="big">{x.score}<span className="mut" style={{ fontSize: '.9rem' }}>/100</span></div>
      </div>
      <Bar v={x.score} />
      <div className="row"><Pill c={x.crowd} /><span className="mut">{x.match}% interest match</span>
        <button className="btn" onClick={() => go(x.id)}>Plan this trip</button></div>
    </div>
  ))
}

function Crowd({ t, travelDate, months, cur, loading, error }) {
  const [modelStatus, setModelStatus] = useState(null)
  const [prediction, setPrediction] = useState(null)
  const [predictionLoading, setPredictionLoading] = useState(true)
  const [predictionError, setPredictionError] = useState('')
  useEffect(() => {
    let active = true
    api('/crowd/status')
      .then((result) => { if (active) setModelStatus(result) })
      .catch(() => { if (active) setModelStatus(null) })
    return () => { active = false }
  }, [])
  useEffect(() => {
    let active = true
    setPrediction(null); setPredictionError(''); setPredictionLoading(true)
    api('/crowd/predict', {
      dest: t.dest, travel_date: travelDate, weekend: t.weekend, rain: t.rain, holiday: false,
    }).then((result) => { if (active) setPrediction(result) })
      .catch((requestError) => { if (active) setPredictionError(requestError.message) })
      .finally(() => { if (active) setPredictionLoading(false) })
    return () => { active = false }
  }, [t.dest, t.weekend, t.rain, travelDate])
  if (loading) return <div className="card" role="status">Loading crowd forecast…</div>
  if (error) return <div className="card error" role="alert">Could not load crowd forecast: {error}</div>
  if (!months.length) return null
  const best = months.indexOf(Math.min(...months)), peak = months.indexOf(Math.max(...months))
  const predictionClass = prediction?.level === 'Low' ? ''
    : ['Medium', 'Moderate'].includes(prediction?.level) ? 'md' : 'hi'
  const crowdAdvice = prediction?.crowd >= 65
    ? 'Expect busier conditions; consider an early start and allow extra time at popular places.'
    : prediction?.crowd >= 35
      ? 'Moderate visitor activity is possible; check local conditions before setting out.'
      : 'Lower visitor activity is expected; continue to follow local travel and safety guidance.'
  return (
    <>
    <div className="card">
      <div className="row"><div><h3>{cur.name}: prediction for {travelDate}</h3>
        <span className="mut">{modelStatus?.model_available
          ? 'Prediction uses the available Scikit-learn model.'
          : 'No trained model is available; this result uses the existing rule-based fallback.'}</span></div>
        {prediction && <span className={'pill ' + predictionClass}>{prediction.level} crowd · {prediction.crowd}/100</span>}
      </div>
      {predictionLoading && <p className="mut" role="status">Predicting crowd level…</p>}
      {predictionError && <p className="error" role="alert">Could not load date prediction: {predictionError}</p>}
      {prediction && <p className="mut">
        Source: {prediction.source === 'scikit_learn' ? 'Scikit-learn model' : 'Rule-based fallback'}
        {prediction.confidence != null && ` · Model confidence: ${Math.round(prediction.confidence * 100)}%`}
        {' · '}{crowdAdvice}
      </p>}
    </div>
    <div className="card">
      <div className="row"><div><h3>{cur.name}: expected crowd by month</h3>
        <span className="mut">
          {modelStatus?.model_available
            ? 'Inputs: destination, date, season, weekend, weather, holidays, and historical visitors (Scikit-learn)'
            : 'Inputs: season, weekend, and weather (rule-based fallback: no genuine visitor model configured)'}
        </span></div><Pill c={cur.crowd} /></div>
      <div className="months">{months.map((c, i) => (
        <div key={i} className={i === t.month ? 'cur' : ''}><b className={cls(lvl(c))} style={{ height: c + '%' }} />{MN[i]}</div>))}</div>
      <p className="mut">Best visit time: <b>{MN[best]}</b> (crowd {months[best]}). Peak: <b>{MN[peak]}</b>. Tick weekend or rainy weather on the left to run the what-if simulator.</p>
    </div>
    </>
  )
}

function Alternatives({ list, cur, go }) {
  const sim = (x) => x.tags.filter((g) => cur.tags.includes(g)).length
  const others = list.filter((x) => x.id !== cur.id).sort((a, b) => sim(b) - sim(a) || a.crowd - b.crowd)
  return (<>
    <div className="card"><h3>{cur.name} is {cur.level.toLowerCase()} on crowd</h3><Pill c={cur.crowd} />
      <p className="mut">{cur.crowd >= 35 ? 'Similar places with fewer people in the same month:' : 'No switch needed. Similar places for comparison:'}</p></div>
    {others.map((o) => { const dx = cur.crowd - o.crowd; return (
      <div className="card" key={o.id}>
        <div className="row"><div><h3>{o.name}{dx >= 10 && sim(o) ? ' · suggested swap' : ''}</h3>
          <span className="mut">{sim(o)} shared interests · {o.km} km · {rs(o.trip_cost - cur.trip_cost)} vs {cur.name}</span></div><Pill c={o.crowd} /></div>
        <span className="mut">{dx > 0 ? dx + ' points quieter' : dx < 0 ? -dx + ' points busier' : 'same crowd'}</span>
        <button className="btn" style={{ float: 'right' }} onClick={() => go(o.id)}>Switch</button>
      </div>) })}
  </>)
}

function Eco({ cur, t }) {
  const e = cur.eco_score, c = cur.co2[t.mode]
  return (<>
    <div className="two">
      <div className="card"><div className="mut">Eco score</div><div className="big">{e}</div><Bar v={e} c={e >= 60 ? '' : e >= 40 ? 'md' : 'hi'} /><span className="mut">Higher is greener</span></div>
      <div className="card"><div className="mut">CO₂ per person, round trip</div><div className="big">{c.toFixed(0)} kg</div><span className="mut">≈ {(c / 21).toFixed(1)} tree-years to absorb</span></div>
      <div className="card"><div className="mut">Destination sensitivity</div><div className="big">{Math.round(cur.sensitivity * 100)}%</div>
        <span className="mut">{cur.sensitivity > .75 ? 'Eco-sensitive: stay on marked trails' : 'Moderate pressure on local ecology'}</span></div>
    </div>
    <div className="card"><h3>Mode comparison to {cur.name}</h3>
      {Object.keys(MODES).map((m) => (<div key={m}><div className="row"><span>{MODES[m]}{m === t.mode ? ' (selected)' : ''}</span><span className="mut">{cur.co2[m].toFixed(0)} kg</span></div>
        <Bar v={cur.co2[m] / 2} c={m === 'train' || m === 'bus' ? '' : 'md'} /></div>))}
    </div>
  </>)
}

function Route({ t }) {
  const [off, setOff] = useState([]), [r, setR] = useState(null)
  const [loading, setLoading] = useState(true), [error, setError] = useState('')
  useEffect(() => setOff([]), [t.dest])
  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    api('/route', { dest: t.dest, off }).then((result) => { if (active) setR(result) })
      .catch((e) => { if (active) { setR(null); setError(e.message) } })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [t.dest, off])
  if (loading) return <div className="card" role="status">Calculating route…</div>
  if (error) return <div className="card error" role="alert">Could not calculate route: {error}</div>
  if (!r) return null
  const sp = r.spots, on = new Set(r.legs.flatMap((l) => l.path)), rp = []
  r.legs.forEach((l) => l.path.forEach((v, i) => { if (i || !rp.length) rp.push(v) }))
  const toggle = (i) => setOff((o) => (o.includes(i) ? o.filter((x) => x !== i) : [...o, i]))
  return (<>
    <div className="card"><h3>Shortest tour (Dijkstra, computed by the backend)</h3>
      <span className="mut">Tick the places you want to visit. This schematic optimizer uses sample distances; use Maps &amp; routes for Google Maps directions.</span>
      <div style={{ marginTop: 8 }}>{sp.slice(1).map((p, i) => (
        <button key={i} className={'chip ' + (!off.includes(i + 1) ? 'on' : '')} onClick={() => toggle(i + 1)}>{p.name}</button>))}</div></div>
    <div className="two">
      <div className="card"><svg viewBox="0 0 100 100" style={{ width: '100%', maxHeight: 340 }}>
        {r.edges.map(([a, b]) => <line key={a + '-' + b} x1={sp[a].x} y1={sp[a].y} x2={sp[b].x} y2={sp[b].y} stroke="var(--line)" strokeWidth=".8" />)}
        <polyline fill="none" stroke="var(--pine)" strokeWidth="1.6" points={rp.map((v) => sp[v].x + ',' + sp[v].y).join(' ')} />
        {sp.map((p, i) => (<g key={i}>
          <circle cx={p.x} cy={p.y} r={i === 0 ? 3.2 : 2.4} fill={i === 0 ? 'var(--hi)' : on.has(i) ? 'var(--pine)' : 'var(--mut)'} />
          <text x={p.x + 3} y={p.y - 2.5} fontSize="3.4" fill="var(--ink)">{i === 0 ? 'Start' : (r.seq.indexOf(i) >= 0 ? r.seq.indexOf(i) + 1 + '. ' : '') + p.name}</text></g>))}
      </svg></div>
      <div className="card"><div className="big">{r.total_km} km</div><span className="mut">about {r.minutes} min driving at 25 km/h</span>
        {r.legs.map((l, i) => <div className="row" style={{ marginTop: 8 }} key={i}><span>{i + 1}. {l.name}</span><span className="mut">{l.km} km</span></div>)}
        {!r.legs.length && <p className="mut">Select at least one place.</p>}</div>
    </div>
  </>)
}

function Plan({ t, cur, travelType, travelDate, members, weather, onSaved }) {
  const [p, setP] = useState(null), [loading, setLoading] = useState(true), [error, setError] = useState('')
  const [saving, setSaving] = useState(false), [saveError, setSaveError] = useState(''), [saved, setSaved] = useState(false)
  useEffect(() => {
    let active = true
    setLoading(true); setError(''); setSaved(false)
    api('/itinerary', t).then((result) => {
      if (active) setP(result)
    }).catch((e) => {
      if (active) { setP(null); setError(e.message) }
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [t])

  const saveTrip = async () => {
    setSaving(true); setSaveError(''); setSaved(false)
    try {
      const result = await api('/trips', {
        destination: cur.name,
        travel_type: travelType,
        traveller_count: t.travellers,
        budget: t.budget,
        preferences: [...new Set(members.flatMap((member) => member.interests))],
        weather: weather || null,
        routes: null,
        day_wise_itinerary: p.days,
        travel_date: travelDate,
      })
      onSaved({ ...result, destination: cur.name })
      setSaved(true)
    } catch (e) {
      setSaveError(e.message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="card" role="status">Loading itinerary…</div>
  if (error) return <div className="card error" role="alert">Could not load itinerary: {error}</div>
  if (!p) return null
  return (<>
    <div className="card">
      <div className="row"><div><h3>{t.days}-day plan for {cur.name}</h3><Pill c={p.crowd} /></div>
        <button className="btn" onClick={saveTrip} disabled={saving || saved}>{saving ? 'Saving…' : saved ? 'Saved' : 'Save My Trip'}</button></div>
      <span className="mut"> {MN[t.month]} · {t.travellers} traveller{t.travellers > 1 ? 's' : ''}{t.rain ? ' · rain backup on' : ''}</span>
      {saved && <p className="success" role="status">Trip saved. Find its access details in My trips.</p>}
      {saveError && <p className="error" role="alert">{saveError}</p>}
    </div>
    {p.days.map((d) => (<div className="card" key={d.day}><h3>Day {d.day}</h3>
      {d.stops.map((s, i) => <div className="day" key={i}><b>{s.time}</b> · {s.name}</div>)}
      <div className="mut">{d.note}</div></div>))}
  </>)
}

function GroupRecommendations({ results, loading, error, travelType, travellers, go }) {
  if (loading) return <div className="card" role="status">Finding recommendations for your group…</div>
  if (error) return <div className="card error" role="alert">Could not load group recommendations: {error}</div>
  if (!results.length) return <div className="card">No group recommendations available.</div>
  return (<>
    <div className="card"><h3>{travelType[0].toUpperCase() + travelType.slice(1)} trip matches</h3>
      <p className="mut">Scores combine member interests, trip budget, crowd levels, and travel style.</p></div>
    {results.map((place) => <div className="card" key={place.id}>
      <div className="row"><div><h3>{place.name}</h3><span className="mut">{place.tags.join(', ')} · {travellers} travellers</span></div>
        <div className="big">{place.group_score}<span className="mut">/100</span></div></div>
      <div className="row"><Pill c={place.crowd} /><span className="mut">Member interest match: {place.member_interest_match.join('% · ')}%</span>
        <button className="btn" onClick={() => go(place.id)}>Plan this trip</button></div>
      {!!place.recommended_places.length && <div className="recommend-places"><b>Suggested places</b>
        {place.recommended_places.map((spot) => <div className="row" key={spot.name}><span>{spot.name}</span>
          <span className="mut">Group fit {spot.group_score} · member match {spot.member_interest_match.join('% · ')}%</span></div>)}</div>}
    </div>)}
  </>)
}

function Weather({ date, results, loading, refresh }) {
  return (<>
    <div className="card"><div className="row"><div><h3>Weather and activity suggestions</h3>
      <span className="mut">Forecast and rain alternatives for Ooty, Kodaikanal, and Yercaud. Forecasts are available up to 15 days ahead.</span></div>
      <button className="btn" onClick={refresh} disabled={loading}>{loading ? 'Refreshing…' : 'Refresh weather'}</button></div></div>
    <div className="two">{WEATHER_DESTINATIONS.map((destination) => {
      const result = results[destination.id]
      return <div className="card" key={destination.id}>
        <h3>{destination.name}</h3>
        {!result && loading && <p className="mut" role="status">Loading forecast…</p>}
        {!result && !loading && <p className="mut">No forecast loaded.</p>}
        {result && result.error && <p className="error" role="alert">{result.error}</p>}
        {result && result.data && <>
          <div className="big">{result.data.temperature_c.min}–{result.data.temperature_c.max}°C</div>
          <p>{result.data.condition} · {result.data.rain_probability == null ? 'Rain chance unavailable' : `${result.data.rain_probability}% rain chance`}</p>
          <div><b>Suggested activities</b>{result.data.activities.map((item) => <div className="day" key={item}>{item}</div>)}</div>
          {!!result.data.rain_backup.length && <div className="rain-backup"><b>Rain backup</b>
            {result.data.rain_backup.map((item) => <div className="day" key={item}>{item}</div>)}</div>}
        </>}
        <span className="mut">Travel date: {date}</span>
      </div>
    })}</div>
  </>)
}

function FoodRecommendations({ destinationId, destinationName, budget, setBudget, interests }) {
  const [diet, setDiet] = useState('any')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    api('/food/recommendations', {
      destination: destinationId,
      budget,
      diet,
      preferences: interests,
    }).then((data) => { if (active) setResult(data) })
      .catch((e) => { if (active) { setResult(null); setError(e.message) } })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [destinationId, budget, diet, interests])

  return (<>
    <div className="card">
      <div className="row"><div><h3>Food in {destinationName}</h3><span className="mut">Popular local food and nearby listing data</span></div></div>
      <div className="r2">
        <label>Food budget per person (₹)<input type="number" min="1" max="100000" value={budget} onChange={(e) => setBudget(Math.max(1, Number(e.target.value) || 1))} /></label>
        <label>Food preference<select value={diet} onChange={(e) => setDiet(e.target.value)}>
          <option value="any">Any</option><option value="vegetarian">Vegetarian</option><option value="non-vegetarian">Non-vegetarian</option>
        </select></label>
      </div>
    </div>
    {loading && <div className="card" role="status">Finding food recommendations…</div>}
    {error && <div className="card error" role="alert">Could not load food recommendations: {error}</div>}
    {result && <>
      <div className="two">
        <div className="card"><div className="mut">Estimated food expense</div><div className="big">{rs(result.estimated_food_expense_per_day)}</div><span className="mut">per person per day</span></div>
        <div className="card"><div className="mut">Restaurant listing status</div><p>{result.restaurant_location_status}</p></div>
      </div>
      <div className="card"><h3>Recommended foods</h3>
        {!result.recommendations.length && <p className="mut">No food matches the selected budget.</p>}
        {result.recommendations.map((item) => <div className="recommend-places" key={item.name}>
          <div className="row"><div><b>{item.name}</b><span className="mut"> · {item.type}</span></div>
            <span className="pill">{item.budget_tier}</span></div>
          <p className="mut">{item.description} · approx. ₹{item.approximate_price} per person</p>
        </div>)}
      </div>
      <div className="card"><h3>Nearby restaurant locations</h3>
        {!result.restaurant_locations.length && <p className="mut">{result.restaurant_location_status}</p>}
        {result.restaurant_locations.map((location) => <div className="recommend-places" key={`${location.name}-${location.latitude}-${location.longitude}`}>
          <div className="row"><b>{location.name}</b><span className="mut">{location.cuisine || 'Cuisine not listed'} · {location.source}</span></div>
          {location.latitude != null && location.longitude != null && <p className="mut"><a href={`https://www.openstreetmap.org/?mlat=${location.latitude}&mlon=${location.longitude}#map=16/${location.latitude}/${location.longitude}`} target="_blank" rel="noreferrer">View on OpenStreetMap</a></p>}
        </div>)}
      </div>
    </>}
  </>)
}

function TouristSafety({ destinationId, destinationName, date }) {
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    api(`/safety?destination=${encodeURIComponent(destinationId)}&date=${encodeURIComponent(date)}`)
      .then((data) => { if (active) setResult(data) })
      .catch((e) => { if (active) { setResult(null); setError(e.message) } })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [destinationId, date])
  return (<>
    <div className="card"><h3>Safety information for {destinationName}</h3><span className="mut">Weather-linked alerts and verified emergency numbers for India</span></div>
    {loading && <div className="card" role="status">Loading safety information…</div>}
    {error && <div className="card error" role="alert">Could not load safety information: {error}</div>}
    {result && <>
      <div className="two">
        <div className="card"><h3>Weather and alerts</h3>
          {!result.alerts.length && <p className="mut">No verified weather warnings returned.</p>}
          {result.alerts.map((alert) => <div className="recommend-places" key={alert.title}>
            <b>{alert.title}</b><p className="mut">{alert.message}</p><span className="mut">Source: {alert.source}</span>
          </div>)}
          {result.weather?.condition && <p className="mut">{result.weather.condition} · Rain: {result.weather.rain_probability == null ? 'unavailable' : `${result.weather.rain_probability}%`}</p>}
        </div>
        <div className="card"><h3>Emergency contacts</h3>
          {result.emergency_contacts.map((contact) => <div className="row" key={contact.number}><span>{contact.name}</span><b>{contact.number}</b></div>)}
        </div>
      </div>
      <div className="card"><h3>Tourist safety instructions</h3>
        {result.safety_instructions.map((instruction) => <div className="day" key={instruction}>{instruction}</div>)}
        <p className="mut">{result.data_notice}</p>
      </div>
    </>}
  </>)
}

function ReviewInsights({ destinationId, destinationName }) {
  const [target, setTarget] = useState('destination')
  const [targetName, setTargetName] = useState('')
  const [review, setReview] = useState('')
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [submittedSentiment, setSubmittedSentiment] = useState('')

  const loadSummary = async () => {
    setLoading(true); setError('')
    try { setSummary(await api(`/reviews/summary?destination=${encodeURIComponent(destinationId)}&target=${encodeURIComponent(target)}`)) }
    catch (e) { setError(e.message); setSummary(null) }
    finally { setLoading(false) }
  }
  useEffect(() => { loadSummary() }, [destinationId, target])

  const submit = async (event) => {
    event.preventDefault()
    setSubmitting(true); setError(''); setMessage('')
    try {
      const trimmedReview = review.trim()
      const trimmedTargetName = targetName.trim()
      if (trimmedReview.length < 3) throw new Error('Review must contain at least 3 non-whitespace characters.')
      if (target === 'restaurant' && !trimmedTargetName) throw new Error('Restaurant name is required for restaurant reviews.')
      const result = await api('/reviews', { destination: destinationId, target, target_name: trimmedTargetName, review: trimmedReview })
      setSubmittedSentiment(result.sentiment)
      setReview(''); setTargetName(''); setMessage('Review submitted. No artificial review was added.')
      await loadSummary()
    } catch (e) { setError(e.message) }
    finally { setSubmitting(false) }
  }

  return (<>
    <div className="card"><h3>Review insights for {destinationName}</h3>
      <span className="mut">A transparent positive/negative lexicon accounts for negation and emphasis.</span></div>
    <form className="card" onSubmit={submit}>
      <div className="r2">
        <label>Review target<select value={target} onChange={(e) => setTarget(e.target.value)}><option value="destination">Destination</option><option value="restaurant">Restaurant</option></select></label>
        {target === 'restaurant' && <label>Restaurant name<input value={targetName} onChange={(e) => setTargetName(e.target.value)} maxLength="120" required /></label>}
      </div>
      <label>Your review<textarea value={review} onChange={(e) => setReview(e.target.value)} rows="4" minLength="3" maxLength="2000" required placeholder="Describe a real experience…" /></label>
      <button className="btn" disabled={submitting}>{submitting ? 'Submitting…' : 'Submit review'}</button>
      {message && <p className="success" role="status">{message}</p>}
      {submittedSentiment && <p className="success" role="status">Your review was classified as <b>{submittedSentiment}</b>.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </form>
    {loading && <div className="card" role="status">Loading review summary…</div>}
    {summary && <div className="card"><h3>{summary.review_count} submitted review{summary.review_count === 1 ? '' : 's'}</h3>
      <p>{summary.summary}</p>
      <div className="two">
        {Object.entries(summary.sentiment_percentages).map(([label, percentage]) => <div className="card" key={label}><div className="mut">{label}</div><div className="big">{percentage}%</div></div>)}
      </div>
      <div className="two">
        <div><b>Common positive feedback</b>{summary.common_positive_feedback.length ? summary.common_positive_feedback.map((word) => <div className="day" key={word}>{word}</div>) : <p className="mut">No positive feedback yet.</p>}</div>
        <div><b>Common negative feedback</b>{summary.common_negative_feedback.length ? summary.common_negative_feedback.map((word) => <div className="day" key={word}>{word}</div>) : <p className="mut">No negative feedback yet.</p>}</div>
      </div>
      <p className="mut">{summary.sentiment_method}</p>
    </div>}
  </>)
}

function TripSimulator({ t, travelDate, interests }) {
  const [modified, setModified] = useState({
    dest: t.dest, budget: t.budget, days: t.days, travellers: t.travellers,
    travel_date: travelDate, mode: t.mode, interests,
  })
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => setModified((current) => ({ ...current, interests, dest: t.dest, mode: t.mode })), [t.dest, t.mode, interests])

  const simulate = async () => {
    setLoading(true); setError('')
    try {
      const original = {
        dest: t.dest, budget: t.budget, days: t.days, travellers: t.travellers,
        travel_date: travelDate, mode: t.mode, interests,
      }
      setResult(await api('/trips/simulate', { original, modified }))
    } catch (e) { setResult(null); setError(e.message) }
    finally { setLoading(false) }
  }

  const setModifiedField = (key, value) => setModified((current) => ({ ...current, [key]: value }))
  return (<>
    <div className="card"><h3>What-if trip simulator</h3><p className="mut">Changes are isolated to this simulation. Your original trip and saved trips are not modified.</p></div>
    <form className="card" onSubmit={(event) => { event.preventDefault(); simulate() }}>
      <div className="admin-fields">
        <label>Modified budget (₹)<input type="number" min="1" max="100000000" value={modified.budget} onChange={(e) => setModifiedField('budget', Math.max(1, Number(e.target.value) || 1))} required /></label>
        <label>Travel date<input type="date" value={modified.travel_date} onChange={(e) => setModifiedField('travel_date', e.target.value)} required /></label>
        <label>Travellers<input type="number" min="1" max="20" value={modified.travellers} onChange={(e) => setModifiedField('travellers', Math.max(1, Number(e.target.value) || 1))} required /></label>
        <label>Duration (days)<input type="number" min="1" max="60" value={modified.days} onChange={(e) => setModifiedField('days', Math.max(1, Number(e.target.value) || 1))} required /></label>
      </div>
      <button className="btn" disabled={loading || !modified.travel_date}>{loading ? 'Recalculating…' : 'Run simulation'}</button>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
    {result && <div className="two">
      <div className="card"><h3>Original plan</h3><div className="big">{rs(result.original.estimated_total_per_person)}</div><span className="mut">estimated per person</span>
        <p className="mut">Travel {rs(result.original.travel_expense)} · Stay {rs(result.original.stay_expense)} · Food {rs(result.original.food_expense)} · Local {rs(result.original.local_transport_expense)} · Activities {rs(result.original.activities_expense)}</p></div>
      <div className="card"><h3>Modified plan</h3><div className="big">{rs(result.modified.estimated_total_per_person)}</div><span className="mut">estimated per person</span>
        <p className="mut">Travel {rs(result.modified.travel_expense)} · Stay {rs(result.modified.stay_expense)} · Food {rs(result.modified.food_expense)} · Local {rs(result.modified.local_transport_expense)} · Activities {rs(result.modified.activities_expense)}</p></div>
      <div className="card"><h3>Difference</h3>
        {Object.entries(result.difference).map(([key, value]) => <div className="row" key={key}><span>{key.replaceAll('_', ' ')}</span><b>{key === 'crowd' ? value : rs(value)}</b></div>)}
      </div>
    </div>}
  </>)
}

function AccessibilityPlanner({ destinationId, destinationName }) {
  const [requirements, setRequirements] = useState([])
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const toggleRequirement = (requirement) => setRequirements((current) => current.includes(requirement) ? current.filter((item) => item !== requirement) : [...current, requirement])
  useEffect(() => {
    let active = true
    setLoading(true); setError('')
    api('/accessibility/recommendations', { destination: destinationId, requirements })
      .then((data) => { if (active) setResult(data) })
      .catch((e) => { if (active) { setResult(null); setError(e.message) } })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [destinationId, requirements])
  return (<>
    <div className="card"><h3>Accessibility planner for {destinationName}</h3>
      <p className="mut">Facilities are shown only as verified or unknown. Unknown does not mean accessible or inaccessible.</p>
      <div>{['wheelchair', 'parking', 'restrooms', 'routes'].map((requirement) => <button type="button" key={requirement}
        className={'chip ' + (requirements.includes(requirement) ? 'on' : '')}
        onClick={() => toggleRequirement(requirement)}>{requirement}</button>)}</div>
    </div>
    {loading && <div className="card" role="status">Loading accessibility information…</div>}
    {error && <div className="card error" role="alert">Could not load accessibility information: {error}</div>}
    {result && <>
      {!result.destinations.length && <div className="card">No destinations match the selected verified requirements.</div>}
      {result.destinations.map((destination) => <div className="card" key={destination.id}>
        <div className="row"><h3>{destination.name}</h3><span className={'pill ' + (destination.verified ? '' : 'hi')}>{destination.status}</span></div>
        <div className="two">
          {Object.entries(destination.facilities).map(([facility, value]) => <div className="mut" key={facility}>{facility}: <b>{value === true ? 'Verified yes' : value === false ? 'Verified no' : 'Unknown'}</b></div>)}
        </div>
        {destination.parking && <p className="mut">Parking: {destination.parking}</p>}
        {destination.restrooms && <p className="mut">Restrooms: {destination.restrooms}</p>}
        {destination.routes && <p className="mut">Routes: {destination.routes}</p>}
        <p className="mut">Source: {destination.source}</p>
        <p className="mut">{destination.note}</p>
      </div>)}
      <p className="mut">{result.data_notice}</p>
    </>}
  </>)
}

function SavedTrips({ trips, storageError, onRemember }) {
  const [tripId, setTripId] = useState(''), [accessToken, setAccessToken] = useState('')
  const [trip, setTrip] = useState(null), [loading, setLoading] = useState(false), [downloading, setDownloading] = useState(false), [error, setError] = useState('')
  const retrieve = async (id = tripId, token = accessToken) => {
    if (!id.trim() || !token.trim()) { setError('Enter both the trip ID and access token.'); return }
    setLoading(true); setError('')
    try {
      const result = await api(`/trips/${encodeURIComponent(id.trim())}`, undefined, { headers: { 'X-Trip-Access-Token': token.trim() } })
      setTrip(result); setTripId(id); setAccessToken(token)
      onRemember({ trip_id: id.trim(), access_token: token.trim(), destination: result.destination })
    } catch (e) { setTrip(null); setError(e.message) }
    finally { setLoading(false) }
  }
  const download = async () => {
    setDownloading(true); setError('')
    try {
      const blob = await api(`/trips/${encodeURIComponent(tripId.trim())}/pdf`, undefined, {
        headers: { 'X-Trip-Access-Token': accessToken.trim() }, responseType: 'blob',
      })
      const url = URL.createObjectURL(blob), link = document.createElement('a')
      link.href = url; link.download = `terratrip-${tripId.trim()}.pdf`; document.body.appendChild(link); link.click(); link.remove()
      URL.revokeObjectURL(url)
    } catch (e) { setError(e.message) }
    finally { setDownloading(false) }
  }
  return (<>
    <div className="card"><h3>Retrieve a saved trip</h3><p className="mut">Use the trip ID and access token shown when it was saved.</p>
      {storageError && <p className="error" role="alert">{storageError}</p>}
      <label>Trip ID<input value={tripId} onChange={(e) => setTripId(e.target.value)} autoComplete="off" /></label>
      <label>Trip access token<input value={accessToken} onChange={(e) => setAccessToken(e.target.value)} autoComplete="off" /></label>
      <button className="btn" onClick={() => retrieve()} disabled={loading}>{loading ? 'Retrieving…' : 'Retrieve trip'}</button>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
    {!!trips.length && <div className="card"><h3>Saved on this device</h3>{trips.map((saved) => <div className="saved-trip" key={saved.trip_id}>
      <div>{saved.destination} · <code>{saved.trip_id}</code></div>
      <div className="row"><span className="mut">Access token: <code>{saved.access_token}</code></span>
        <button className="btn" onClick={() => retrieve(saved.trip_id, saved.access_token)}>Open</button></div>
    </div>)}</div>}
    {trip && <div className="card"><div className="row"><div><h3>{trip.destination}</h3>
      <span className="mut">{trip.travel_type} · {trip.traveller_count} traveller{trip.traveller_count === 1 ? '' : 's'} · budget ₹{Number(trip.budget).toLocaleString('en-IN')}</span></div>
      <button className="btn" onClick={download} disabled={downloading}>{downloading ? 'Preparing PDF…' : 'Download itinerary PDF'}</button></div>
      {trip.day_wise_itinerary.map((day) => <div key={day.day}><h3>Day {day.day}</h3>
        {day.stops.map((stop, index) => <div className="day" key={index}><b>{stop.time}</b> · {stop.name}</div>)}
        <div className="mut">{day.note}</div></div>)}
    </div>}
  </>)
}

function Admin({ token, setToken }) {
  const [username, setUsername] = useState(''), [password, setPassword] = useState('')
  const [destinations, setDestinations] = useState([]), [form, setForm] = useState(null), [editingId, setEditingId] = useState('')
  const [loading, setLoading] = useState(false), [error, setError] = useState(''), [message, setMessage] = useState('')
  const auth = { Authorization: `Bearer ${token}` }

  const loadDestinations = async () => {
    setLoading(true); setError('')
    try { setDestinations(await api('/admin/destinations', undefined, { headers: auth })) }
    catch (e) { setError(e.message) }
    finally { setLoading(false) }
  }
  useEffect(() => { if (token) loadDestinations() }, [token])

  const login = async (event) => {
    event.preventDefault(); setLoading(true); setError('')
    try {
      const result = await api('/admin/login', { username, password })
      setToken(result.access_token); setPassword(''); setMessage('Admin login successful.')
    } catch (e) { setError(e.message) }
    finally { setLoading(false) }
  }
  const blankForm = () => ({
    id: '', name: '', km: '100', cost: '1000', base: '0.5', eco: '0.5', rating: '4', acc: '3',
    tags: '', spots: '[]', food: '[]', hotels: '[]',
  })
  const beginEdit = (destination) => {
    setEditingId(destination.id)
    setForm({
      id: destination.id, name: destination.name, km: destination.km, cost: destination.cost,
      base: destination.base, eco: destination.eco, rating: destination.rating, acc: destination.acc,
      tags: (destination.tags || []).join(', '),
      spots: JSON.stringify(destination.spots || destination.attractions || [], null, 2),
      food: JSON.stringify(destination.food || [], null, 2), hotels: JSON.stringify(destination.hotels || [], null, 2),
    })
    setMessage('')
  }
  const saveDestination = async (event) => {
    event.preventDefault(); setLoading(true); setError(''); setMessage('')
    try {
      const body = {
        id: form.id.trim(), name: form.name.trim(), km: Number(form.km), cost: Number(form.cost),
        base: Number(form.base), eco: Number(form.eco), rating: Number(form.rating), acc: Number(form.acc),
        tags: form.tags.split(',').map((tag) => tag.trim()).filter(Boolean),
        spots: JSON.parse(form.spots), food: JSON.parse(form.food), hotels: JSON.parse(form.hotels),
      }
      if (![body.km, body.cost, body.base, body.eco, body.rating, body.acc].every(Number.isFinite)) {
        throw new Error('Enter valid numbers for distance, cost, crowd, ecology, rating, and accessibility.')
      }
      await api(editingId ? `/admin/destinations/${encodeURIComponent(editingId)}` : '/admin/destinations',
        body, { method: editingId ? 'PUT' : 'POST', headers: auth })
      setMessage(`Destination ${editingId ? 'updated' : 'created'}.`)
      setForm(null); setEditingId('')
      await loadDestinations()
    } catch (e) { setError(e instanceof SyntaxError ? 'Spots, food, and hotels must each contain valid JSON.' : e.message) }
    finally { setLoading(false) }
  }
  const deleteDestination = async (destination) => {
    if (!window.confirm(`Delete ${destination.name}?`)) return
    setLoading(true); setError(''); setMessage('')
    try {
      await api(`/admin/destinations/${encodeURIComponent(destination.id)}`, undefined, { method: 'DELETE', headers: auth })
      setMessage(`${destination.name} deleted.`); await loadDestinations()
    } catch (e) { setError(e.message) }
    finally { setLoading(false) }
  }

  if (!token) return <div className="card"><h3>Admin login</h3>
    <form className="admin-login" onSubmit={login}>
      <label>Username<input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required /></label>
      <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
      <button className="btn" disabled={loading}>{loading ? 'Signing in…' : 'Sign in'}</button>
    </form>
    {error && <p className="error" role="alert">{error}</p>}
  </div>

  return (<>
    <div className="card"><div className="row"><div><h3>Destination management</h3><span className="mut">Authenticated admin session</span></div>
      <button className="chip" onClick={() => { setToken(''); setDestinations([]); setForm(null) }}>Log out</button></div>
      {message && <p className="success" role="status">{message}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
    <div className="card"><div className="row"><h3>Destinations</h3>
      <button className="btn" onClick={() => { setEditingId(''); setForm(blankForm()); setError(''); setMessage('') }}>Add destination</button></div>
      {loading && <p className="mut" role="status">Loading…</p>}
      {destinations.map((destination) => <div className="row admin-destination" key={destination.id}>
        <span><b>{destination.name}</b> <span className="mut">({destination.id})</span></span>
        <span><button className="chip" onClick={() => beginEdit(destination)}>Edit</button>
          <button className="chip" onClick={() => deleteDestination(destination)} disabled={loading}>Delete</button></span>
      </div>)}
      {!loading && !destinations.length && <p className="mut">No destinations found.</p>}
    </div>
    {form && <form className="card admin-form" onSubmit={saveDestination}>
      <div className="row"><h3>{editingId ? `Edit ${editingId}` : 'New destination'}</h3>
        <button type="button" className="chip" onClick={() => { setForm(null); setError('') }}>Cancel</button></div>
      <div className="admin-fields">
        <label>ID<input value={form.id} onChange={(e) => setForm({ ...form, id: e.target.value })} pattern="[a-z0-9-]{2,60}" required disabled={!!editingId} /></label>
        <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></label>
        {['km', 'cost', 'base', 'eco', 'rating', 'acc'].map((field) => <label key={field}>{field}<input type="number" step="any" value={form[field]}
          onChange={(e) => setForm({ ...form, [field]: e.target.value })} required /></label>)}
        <label>Tags (comma-separated)<input value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} /></label>
      </div>
      {['spots', 'food', 'hotels'].map((field) => <label key={field}>{field} JSON<textarea rows="5" value={form[field]}
        onChange={(e) => setForm({ ...form, [field]: e.target.value })} /></label>)}
      <button className="btn" disabled={loading}>{loading ? 'Saving…' : 'Save destination'}</button>
    </form>}
  </>)
}

function Compare({ list, t }) {
  const [pick, setPick] = useState(['ooty', 'kodai', 'yercaud'])
  const c = list.filter((x) => pick.includes(x.id))
  const toggle = (id) => setPick((p) => (p.includes(id) ? (p.length > 2 ? p.filter((x) => x !== id) : p) : [...p, id]))
  const row = (label, f) => <tr><th>{label}</th>{c.map((x) => <td key={x.id}>{f(x)}</td>)}</tr>
  return (<>
    <div className="card"><span className="mut">Pick destinations to compare</span>
      <div style={{ marginTop: 6 }}>{list.map((x) => <button key={x.id} className={'chip ' + (pick.includes(x.id) ? 'on' : '')} onClick={() => toggle(x.id)}>{x.name}</button>)}</div></div>
    <div className="card" style={{ overflowX: 'auto' }}><table>
      <thead><tr><th></th>{c.map((x) => <th key={x.id}>{x.name}</th>)}</tr></thead>
      <tbody>
        {row('Cost per person per day', (x) => rs(x.cost_pd))}
        {row('Distance from Chennai', (x) => x.km + ' km')}
        {row('Crowd in ' + MN[t.month], (x) => <Pill c={x.crowd} />)}
        {row('Eco score', (x) => x.eco_score)}
        {row('Rating', (x) => '★ ' + x.rating)}
        {row('Accessibility', (x) => '●'.repeat(x.acc) + '○'.repeat(4 - x.acc))}
        {row('Interest match', (x) => x.match + '%')}
        {row('Total trip cost', (x) => rs(x.trip_cost))}
      </tbody></table></div>
  </>)
}

function Budget({ cur, t, foodBudget }) {
  const breakdown = cur.breakdown.map(([name, value]) => [name, name === 'Food' ? foodBudget * t.days : value])
  const total = breakdown.reduce((a, b) => a + b[1], 0), ok = total <= t.budget
  return (<>
    <div className="card"><div className="row"><div><div className="mut">{cur.name} · per person</div><div className="big">{rs(total)}</div></div>
      <span className={'pill ' + (ok ? '' : 'hi')}>{ok ? 'Within budget · ' + rs(t.budget - total) + ' left' : 'Over by ' + rs(total - t.budget)}</span></div>
      <Bar v={(total / t.budget) * 100} c={ok ? '' : 'hi'} />
      <span className="mut">Budget {rs(t.budget)} · group of {t.travellers}: <b>{rs(total * t.travellers)}</b></span></div>
    <div className="card">{breakdown.map(([n, v]) => (<div key={n}><div className="row"><span>{n}</span><span className="mut">{rs(v)}</span></div><Bar v={(v / total) * 100} /></div>))}</div>
  </>)
}

/* ---------- app shell ---------- */
export default function App() {
  const [t, setT] = useState(() => ({ dest: 'ooty', budget: 8000, days: 3, travellers: 2, month: new Date().getMonth(), mode: 'train', interests: ['nature'], weekend: false, rain: false }))
  const [travelType, setTravelType] = useState('couple')
  const [travelDate, setTravelDate] = useState(() => {
    const now = new Date()
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  })
  const [members, setMembers] = useState([{ interests: ['nature'] }, { interests: ['nature'] }])
  const [tab, setTab] = useState('rec'), [list, setList] = useState([]), [months, setMonths] = useState([])
  const [err, setErr] = useState(''), [loading, setLoading] = useState(true), [monthsError, setMonthsError] = useState('')
  const [monthsLoading, setMonthsLoading] = useState(true)
  const [groupResults, setGroupResults] = useState([]), [groupLoading, setGroupLoading] = useState(false), [groupError, setGroupError] = useState('')
  const [weatherResults, setWeatherResults] = useState({}), [weatherLoading, setWeatherLoading] = useState(false), [weatherReload, setWeatherReload] = useState(0)
  const [savedTrips, setSavedTrips] = useState([]), [savedTripsError, setSavedTripsError] = useState('')
  const [savedTripsReady, setSavedTripsReady] = useState(false), [adminToken, setAdminToken] = useState('')
  const [foodBudget, setFoodBudget] = useState(500)
  const set = (k, v) => setT((o) => ({ ...o, [k]: v }))
  const num = (k, lo, hi) => (e) => set(k, Math.min(hi, Math.max(lo, +e.target.value || lo)))
  const go = (id) => { set('dest', id); setTab('plan') }
  const updateTravelType = (type) => {
    setTravelType(type)
    const count = type === 'solo' ? 1 : type === 'couple' ? 2 : Math.max(2, t.travellers)
    set('travellers', count)
    setMembers((current) => Array.from({ length: count }, (_, index) => current[index] || { interests: [...t.interests] }))
  }
  const updateTravellerCount = (event) => {
    const minimum = travelType === 'solo' ? 1 : travelType === 'couple' ? 2 : 2
    const count = Math.min(10, Math.max(minimum, Number(event.target.value) || minimum))
    set('travellers', count)
    setMembers((current) => Array.from({ length: count }, (_, index) => current[index] || { interests: [...t.interests] }))
  }
  const toggleMemberInterest = (memberIndex, interest) => setMembers((current) => current.map((member, index) => index !== memberIndex ? member : ({
    interests: member.interests.includes(interest) ? member.interests.filter((item) => item !== interest) : [...member.interests, interest],
  })))

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(SAVED_TRIPS_KEY)
      if (saved) {
        const parsed = JSON.parse(saved)
        if (!Array.isArray(parsed)) throw new TypeError('Saved trip data must be a list')
        const validTrips = parsed.filter(isSavedTrip)
        if (validTrips.length !== parsed.length) {
          setSavedTripsError('Some saved trip entries were invalid and could not be restored.')
        }
        setSavedTrips(validTrips)
      }
    } catch {
      setSavedTripsError('Saved trips could not be restored from browser storage. Keep your trip ID and access token to retrieve trips manually.')
    } finally {
      setSavedTripsReady(true)
    }
  }, [])

  useEffect(() => {
    if (!savedTripsReady) return
    try {
      window.localStorage.setItem(SAVED_TRIPS_KEY, JSON.stringify(savedTrips))
    } catch {
      setSavedTripsError('This browser could not store trip access details. Keep your trip ID and access token to retrieve trips manually.')
    }
  }, [savedTrips, savedTripsReady])

  useEffect(() => {
    let active = true
    setLoading(true); setMonthsLoading(true); setErr(''); setMonthsError('')
    api('/analyze', t).then((d) => { if (active) setList(d) }).catch((e) => { if (active) setErr(e.message) })
      .finally(() => { if (active) setLoading(false) })
    api('/crowd', t).then((result) => { if (active) setMonths(result) })
      .catch((e) => { if (active) setMonthsError(e.message) })
      .finally(() => { if (active) setMonthsLoading(false) })
    return () => { active = false }
  }, [t])

  useEffect(() => {
    if (tab !== 'group') return undefined
    let active = true
    setGroupLoading(true); setGroupError('')
    api('/recommendations/group', {
      travel_type: travelType, travellers: t.travellers, members, interests: t.interests,
      budget: t.budget, days: t.days, travel_date: travelDate, mode: t.mode,
    }).then((result) => { if (active) setGroupResults(result.recommendations) })
      .catch((e) => { if (active) setGroupError(e.message) })
      .finally(() => { if (active) setGroupLoading(false) })
    return () => { active = false }
  }, [tab, travelType, t.travellers, t.interests, t.budget, t.days, t.mode, members, travelDate])

  useEffect(() => {
    if (tab !== 'weather') return undefined
    let active = true
    setWeatherLoading(true); setWeatherResults({})
    Promise.all(WEATHER_DESTINATIONS.map(async (destination) => {
      try {
        const result = await api(`/weather?destination=${destination.id}&date=${encodeURIComponent(travelDate)}`)
        return [destination.id, { data: result }]
      } catch (e) { return [destination.id, { error: e.message }] }
    })).then((entries) => { if (active) setWeatherResults(Object.fromEntries(entries)) })
      .finally(() => { if (active) setWeatherLoading(false) })
    return () => { active = false }
  }, [tab, travelDate, weatherReload])

  const cur = list.find((x) => x.id === t.dest)
  const pts = months.map((c, i) => [(i * 600) / 11, 70 - c * 0.62])
  const saveTrip = (trip) => setSavedTrips((current) => [trip, ...current.filter((saved) => saved.trip_id !== trip.trip_id)])

  const view = () => {
    if (tab === 'trips') return <SavedTrips trips={savedTrips} storageError={savedTripsError} onRemember={saveTrip} />
    if (tab === 'admin') return <Admin token={adminToken} setToken={setAdminToken} />
    if (tab === 'maps') return <GoogleMap initialDestination={t.dest} />
    if (tab === 'weather') return <Weather date={travelDate} results={weatherResults} loading={weatherLoading} refresh={() => setWeatherReload((n) => n + 1)} />
    if (tab === 'group') return <GroupRecommendations results={groupResults} loading={groupLoading} error={groupError} travelType={travelType} travellers={t.travellers} go={go} />
    if (tab === 'food') return <FoodRecommendations destinationId={t.dest} destinationName={cur?.name || t.dest} budget={foodBudget} setBudget={setFoodBudget} interests={t.interests} />
    if (tab === 'safety') return <TouristSafety destinationId={t.dest} destinationName={cur?.name || t.dest} date={travelDate} />
    if (tab === 'reviews') return <ReviewInsights destinationId={t.dest} destinationName={cur?.name || t.dest} />
    if (tab === 'simulator') return <TripSimulator t={t} travelDate={travelDate} interests={t.interests} />
    if (tab === 'accessibility') return <AccessibilityPlanner destinationId={t.dest} destinationName={cur?.name || t.dest} />
    if (loading) return <div className="card" role="status">Loading recommendations…</div>
    if (err) return <div className="card error" role="alert"><h3>Backend not reachable</h3><p>{err}</p><p className="mut">Start the API first: <code>uvicorn main:app --reload</code> inside the backend folder.</p></div>
    if (!cur) return <div className="card error" role="alert">The selected destination is unavailable.</div>
    return { rec: <Recommend list={list} go={go} />, crowd: <Crowd t={t} travelDate={travelDate} months={months} cur={cur} loading={monthsLoading} error={monthsError} />, alt: <Alternatives list={list} cur={cur} go={go} />,
      eco: <Eco cur={cur} t={t} />, route: <Route t={t} />, plan: <Plan t={t} cur={cur} travelType={travelType}
        travelDate={travelDate} members={members} weather={weatherResults[t.dest]?.data} onSaved={saveTrip} />,
      cmp: <Compare list={list} t={t} />,
      bud: <Budget cur={cur} t={t} foodBudget={foodBudget} /> }[tab]
  }

  return (<>
    <header>
      <h1>Plan a calmer trip to Tamil Nadu’s hill stations</h1>
      <p className="sub">Team Elevate · AI-Driven Adaptive Tourism Intelligence · React + FastAPI prototype. The strip shows expected crowd across the year.</p>
      {pts.length > 0 && <svg className="ridge" viewBox="0 0 600 70" preserveAspectRatio="none" aria-hidden="true">
        <path d={'M0,70 ' + pts.map((p) => 'L' + p[0] + ',' + p[1]).join(' ') + ' L600,70Z'} fill="var(--pine)" opacity=".28" />
        <polyline points={pts.map((p) => p.join(',')).join(' ')} fill="none" stroke="var(--pine)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
        <circle cx={pts[t.month][0]} cy={pts[t.month][1]} r="4" fill="var(--hi)" /></svg>}
    </header>
    <div className="wrap">
      <aside>
        <label>Destination<select value={t.dest} onChange={(e) => set('dest', e.target.value)}>
          {(list.length ? list : [{ id: 'ooty', name: 'Ooty' }]).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
        <label>Travel type<select value={travelType} onChange={(e) => updateTravelType(e.target.value)}>
          {TRAVEL_TYPES.map((type) => <option key={type} value={type}>{type[0].toUpperCase() + type.slice(1)}</option>)}</select></label>
        <label>Budget per person for the trip (₹)<input type="number" min="1000" step="500" value={t.budget} onChange={num('budget', 1000, 1000000)} /></label>
        <label>Food budget per person per day (₹)<input type="number" min="1" step="50" value={foodBudget} onChange={(e) => setFoodBudget(Math.max(1, Number(e.target.value) || 1))} /></label>
        <div className="r2"><label>Days<input type="number" min="1" max="7" value={t.days} onChange={num('days', 1, 7)} /></label>
          <label>Travellers<input type="number" min={travelType === 'solo' ? 1 : 2} max="10" value={t.travellers} onChange={updateTravellerCount} disabled={travelType === 'solo' || travelType === 'couple'} /></label></div>
        <label>Travel date (group and weather)<input type="date" value={travelDate} required onChange={(e) => {
          setTravelDate(e.target.value)
          if (e.target.value) set('month', new Date(`${e.target.value}T00:00:00`).getMonth())
        }} /></label>
        <label>Month of travel<select value={t.month} onChange={(e) => set('month', +e.target.value)}>{MN.map((m, i) => <option key={m} value={i}>{m}</option>)}</select></label>
        <label>Travel mode<select value={t.mode} onChange={(e) => set('mode', e.target.value)}>{Object.entries(MODES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <fieldset><legend>Interests</legend>{INTERESTS.map((i) => (
          <button key={i} className={'chip ' + (t.interests.includes(i) ? 'on' : '')}
            onClick={() => set('interests', t.interests.includes(i) ? t.interests.filter((x) => x !== i) : [...t.interests, i])}>{i}</button>))}</fieldset>
        {members.map((member, index) => <fieldset className="member-preferences" key={index}><legend>Member {index + 1} preferences</legend>
          {INTERESTS.map((interest) => <button type="button" key={interest}
            className={'chip ' + (member.interests.includes(interest) ? 'on' : '')}
            onClick={() => toggleMemberInterest(index, interest)}>{interest}</button>)}
        </fieldset>)}
        <label className="chk"><input type="checkbox" checked={t.weekend} onChange={(e) => set('weekend', e.target.checked)} /> Weekend trip</label>
        <label className="chk"><input type="checkbox" checked={t.rain} onChange={(e) => set('rain', e.target.checked)} /> What-if: rainy weather</label>
      </aside>
      <main>
        <nav>{TABS.map(([id, label]) => <button key={id} className={tab === id ? 'on' : ''} onClick={() => setTab(id)}>{label}</button>)}</nav>
        <div>{view()}</div>
      </main>
    </div>
  </>)
}
