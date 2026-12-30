import {createRoot} from 'react-dom/client'
import Report from './Report.jsx'
import './index.css'
import './field.css'
createRoot(document.getElementById('root')).render(
<main className="field"><article>
    <header className="desk-brand"><strong>GeoDrishti</strong><span>Majuli, Assam</span></header>
    <h1>Flood reports</h1>
    <Report />
    <a className="staff-entry" href="/admin/api/floodreport/handover/">Review reports <span>Staff sign-in →</span></a>
    <p className="alerts-link"><a href="https://sachet.ndma.gov.in/">Official NDMA alerts ↗</a></p>
    </article></main>)