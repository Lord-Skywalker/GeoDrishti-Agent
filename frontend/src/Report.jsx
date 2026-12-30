import {useRef,useState} from 'react'
import './report.css'

function nowIST() {
  return new Date(Date.now()+19800000).toISOString().slice(0,16)
}

export default function Report() {
  const [coords,setCoords] = useState({latitude:'',longitude:''})
  const [notice,setNotice] = useState('')
  const [sending,setSending] = useState(false)
  const [locating,setLocating] = useState(false)
  const [receipt,setReceipt] = useState('')
  const [observed,setObserved] = useState(nowIST)
  const attempt = useRef(null)

  function locate() {
    if (!navigator.geolocation) {
      setNotice('GPS requires HTTPS or localhost. You can enter coordinates manually.')
      return
    }
    setLocating(true)
    setNotice('')
    navigator.geolocation.getCurrentPosition(({coords:fix})=>{
      setCoords({latitude:String(fix.latitude),longitude:String(fix.longitude),accuracy:fix.accuracy})
      setLocating(false)
    },()=>{
      setLocating(false)
      setNotice('Location unavailable. Enter the coordinates of the observed site.')
    },{enableHighAccuracy:true,maximumAge:0,timeout:15000})
  }

  async function send(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    if (form.get('photo').size>8*1024*1024) {
      setNotice('Choose a smaller photo, up to 8 MB.')
      return
    }
    setSending(true)
    setNotice('')
    try {
      attempt.current ??= crypto.randomUUID()
      form.set('receipt',attempt.current)
      form.set('observed_at',observed+':00+05:30')
      form.set('location_method',coords.accuracy?'gps':'manual')
      if(coords.accuracy) form.set('accuracy_m',coords.accuracy)
      const response=await fetch('/api/reports/',{method:'POST',body:form,signal:AbortSignal.timeout(105000)})
      const data=await response.json()
      if(response.ok && data.receipt===attempt.current) setReceipt(data.receipt)
      else setNotice(data.error || data.detail || 'Unable to submit. Check your report and retry.')
    } catch {
      setNotice('Submission unconfirmed. Check your connection and retry here with the same photo.')
    } finally {
      setSending(false)
    }
  }

  return <details className="report">
    <summary>Report a flood or dry ground</summary>
    {receipt ? <div role="status">
      <strong>Received for review</strong>
      <p>Your receipt is {receipt}</p>
      <button onClick={()=>{setReceipt('');attempt.current=null;setCoords({latitude:'',longitude:''});setObserved(nowIST)}}>Another report</button>
    </div> : <form onSubmit={send} onChange={()=>{attempt.current=null}}>
      <p>Report from a safe place. Never enter floodwater to measure it. This form does not dispatch emergency help.</p>
      <fieldset disabled={sending}>
        <label>Village and landmark<input required name="place" maxLength={120} placeholder="Village, road or facility"/></label>
        <label>Observed at (India time)<input required type="datetime-local" value={observed} onChange={e=>setObserved(e.target.value)}/></label>
        <button type="button" onClick={locate} disabled={locating}>{locating?'Locating…':'Use my location'}</button>
        <p>Use GPS at the site or enter the site coordinates below.</p>
        {['latitude','longitude'].map(key=><label key={key}>{key==='latitude'?'Latitude °N':'Longitude °E'}
          <input required type="number" step="any" inputMode="decimal" name={key} value={coords[key]} disabled={locating}
            onChange={e=>setCoords({...coords,[key]:e.target.value,accuracy:null})}/>
        </label>)}
        {coords.accuracy && <p role="status">Device accuracy estimate ±{Math.ceil(coords.accuracy)} metres</p>}
        <label>Depth above ground in cm · 0 means dry<input required name="depth_cm" type="number" min="0" max="5000" step="1" inputMode="numeric"/></label>
        <label>Site photo · JPG, PNG or WebP up to 8 MB<input required type="file" accept="image/jpeg,image/png,image/webp" name="photo"/></label>
        <p>Avoid faces, vehicle plates and identifying details.</p>
        <label>What did you see? (optional)<textarea name="notes" rows="2" maxLength={500} placeholder="Depth reference, road access or other impacts"/></label>
        <label className="agree"><input type="checkbox" required name="consent" value="yes"/> I agree to private storage and staff review of the location, time, photo and report. Verified measurements may be used for model training.</label>
        <button type="submit" disabled={locating}>{sending?'Submitting…':'Submit for review'}</button>
      </fieldset>
      {notice && <p role="alert">{notice}</p>}
    </form>}
  </details>
}
